"""Token analysis endpoints.

Provides a simple endpoint that performs on-chain lookups (via Solana
RPC) and optionally forwards a summarized context to an external LLM/MCP
service for an authenticity/security assessment.

The goal is to keep the LLM/tooling separate from this repo — the
backend is a thin orchestrator that can call a separate MCP server.
"""
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
import asyncio

try:
    import httpx
except Exception:  # pragma: no cover
    httpx = None

from .config import settings
from .llm_tool import analyze_with_mcp, assess_with_mcp

router = APIRouter()

# Small response models to make the endpoint predictable

class CheckItem(BaseModel):
    ok: Optional[bool]
    title: str
    description: Optional[str]
    extra: Optional[str]


class AnalysisOverview(BaseModel):
    mint: str
    program: str
    decimals: Optional[int]
    supplyUi: Optional[float]
    codeScore: Optional[int]
    codeScoreMin: Optional[int]
    codeScoreMax: Optional[int]
    marketScore: Optional[int]
    marketScoreMin: Optional[int]
    marketScoreMax: Optional[int]
    top3Ratio: Optional[float]
    top10Ratio: Optional[float]


class TokenAnalysisResponse(BaseModel):
    overview: Optional[AnalysisOverview]
    codeChecks: List[CheckItem]
    marketChecks: List[Dict[str, Any]]
    llm: Dict[str, Any]


async def rpc_request(method: str, params: List[Any], rpc_url: str) -> Any:
    if httpx is None:
        raise RuntimeError("httpx is required for RPC requests; install it in your environment")
    payload = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    async with httpx.AsyncClient(timeout=10.0) as client:
        r = await client.post(rpc_url, json=payload)
        r.raise_for_status()
        data = r.json()
        return data.get("result")


