from typing import Any, Dict, List
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from datetime import datetime, timezone

try:
    import httpx
except Exception:  # pragma: no cover
    httpx = None

router = APIRouter()


class NewsRequest(BaseModel):
    mints: List[str]
    cluster: str = "devnet"


class NewsItem(BaseModel):
    mint: str
    title: str
    description: str
    timestamp: str


async def rpc_request(method: str, params: list, rpc_url: str):
    if httpx is None:
        raise RuntimeError("httpx is required for RPC requests; install it in your environment")
    payload = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    async with httpx.AsyncClient(timeout=10.0) as client:
        r = await client.post(rpc_url, json=payload)
        r.raise_for_status()
        data = r.json()
        return data.get("result")


@router.post("/news", response_model=List[NewsItem])
async def get_news(req: NewsRequest):
    rpc_url = f"https://api.{req.cluster}.solana.com"
    items: List[NewsItem] = []

    for mint in req.mints:
        try:
            parsed = await rpc_request("getParsedAccountInfo", [mint, {"commitment": "confirmed"}], rpc_url)
            if not parsed or parsed.get("value") is None:
                # skip missing mints
                continue
            data = parsed.get("value").get("data")
            info = data.get("parsed", {}).get("info") if data else None
            decimals = info.get("decimals") if info else None
            supply = float(info.get("supply")) if info and info.get("supply") is not None else None

            largest = await rpc_request("getTokenLargestAccounts", [mint], rpc_url)
            vals = largest.get("value", [])
            balances = [float(v.get("amount", 0)) / (10 ** decimals) if decimals is not None else 0 for v in vals]
            top1 = balances[0] if balances else 0
            top1_ratio = top1 / (supply / (10 ** decimals)) if supply and decimals is not None and supply > 0 else None

            # Simple heuristics to generate news
            now = datetime.now(timezone.utc).isoformat()
            if top1_ratio is not None and top1_ratio >= 0.5:
                title = "Major holder dominates supply"
                desc = f"Top holder owns {(top1_ratio * 100):.2f}% of the circulating supply for mint {mint}."
            elif top1_ratio is not None and top1_ratio >= 0.2:
                title = "Significant holder concentration detected"
                desc = f"Top holder owns {(top1_ratio * 100):.2f}% of supply for mint {mint}."
            else:
                title = "No major on-chain events detected"
                desc = f"No large single holder found for mint {mint}."

            items.append(NewsItem(mint=mint, title=title, description=desc, timestamp=now))
        except Exception:
            # On error, return a generic placemarker news
            now = datetime.now(timezone.utc).isoformat()
            items.append(NewsItem(mint=mint, title="News Unavailable", description="Failed to fetch on-chain info.", timestamp=now))

    return items
