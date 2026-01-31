"""LLM tool client for calling a Model Context Protocol (MCP) server.

This client exposes small helper functions that call specific MCP
endpoints: `/analyze`, `/full_check`, and `/assess`. It attempts a
clean, predictable response shape so callers in the backend can rely on
`{ available: bool, endpoint: str, result: dict|None, message: str|None }`.

If `settings.mint_llm_mcp_url` is not set, the client will try a sensible
local default (`http://127.0.0.1:5006`) to improve developer DX.
"""
from typing import Any, Dict, Optional

try:
    import httpx
except Exception:  # pragma: no cover - httpx may not be installed
    httpx = None

from .config import settings


DEFAULT_LOCAL_MCP = "http://127.0.0.1:5006"
TIMEOUT = 10.0


def _make_endpoint(base: str | None, endpoint: str) -> Optional[str]:
    """Resolve an endpoint URL from a base string or return None."""
    if not base:
        return None
    base = base.rstrip("/")
    # If base already looks like a full endpoint, use it as-is
    if base.endswith(endpoint) or base.endswith(f"/{endpoint}"):
        return base
    return f"{base}/{endpoint.lstrip('/')}"


async def _post_json(url: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    if httpx is None:
        return {"available": False, "endpoint": url, "message": "httpx is not installed."}
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT) as client:
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
            return {"available": True, "endpoint": url, "result": resp.json()}
    except Exception as exc:
        return {"available": False, "endpoint": url, "message": str(exc)}


async def analyze_with_mcp(mint: str, cluster: str, context: Dict[str, Any] | None = None) -> Dict[str, Any]:
    """Call the MCP `/analyze` endpoint for a mint.

    Returns a dict: {available, endpoint, result, message}
    """
    base = settings.mint_llm_mcp_url or DEFAULT_LOCAL_MCP
    url = _make_endpoint(base, "analyze")
    payload = {"mint": mint, "cluster": cluster, "context": context or {}}

    # Try MCP first (if configured)
    if url:
        resp = await _post_json(url, payload)
        if resp.get("available"):
            return resp

    # Fallback to OpenAI if available
    if settings.openai_api_key and httpx is not None:
        try:
            model = settings.openai_model or "gpt-3.5-turbo"
            sys = (
                "You are WalletCopilot analysis assistant. Given the following on-chain context and mint address,\n"
                "produce a JSON object with an 'analysis' field containing: decimals, supply_ui, mint_authority, freeze_authority, top3_ratio, top10_ratio, and hints (list of short strings).\n"
                "If a field is unknown, set it to null. Output only the JSON object (no extra commentary)."
            )
            ctx_lines = []
            if context:
                ctx_lines.append(f"Context: {context}")
            user_content = "\n\n".join(ctx_lines + [f"Mint: {mint}", "Provide the analysis as JSON."])
            headers = {"Authorization": f"Bearer {settings.openai_api_key}", "Content-Type": "application/json"}
            body = {"model": model, "messages": [{"role": "system", "content": sys}, {"role": "user", "content": user_content}], "max_tokens": 400, "temperature": 0.0}
            async with httpx.AsyncClient(timeout=20.0) as client:
                r = await client.post("https://api.openai.com/v1/chat/completions", json=body, headers=headers)
                r.raise_for_status()
                data = r.json()
                choices = data.get("choices") or []
                if choices:
                    text = choices[0].get("message", {}).get("content", "")
                    import json
                    try:
                        parsed = json.loads(text)
                        return {"available": True, "endpoint": "openai", "result": parsed}
                    except Exception:
                        return {"available": True, "endpoint": "openai", "result": {"text": text}}
        except Exception as exc:
            return {"available": False, "endpoint": "openai", "message": str(exc)}

    return {"available": False, "endpoint": url, "message": "MCP not available and no OpenAI key configured."}


async def full_check_with_mcp(mint: str, cluster: str, context: Dict[str, Any] | None = None) -> Dict[str, Any]:
    """Call the MCP `/full_check` endpoint to get the comprehensive check."""
    base = settings.mint_llm_mcp_url or DEFAULT_LOCAL_MCP
    url = _make_endpoint(base, "full_check")
    if not url:
        return {"available": False, "endpoint": None, "message": "MCP URL not configured."}
    payload = {"mint": mint, "cluster": cluster, "context": context or {}}
    return await _post_json(url, payload)


async def assess_with_mcp(mint: str, cluster: str, context: Dict[str, Any] | None = None) -> Dict[str, Any]:
    """Call the MCP `/assess` endpoint to get an investability assessment."""
    base = settings.mint_llm_mcp_url or DEFAULT_LOCAL_MCP
    url = _make_endpoint(base, "assess")
    payload = {"mint": mint, "cluster": cluster, "context": context or {}}

    # Try MCP first
    if url:
        resp = await _post_json(url, payload)
        if resp.get("available"):
            return resp

    # Fallback to OpenAI if available
    if settings.openai_api_key and httpx is not None:
        try:
            model = settings.openai_model or "gpt-3.5-turbo"
            sys = (
                "You are WalletCopilot investment assessor. Given token analysis context (supply, holders, authorities, metadata),\n"
                "produce a JSON object with fields: score (number between -100 and 100), recommendation (one of avoid/high risk/neutral/potential investment), reasons (list of strings).\n"
                "Also include an assessed_at ISO timestamp. Output only the JSON object."
            )
            ctx_lines = []
            if context:
                ctx_lines.append(f"Context: {context}")
            user_content = "\n\n".join(ctx_lines + [f"Mint: {mint}", "Provide the assessment as JSON."])
            headers = {"Authorization": f"Bearer {settings.openai_api_key}", "Content-Type": "application/json"}
            body = {"model": model, "messages": [{"role": "system", "content": sys}, {"role": "user", "content": user_content}], "max_tokens": 400, "temperature": 0.0}
            async with httpx.AsyncClient(timeout=20.0) as client:
                r = await client.post("https://api.openai.com/v1/chat/completions", json=body, headers=headers)
                r.raise_for_status()
                data = r.json()
                choices = data.get("choices") or []
                if choices:
                    text = choices[0].get("message", {}).get("content", "")
                    import json
                    try:
                        parsed = json.loads(text)
                        return {"available": True, "endpoint": "openai", "result": parsed}
                    except Exception:
                        return {"available": True, "endpoint": "openai", "result": {"text": text}}
        except Exception as exc:
            return {"available": False, "endpoint": "openai", "message": str(exc)}

    return {"available": False, "endpoint": url, "message": "MCP not available and no OpenAI key configured."}