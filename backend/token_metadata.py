"""Token metadata helper for fetching prices and additional on-chain info."""
from typing import Any, Dict, Optional

try:
    import httpx
except Exception:
    httpx = None

from .config import settings


# Small known-stablecoin price map (mainnet mints)
_STABLE_PRICE_MAP = {
    # USDC mainnet mint (correctly cased; stored as lowercased key)
    "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v".lower(): 1.0,
    # USDT mainnet mint (added as common stablecoin)
    "Es9vMFrzaCERkTz1T1yG2TFArs9i4V8B1i8Wq7Y4Y".lower(): 1.0,
}


async def fetch_coingecko_price(mint: str) -> Optional[Dict[str, Any]]:
    """Fallback: query CoinGecko simple token price for the Solana platform.

    Returns: { mint, price } or None.
    """
    if not httpx:
        return None
    try:
        url = "https://api.coingecko.com/api/v3/simple/token_price/solana"
        params = {"contract_addresses": mint, "vs_currencies": "usd"}
        async with httpx.AsyncClient(timeout=6.0) as client:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
            data = resp.json()
            # CoinGecko returns a mapping keyed by lowercased contract address
            val = data.get(mint.lower()) or None
            if val and isinstance(val, dict):
                price = val.get("usd")
                if price is not None:
                    return {"mint": mint, "price": float(price)}
    except Exception:
        pass
    return None


async def fetch_jupiter_price(mint: str) -> Optional[Dict[str, Any]]:
    """Fetch token price from Jupiter API (best-effort, tolerant parsing).

    Falls back to CoinGecko (and a small stablecoin map) when Jupiter is unavailable.

    Returns: { mint, price, confidence?, lastUpdated?, source? } or None if fetch fails/unavailable.
    """
    if not httpx:
        return None

    # Fast path: known stablecoin
    if mint.lower() in _STABLE_PRICE_MAP:
        return {"mint": mint, "price": float(_STABLE_PRICE_MAP[mint.lower()]), "source": "stable"}

    # If no Jupiter API key is configured, skip Jupiter and go straight to CoinGecko
    headers = {}
    use_jupiter = bool(settings.jup_api_key)
    if use_jupiter:
        headers["x-api-key"] = settings.jup_api_key

    # Try Jupiter only when we have an API key (avoid 401 noise)
    if use_jupiter:
        try:
            async with httpx.AsyncClient(timeout=6.0) as client:
                url = f"https://api.jup.ag/price/v3?ids={mint}&asLegacy=true"
                resp = await client.get(url, headers=headers)
                resp.raise_for_status()
                data = resp.json()

                entry = None
                # Case 1: response is a dict keyed by mint
                if isinstance(data, dict):
                    if mint in data and isinstance(data[mint], dict):
                        entry = data[mint]
                    # Case 2: nested under 'data'
                    elif "data" in data:
                        d = data["data"]
                        if isinstance(d, dict) and mint in d:
                            entry = d[mint]
                        elif isinstance(d, list):
                            for it in d:
                                if it.get("id") == mint or it.get("mint") == mint:
                                    entry = it
                                    break
                    # Case 3: list under 'prices' or similar
                    elif "prices" in data and isinstance(data["prices"], list):
                        for it in data["prices"]:
                            if it.get("id") == mint or it.get("mint") == mint:
                                entry = it
                                break
                # Case 4: response is a list of price objects
                elif isinstance(data, list):
                    for it in data:
                        if it.get("id") == mint or it.get("mint") == mint:
                            entry = it
                            break

                if entry:
                    # Normalize common price fields
                    price = entry.get("price") or entry.get("priceUsd") or entry.get("usdPrice") or entry.get("price_usd")
                    last_updated = entry.get("lastUpdated") or entry.get("last_updated") or entry.get("updated_at")
                    if price is not None:
                        return {
                            "mint": mint,
                            "price": float(price),
                            "confidence": entry.get("confidence"),
                            "lastUpdated": last_updated,
                            "source": "jupiter",
                        }
        except Exception:
            # Swallow and fall back to next source
            pass

    # Fallback to CoinGecko
    try:
        cg = await fetch_coingecko_price(mint)
        if cg and cg.get("price") is not None:
            cg["source"] = cg.get("source", "coingecko")
            return cg
    except Exception:
        pass

    return None


async def get_token_metadata(mint: str, cluster: str = "devnet") -> Dict[str, Any]:
    """Fetch comprehensive token metadata: on-chain info + Jupiter price."""
    # Use the local MCP tools implementation if available (mcp_server.tools)
    try:
        from mcp_server.tools import analyze_mint
    except Exception:
        # Fallback to backend.token_analyzer functions if mcp_server not available
        try:
            from .token_analyzer import analyze_token as _analyze_token
            async def analyze_mint(mint, cluster):
                # wrap analyze_token to provide compatible structure
                resp = await _analyze_token(mint=mint, cluster=cluster)
                # token_analyzer returns a dict with 'overview' etc.; adapt to tools.analyze_mint shape
                if resp.get('overview'):
                    ov = resp['overview']
                    return {
                        'mint': mint,
                        'decimals': ov.get('decimals'),
                        'supply_ui': ov.get('supplyUi'),
                        'mint_authority': None,
                        'freeze_authority': None,
                        'top3_ratio': ov.get('top3Ratio'),
                        'top10_ratio': ov.get('top10Ratio'),
                        'hints': []
                    }
                return {'error': 'analysis unavailable'}
        except Exception:
            def analyze_mint(mint, cluster):
                return {'error': 'no analysis tools available'}
    
    # Get on-chain analysis — handle errors from downstream analyzers gracefully
    try:
        analysis = await analyze_mint(mint, cluster)
    except Exception as e:
        # If the analyzer raised an HTTPException or other error, return an 'error' key
        try:
            # Attempt to extract HTTPException detail if present
            from fastapi import HTTPException as _HTTPException
            if isinstance(e, _HTTPException):
                return {"error": str(e.detail)}
        except Exception:
            pass
        return {"error": str(e)}

    if analysis.get("error"):
        return {"error": analysis.get("error")}

    # Fetch Jupiter price (attempt on all clusters; Jupiter tracks mainnet mints but we can try)
    price_info = None
    try:
        price_info = await fetch_jupiter_price(mint)
    except Exception:
        price_info = None

    return {
        "mint": mint,
        "cluster": cluster,
        "analysis": analysis,
        "price": price_info,
    }
