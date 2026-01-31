"""Small set of tools the MCP server exposes for token analysis/chat.

Keep these functions synchronous-friendly and small so the LLM can call
them (or we can execute them on demand). They use `httpx` to call
Solana RPC endpoints and produce clear, deterministic outputs.
"""
from typing import Any, Dict, List, Optional
from datetime import datetime, timezone

import httpx
from .config import settings


async def rpc_request(method: str, params: List[Any], rpc_url: Optional[str] = None) -> Any:
    rpc_url = rpc_url or settings.solana_rpc_url
    payload = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    async with httpx.AsyncClient(timeout=10.0) as client:
        r = await client.post(rpc_url, json=payload)
        r.raise_for_status()
        data = r.json()
        return data.get("result")


async def get_mint_parsed_info(mint: str, cluster: str = "devnet") -> Dict[str, Any]:
    rpc = settings.solana_rpc_url.replace("devnet", cluster)
    parsed = await rpc_request("getParsedAccountInfo", [mint, {"commitment": "confirmed"}], rpc)
    return parsed


async def get_largest_accounts(mint: str, cluster: str = "devnet") -> List[Dict[str, Any]]:
    rpc = settings.solana_rpc_url.replace("devnet", cluster)
    resp = await rpc_request("getTokenLargestAccounts", [mint], rpc)
    return resp.get("value", []) if resp else []


async def analyze_mint(mint: str, cluster: str = "devnet") -> Dict[str, Any]:
    """Return a simple analysis dict that an LLM can use as context.

    Fields include: mint, decimals, supply_ui, mintAuthDisabled,
    freezeAuthDisabled, top3_ratio, top10_ratio, and simple risk hints.
    """
    parsed = await get_mint_parsed_info(mint, cluster)
    value = parsed.get("value") if parsed else None
    if not value:
        return {"error": "Mint not found"}

    data = value.get("data")
    info = data.get("parsed", {}).get("info") if data else None
    if not info:
        return {"error": "Mint not in parsed format"}

    decimals = info.get("decimals")
    raw_supply = float(info.get("supply") or 0)
    supply_ui = raw_supply / (10 ** decimals) if decimals is not None else None
    mint_auth = info.get("mintAuthority")
    freeze_auth = info.get("freezeAuthority")

    largest = await get_largest_accounts(mint, cluster)
    balances = [float(v.get("amount", 0)) / (10 ** decimals) for v in largest]
    top3 = sum(balances[:3])
    top10 = sum(balances[:10])

    top3_ratio = top3 / supply_ui if supply_ui and supply_ui > 0 else None
    top10_ratio = top10 / supply_ui if supply_ui and supply_ui > 0 else None

    # Heuristic note
    risk_score = 0
    risk_score += -20 if mint_auth is None else 20
    risk_score += -10 if freeze_auth is None else 10
    if top3_ratio and top3_ratio >= 0.5:
        risk_score += 30
    elif top3_ratio and top3_ratio >= 0.2:
        risk_score += 10

    hints = []
    if mint_auth is None:
        hints.append("Mint authority disabled (good signal).")
    else:
        hints.append("Mint authority exists (supply can be increased).")
    if freeze_auth is None:
        hints.append("Freeze authority disabled (good signal).")
    else:
        hints.append("Freeze authority exists (accounts could be frozen).")

    if top3_ratio is not None:
        hints.append(f"Top 3 holders control {(top3_ratio * 100):.2f}% of supply.")

    return {
        "mint": mint,
        "decimals": decimals,
        "supply_ui": supply_ui,
        "mint_authority": mint_auth,
        "freeze_authority": freeze_auth,
        "top3_ratio": top3_ratio,
        "top10_ratio": top10_ratio,
        "risk_score": risk_score,
        "hints": hints,
    }


async def simple_news_for_mint(mint: str, cluster: str = "devnet") -> Dict[str, Any]:
    largest = await get_largest_accounts(mint, cluster)
    # Simple news heuristics: detect dominant holder
    news = {"mint": mint, "events": []}
    if not largest:
        news["events"].append({"title": "No on-chain data", "desc": "Could not fetch largest holders."})
        return news

    # We don't have supply here; best-effort placeholder
    balances = [float(v.get("amount", 0)) for v in largest]
    if balances:
        top = balances[0]
        if top > 1e9:  # arbitrary heuristic threshold
            news["events"].append({"title": "Large holder detected", "desc": "Top account has a large balance (heuristic)."})
    return news