@router.get("/token/analyze", response_model=TokenAnalysisResponse)
async def analyze_token(mint: str = Query(..., description="Mint address (base58)"), cluster: str = Query("devnet")):

    # Use Helius RPC if API key is configured, otherwise prefer cluster-specific RPC.
    from .helius import get_helius_rpc_url
    helius_url = await get_helius_rpc_url(cluster)
    if helius_url:
        rpc_url = helius_url
    else:
        # If a custom SOLANA_RPC_URL is set and it already targets the requested cluster, use it.
        if settings.solana_rpc_url and cluster in settings.solana_rpc_url:
            rpc_url = settings.solana_rpc_url
        else:
            # Default to the cluster-specific public RPC
            rpc_url = f"https://api.{cluster}.solana.com"
    # Try Helius (if available) first; if it fails, fall back to the public cluster RPC
    last_err = None
    try:
        parsed_info = await rpc_request("getParsedAccountInfo", [mint, {"commitment": "confirmed"}], rpc_url)
    except Exception as e:
        # If we attempted Helius, log and try fallback public RPC for the requested cluster
        last_err = e
        try:
            import logging
            logging.warning("Primary RPC (%s) failed, falling back to cluster RPC: %s", rpc_url, e)
        except Exception:
            pass

        # Build cluster-specific public RPC and retry
        try:
            fallback_rpc = f"https://api.{cluster}.solana.com"
            parsed_info = await rpc_request("getParsedAccountInfo", [mint, {"commitment": "confirmed"}], fallback_rpc)
            rpc_url = fallback_rpc  # record which RPC succeeded
        except Exception as e2:
            try:
                import logging
                logging.exception("Fallback RPC also failed: %s", e2)
            except Exception:
                pass
            # Raise a detailed error including both problems
            raise HTTPException(status_code=502, detail=f"Failed to get parsed account info: primary error: {last_err}; fallback error: {e2}")

    parsed = None
    info = None
    # If parsed info is missing, attempt a fallback using getTokenSupply (some mints may not return parsed data)
    if not parsed_info or parsed_info.get("value") is None:
        try:
            supply_resp = await rpc_request("getTokenSupply", [mint, {"commitment": "confirmed"}], rpc_url)
            if not supply_resp or supply_resp.get("value") is None:
                raise HTTPException(status_code=404, detail="Mint account not found on this cluster.")

            # Build minimal info from token supply response
            val = supply_resp.get("value")
            decimals = val.get("decimals") if val.get("decimals") is not None else None
            raw_supply = float(val.get("amount") or 0)
            supply_ui = raw_supply / (10 ** decimals) if decimals is not None and decimals >= 0 else None

            # Construct a minimal 'info' mapping so downstream logic can proceed
            info = {"decimals": decimals, "supply": val.get("amount")}
            # Note: mintAuthority / freezeAuthority are unknown in this fallback
            mint_authority = None
            freeze_authority = None
            mint_auth_disabled = True
            freeze_auth_disabled = True

            # Attempt to fetch largest accounts even in fallback
            try:
                largest_resp = await rpc_request("getTokenLargestAccounts", [mint], rpc_url)
                largest_vals = largest_resp.get("value", [])
            except Exception:
                largest_vals = []

            balances = [float(v.get("amount", 0)) / (10 ** decimals) for v in largest_vals] if decimals is not None and decimals >= 0 else []
            top3 = sum(balances[:3])
            top10 = sum(balances[:10])
            top3_ratio = (top3 / supply_ui) if supply_ui and supply_ui > 0 else None
            top10_ratio = (top10 / supply_ui) if supply_ui and supply_ui > 0 else None

        except HTTPException:
            raise
        except Exception as e:
            raise HTTPException(status_code=502, detail=f"Failed to get token supply fallback: {e}")
    else:
        parsed = parsed_info.get("value").get("data")
        info = parsed.get("parsed", {}).get("info") if parsed else None
        if not info:
            raise HTTPException(status_code=422, detail="Mint account is not in parsed format.")

        decimals = info.get("decimals")
        raw_supply = float(info.get("supply") or 0)
        supply_ui = raw_supply / (10 ** decimals) if decimals is not None else None

        mint_authority = info.get("mintAuthority")
        freeze_authority = info.get("freezeAuthority")
        mint_auth_disabled = mint_authority is None
        freeze_auth_disabled = freeze_authority is None

        # largest accounts
        try:
            largest_resp = await rpc_request("getTokenLargestAccounts", [mint], rpc_url)
            largest_vals = largest_resp.get("value", [])
            balances = [float(v.get("amount", 0)) / (10 ** decimals) for v in largest_vals]
            top3 = sum(balances[:3])
            top10 = sum(balances[:10])
            top3_ratio = (top3 / supply_ui) if supply_ui and supply_ui > 0 else None
            top10_ratio = (top10 / supply_ui) if supply_ui and supply_ui > 0 else None
        except Exception:
            top3_ratio = None
            top10_ratio = None

    decimals = info.get("decimals")
    raw_supply = float(info.get("supply") or 0)
    supply_ui = raw_supply / (10 ** decimals) if decimals is not None else None

    mint_authority = info.get("mintAuthority")
    freeze_authority = info.get("freezeAuthority")
    mint_auth_disabled = mint_authority is None
    freeze_auth_disabled = freeze_authority is None

    # largest accounts
    try:
        largest_resp = await rpc_request("getTokenLargestAccounts", [mint], rpc_url)
        largest_vals = largest_resp.get("value", [])
        balances = [float(v.get("amount", 0)) / (10 ** decimals) for v in largest_vals]
        top3 = sum(balances[:3])
        top10 = sum(balances[:10])
        top3_ratio = (top3 / supply_ui) if supply_ui and supply_ui > 0 else None
        top10_ratio = (top10 / supply_ui) if supply_ui and supply_ui > 0 else None
    except Exception:
        top3_ratio = None
        top10_ratio = None

    # Try to enrich with Helius token metadata (if configured)
    metadata_present = None
    metadata_mutable = None
    is_token2022 = False
    transfer_fee_info = None

    try:
        from .helius import get_token_metadata_helius

        if get_token_metadata_helius:
            helius_meta = await get_token_metadata_helius(mint, cluster)
            if helius_meta:
                # Helius returns structured metadata when available
                # Try to extract mutability flag and token-2022 info
                # Different Helius versions may return slightly different shapes; be tolerant.
                # Example: helius_meta.get('metadata', {}).get('mutable') or helius_meta.get('isMutable')
                md = None
                if isinstance(helius_meta, dict):
                    md = helius_meta.get('metadata') or helius_meta
                if md and isinstance(md, dict):
                    # presence indicates metadata exists
                    metadata_present = True
                    # common fields
                    if 'mutable' in md:
                        metadata_mutable = bool(md.get('mutable'))
                    elif 'isMutable' in md:
                        metadata_mutable = bool(md.get('isMutable'))
                    elif 'data' in md and isinstance(md.get('data'), dict) and 'isMutable' in md.get('data'):
                        metadata_mutable = bool(md['data'].get('isMutable'))

                    # detect token-2022 via explicit tokenStandard or extensions
                    ts = md.get('tokenStandard') or md.get('token_standard')
                    if ts and '2022' in str(ts).lower():
                        is_token2022 = True
                    # Helius may include 'extensions' or 'transferFee' in the metadata
                    extensions = md.get('extensions') or md.get('ext') or md.get('extras')
                    if extensions and isinstance(extensions, dict):
                        if 'transferFee' in extensions or 'transferFeeConfig' in extensions or any('transfer' in k.lower() for k in extensions.keys()):
                            is_token2022 = True
                            transfer_fee_info = extensions.get('transferFee') or extensions.get('transferFeeConfig')

                    # Also check top-level fields for transfer fee details
                    if not transfer_fee_info:
                        tf = md.get('transferFee') or md.get('transfer_fee')
                        if tf:
                            transfer_fee_info = tf
                            is_token2022 = True
    except Exception:
        # Helius not configured or failed - leave as unknown
        metadata_present = metadata_present if metadata_present is not None else None
        metadata_mutable = metadata_mutable if metadata_mutable is not None else None
        is_token2022 = is_token2022 if is_token2022 is not None else False
        transfer_fee_info = transfer_fee_info if transfer_fee_info is not None else None

    codeScore = 0
    codeScore += 20 if mint_auth_disabled else -20
    codeScore += 20 if freeze_auth_disabled else -20

    # Build code checks with metadata/transfer-fee information when available
    metadata_check_ok = None
    metadata_check_desc = 'Metadata mutability unknown'
    metadata_extra = None
    if metadata_present is True and metadata_mutable is not None:
        metadata_check_ok = not metadata_mutable  # ok when metadata is NOT mutable (immutable)
        metadata_check_desc = 'Metadata is immutable (good signal).' if not metadata_mutable else 'Metadata is mutable (risk).'
        metadata_extra = f'metadata_mutable: {metadata_mutable}'
    elif metadata_present is True and metadata_mutable is None:
        metadata_check_ok = None
        metadata_check_desc = 'Metadata present but mutability unknown.'

    transfer_check_ok = None
    transfer_check_desc = 'Transfer-fee (Token-2022) not detected.'
    transfer_extra = 'program: SPL Token'
    if is_token2022:
        # If transfer_fee_info indicates immutability, mark OK accordingly (best-effort)
        if transfer_fee_info and isinstance(transfer_fee_info, dict) and transfer_fee_info.get('withdrawWithheldAuthority') is None:
            transfer_check_ok = True
            transfer_check_desc = 'Transfer fee config present and not modifiable.'
        else:
            transfer_check_ok = None
            transfer_check_desc = 'Token-2022 detected; transfer fee mutability unknown.'

    code_checks = [
        {
            "ok": mint_auth_disabled,
            "title": "Token Minting Authority is Disabled",
            "description": "Mint authority is disabled, which helps ensure supply cannot be increased." if mint_auth_disabled else "Mint authority exists, so supply could be increased by the mint authority.",
            "extra": f"mintAuthority: {mint_authority}" if mint_authority else None,
        },
        {
            "ok": freeze_auth_disabled,
            "title": "Token Freezing Authority is Disabled",
            "description": "Freeze authority is disabled, reducing the risk of token accounts being frozen." if freeze_auth_disabled else "Freeze authority exists, so token accounts could potentially be frozen.",
            "extra": f"freezeAuthority: {freeze_authority}" if freeze_authority else None,
        },
        {
            "ok": metadata_check_ok,
            "title": "Token Metadata Mutability",
            "description": metadata_check_desc,
            "extra": metadata_extra,
        },
        {
            "ok": transfer_check_ok,
            "title": "Transfer Fee is not Modifiable",
            "description": transfer_check_desc,
            "extra": transfer_extra,
        },
    ]

    market_checks = [
        {"label": "Total Supply", "value": str(supply_ui) if supply_ui is not None else "—"},
        {"label": "Top 3 Holders Ratio", "value": top3_ratio},
        {"label": "Top 10 Holders Ratio", "value": top10_ratio},
        {"label": "Price (Jupiter)", "value": "Requires server-side Jupiter integration"},
    ]

    overview = {
        "mint": mint,
        "program": "SPL Token",
        "decimals": decimals,
        "supplyUi": supply_ui,
        "codeScore": codeScore,
        "codeScoreMin": -80,
        "codeScoreMax": 80,
        "marketScore": None,
        "marketScoreMin": -210,
        "marketScoreMax": 260,
        "top3Ratio": top3_ratio,
        "top10Ratio": top10_ratio,
    }

    # Call LLM/MCP tools if configured (non-blocking timeout semantics handled by the client)
    # We request both a high-level analysis and an investability assessment and attach both results.
    try:
        analyze_resp = await analyze_with_mcp(mint, cluster, context={"overview": overview, "checks": code_checks})
    except Exception as e:  # be defensive
        analyze_resp = {"available": False, "message": str(e)}

    try:
        assess_resp = await assess_with_mcp(mint, cluster, context={"overview": overview, "checks": code_checks, "market": market_checks})
    except Exception as e:
        assess_resp = {"available": False, "message": str(e)}

    llm_combined = {"analyze": analyze_resp, "assess": assess_resp}

    return {
        "overview": overview,
        "codeChecks": code_checks,
        "marketChecks": market_checks,
        "llm": llm_combined,
    }
