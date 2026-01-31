"""Simple in-memory telemetry and RPC health checks for local development.

This module provides a tiny interface to increment counters when the frontend
falls back to server-side RPC proxying and an admin endpoint that can check
configured RPC endpoints for reachability.

Note: In production you should replace this with a real metrics system (Prometheus, Datadog, etc.).
"""
from typing import Dict, Any
import asyncio

try:
    import httpx
except Exception:
    httpx = None

metrics: Dict[str, int] = {
    "proxy_balance": 0,
    "proxy_tokens": 0,
    "proxy_txs": 0,
}


def increment(metric: str) -> None:
    metrics[metric] = metrics.get(metric, 0) + 1


def get_metrics() -> Dict[str, int]:
    return dict(metrics)


async def check_rpc_url(rpc_url: str, timeout: float = 3.0) -> Dict[str, Any]:
    """Best-effort RPC smoke check using a lightweight json-rpc `getVersion` or `getHealth` call.

    Returns: { ok: bool, error?: str }
    """
    if not httpx:
        return {"ok": False, "error": "httpx not available"}

    payload = {"jsonrpc": "2.0", "id": 1, "method": "getVersion", "params": []}
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            r = await client.post(rpc_url, json=payload)
            if r.status_code == 200:
                return {"ok": True}
            return {"ok": False, "error": f"HTTP {r.status_code}"}
    except Exception as e:
        return {"ok": False, "error": str(e)}
