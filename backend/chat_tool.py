"""Chat MCP client stub.

Forwards chat messages to an external chat MCP server configured by
`CHAT_MCP_URL` (see `backend.config.settings.chat_mcp_url`). Returns a
structured response containing availability and reply.
"""
from typing import Any, Dict

try:
    import httpx
except Exception:  # pragma: no cover
    httpx = None

from .config import settings


async def chat_with_mcp(message: str, context: Dict[str, Any] | None = None) -> Dict[str, Any]:
    """Attempt to get a chat response.

    Priority:
      1) Forward to external MCP chat endpoint (if configured)
      2) If not configured and OPENAI_API_KEY is present, call OpenAI Chat Completions
      3) Otherwise return unavailable
    """
    # 1) Forward to MCP server if configured
    url = settings.chat_mcp_url
    payload = {"message": message, "context": context or {}}

    if url and httpx is not None:
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(url, json=payload)
                resp.raise_for_status()
                return {"available": True, "result": resp.json()}
        except Exception as exc:
            # Log and fall back to OpenAI if possible
            pass

    # 2) Fallback to OpenAI if API key provided
    if settings.openai_api_key and httpx is not None:
        # Try to enrich context by running server-side analysis for any tokens in context
        analyses = {}
        tokens = (context or {}).get("tokens") or []
        try:
            # Import here to avoid circular import at module load
            from .token_analyzer import analyze_token

            for t in tokens[:5]:  # limit to first 5 tokens
                mint = t.get("mint")
                if not mint:
                    continue
                try:
                    # Call the analyzer directly (returns dict)
                    a = await analyze_token(mint=mint, cluster=context.get("cluster", "devnet"))
                    analyses[mint] = a
                except Exception:
                    analyses[mint] = {"error": "analysis failed"}
        except Exception:
            analyses = {}

        # Build prompt
        sys = (
            "You are WalletCopilot assistant. Use the provided token analyses and context to answer the user's question. "
            "If data is missing, say so. Provide a concise answer and list the key reasons and a confidence level." 
        )

        ctx_lines = [f"User context: publicKey={str((context or {}).get('publicKey'))}"]
        if analyses:
            for mint, a in analyses.items():
                ctx_lines.append(f"Analysis for {mint}: {a.get('overview') or a.get('analysis') or a}")
        if (context or {}).get('selectedMint'):
            ctx_lines.append(f"Selected mint: {(context or {}).get('selectedMint')}")

        user_content = "\n\n".join(["\n".join(ctx_lines), "User question:", message])

        model = settings.openai_model or "gpt-3.5-turbo"
        headers = {"Authorization": f"Bearer {settings.openai_api_key}", "Content-Type": "application/json"}
        body = {"model": model, "messages": [{"role": "system", "content": sys}, {"role": "user", "content": user_content}], "max_tokens": 600, "temperature": 0.2}

        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                r = await client.post("https://api.openai.com/v1/chat/completions", json=body, headers=headers)
                r.raise_for_status()
                data = r.json()
                # Extract reply
                reply = None
                if data:
                    choices = data.get("choices") or []
                    if choices:
                        reply = choices[0].get("message", {}).get("content")
                return {"available": True, "result": {"text": reply, "model": model, "raw": data}}
        except Exception as exc:
            return {"available": False, "message": str(exc)}

    # 3) Not available
    return {"available": False, "message": "No chat MCP configured and no OpenAI key available."}