async def full_token_check(mint: str, cluster: str = "devnet") -> Dict[str, Any]:
    """Run a broad set of on-chain checks for a token mint.

    The returned dict includes:
      - analysis: result of `analyze_mint`
      - metadata: placeholder for metadata presence/mutability (best-effort)
      - token2022: placeholder (Token-2022 detection)
      - checks: list of named checks with ok True/False/None and textual details
    """
    base = await analyze_mint(mint, cluster)
    if base.get("error"):
        return {"error": base.get("error")}

    # metadata detection is best-effort; we don't compute PDAs here, so mark as unknown.
    metadata = {"present": None, "mutable": None, "info": None}

    checks = []
    mint_auth_disabled = base.get("mint_authority") is None
    freeze_auth_disabled = base.get("freeze_authority") is None

    checks.append({
        "ok": mint_auth_disabled,
        "title": "Token Minting Authority is Disabled",
        "description": "Mint authority is disabled" if mint_auth_disabled else "Mint authority exists",
        "extra": f"mintAuthority: {base.get('mint_authority')}" if base.get('mint_authority') else None,
    })

    checks.append({
        "ok": freeze_auth_disabled,
        "title": "Token Freezing Authority is Disabled",
        "description": "Freeze authority is disabled" if freeze_auth_disabled else "Freeze authority exists",
        "extra": f"freezeAuthority: {base.get('freeze_authority')}" if base.get('freeze_authority') else None,
    })

    checks.append({
        "ok": None,
        "title": "Token Metadata Mutability",
        "description": "Metadata mutability was not checked (metadata PDA not resolved in this tool).",
        "extra": None,
    })

    checks.append({
        "ok": None,
        "title": "Transfer Fee (Token-2022) Mutability",
        "description": "Transfer-fee extension not parsed here.",
        "extra": None,
    })

    # Holder concentration check
    top3_ratio = base.get("top3_ratio")
    if top3_ratio is not None:
        checks.append({
            "ok": False if top3_ratio >= 0.5 else (None if top3_ratio >= 0.2 else True),
            "title": "Top holders concentration",
            "description": f"Top 3 holders control {(top3_ratio * 100):.2f}% of supply.",
            "extra": None,
        })

    return {
        "mint": mint,
        "cluster": cluster,
        "analysis": base,
        "metadata": metadata,
        "token2022": None,
        "checks": checks,
    }


async def assess_investability(mint: str, cluster: str = "devnet") -> Dict[str, Any]:
    """Produce a simple investability assessment using deterministic heuristics.

    Returns a dict:
      - score: -100..100
      - recommendation: string (avoid/high risk/neutral/potential)
      - reasons: list[str]
      - full_check: output of `full_token_check`
    """
    full = await full_token_check(mint, cluster)
    if full.get("error"):
        return {"error": full.get("error")}

    analysis = full.get("analysis", {})
    score = 0
    reasons = []

    # Mint authority
    if analysis.get("mint_authority") is None:
        score += 30
        reasons.append("Mint authority disabled (positive).")
    else:
        score -= 30
        reasons.append("Mint authority exists (risk: supply can be increased).")

    # Freeze authority
    if analysis.get("freeze_authority") is None:
        score += 20
        reasons.append("Freeze authority disabled (positive).")
    else:
        score -= 20
        reasons.append("Freeze authority exists (risk: accounts could be frozen).")

    # Holder concentration
    top3 = analysis.get("top3_ratio") or 0
    if top3 >= 0.5:
        score -= 50
        reasons.append("Top 3 holders control >=50% of supply (very centralised).")
    elif top3 >= 0.2:
        score -= 20
        reasons.append("Top 3 holders control >=20% of supply (significant concentration).")
    else:
        score += 10
        reasons.append("Top holders are reasonably distributed.")

    # Metadata presence (best-effort)
    metadata = full.get("metadata", {})
    if metadata.get("present") is None:
        # unknown
        reasons.append("Metadata presence unknown (not checked).")
    elif not metadata.get("present"):
        score -= 10
        reasons.append("No on-chain metadata found (reduced transparency).")
    else:
        if metadata.get("mutable") is False:
            score += 10
            reasons.append("Metadata is immutable (positive).")
        else:
            score -= 5
            reasons.append("Metadata is mutable (risk).")

    # Combine and clamp
    score = max(-100, min(100, score))

    # Recommendation
    if score <= -40:
        rec = "avoid/likely scam"
    elif score <= -10:
        rec = "high risk"
    elif score <= 30:
        rec = "neutral"
    else:
        rec = "potential investment"

    # Attach assessment timestamp
    assessed_at = datetime.now(timezone.utc).isoformat()

    return {"score": score, "recommendation": rec, "reasons": reasons, "full_check": full, "assessed_at": assessed_at}
