from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import traceback
import logging

logger = logging.getLogger("walletcopilot")
logging.basicConfig(level=logging.INFO)

app = FastAPI(
    title="WalletCopilot API",
    description="FastAPI backend for WalletCopilot",
    version="0.1.0",
)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",  # Vite default port
        "http://localhost:3000",  # Alternative React dev server
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Token analysis endpoints (proxied to a separate MCP/LLM tool if configured)
try:
    from backend.token_analyzer import router as token_router
    app.include_router(token_router, prefix="/api")
except Exception:
    logger.exception("Failed to include token_analyzer router")
    traceback.print_exc()

# Chat endpoint to proxy conversations to a separate MCP/LLM server (optional)
try:
    from backend.chat import router as chat_router
    app.include_router(chat_router, prefix="/api")
except Exception:
    logger.exception("Failed to include chat router")
    traceback.print_exc()

# News endpoint to provide recent events for mints
try:
    from backend.news import router as news_router
    app.include_router(news_router, prefix="/api")
except Exception:
    logger.exception("Failed to include news router")
    traceback.print_exc()

# Token metadata endpoint (prices, market data)
try:
    from fastapi import Query
    from backend.token_metadata import get_token_metadata, fetch_jupiter_price
    
    @app.get("/api/token/metadata")
    async def token_metadata(mint: str = Query(...), cluster: str = Query("devnet")):
        try:
            result = await get_token_metadata(mint, cluster)
            if result.get("error"):
                from fastapi import HTTPException
                raise HTTPException(status_code=404, detail=result.get("error"))
            return result
        except Exception as e:
            from fastapi import HTTPException
            raise HTTPException(status_code=500, detail=str(e))

    @app.get("/api/price")
    async def prices(ids: str = Query(...)):
        """Fetch price info for one or more comma-separated token mint IDs in parallel.

        Example: `/api/price?ids=So11111111111111111111111111111111111111112,EPjFW...`
        Returns a mapping of id -> price object or null. Each price object includes a `source` field when available.
        """
        try:
            ids_list = [i.strip() for i in ids.split(",") if i.strip()]

            async def _fetch_safe(_id: str):
                try:
                    p = await fetch_jupiter_price(_id)
                    return (_id, p)
                except Exception as e:
                    logger.exception('Price fetch error for %s: %s', _id, e)
                    return (_id, None)

            # Run all price lookups concurrently to speed up responses
            import asyncio
            tasks = [_fetch_safe(_id) for _id in ids_list]
            results = await asyncio.gather(*tasks)
            out = {k: v for k, v in results}
            return out
        except Exception as e:
            from fastapi import HTTPException
            raise HTTPException(status_code=500, detail=str(e))
except Exception:
    pass


@app.get("/")
async def root():
    return {"message": "Welcome to WalletCopilot API"}


@app.get("/api/health")
async def health_check():
    return JSONResponse(
        status_code=200,
        content={"status": "healthy", "service": "WalletCopilot API"},
    )

@app.get("/api/routes")
async def list_routes():
    """Return a list of registered route paths for debugging."""
    paths = sorted({r.path for r in app.routes})
    return {"routes": paths}


@app.get("/api/token/analyze")
async def token_analyze(mint: str, cluster: str = "devnet"):
    """Fallback token analyze route that forwards to backend.token_analyzer.analyze_token when available."""
    try:
        from backend.token_analyzer import analyze_token
    except Exception as e:
        # Module not available or import failed
        from fastapi import HTTPException
        raise HTTPException(status_code=501, detail=f"Token analyzer not available: {e}")

    try:
        # Call the analyzer directly and return its result
        result = await analyze_token(mint=mint, cluster=cluster)
        return result
    except Exception as e:
        from fastapi import HTTPException
        raise HTTPException(status_code=500, detail=str(e))


# Simple server-side RPC proxy endpoints to support browser clients behind restrictive RPCs.
# These endpoints avoid CORS / 403 issues by performing RPC calls server-side and returning results.
try:
    from backend.token_analyzer import rpc_request as _rpc_request
    from fastapi import Query

    @app.get("/api/rpc/balance")
    async def rpc_balance(owner: str = Query(...), cluster: str = Query("devnet")):
        try:
            # telemetry: note that a proxy was used
            try:
                from .monitoring import increment
                increment("proxy_balance")
            except Exception:
                pass

            # Prefer Helius if configured
            from .helius import get_helius_rpc_url
            helius = await get_helius_rpc_url(cluster)
            if helius:
                rpc_url = helius
            else:
                rpc_url = f"https://api.{cluster}.solana.com"
            res = await _rpc_request("getBalance", [owner, {"commitment": "confirmed"}], rpc_url)
            return {"balance": res}
        except Exception as e:
            from fastapi import HTTPException
            raise HTTPException(status_code=502, detail=str(e))

    @app.get("/api/rpc/tokens")
    async def rpc_tokens(owner: str = Query(...), cluster: str = Query("devnet")):
        try:
            # telemetry
            try:
                from .monitoring import increment
                increment("proxy_tokens")
            except Exception:
                pass

            from .helius import get_helius_rpc_url
            helius = await get_helius_rpc_url(cluster)
            if helius:
                rpc_url = helius
            else:
                rpc_url = f"https://api.{cluster}.solana.com"
            # Request parsed token accounts by owner
            res = await _rpc_request("getParsedTokenAccountsByOwner", [owner, {"programId": "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"}], rpc_url)
            return res
        except Exception as e:
            from fastapi import HTTPException
            raise HTTPException(status_code=502, detail=str(e))

    @app.get("/api/rpc/txs")
    async def rpc_txs(owner: str = Query(...), cluster: str = Query("devnet"), limit: int = Query(10)):
        try:
            # telemetry
            try:
                from .monitoring import increment
                increment("proxy_txs")
            except Exception:
                pass

            from .helius import get_helius_rpc_url
            helius = await get_helius_rpc_url(cluster)
            if helius:
                rpc_url = helius
            else:
                rpc_url = f"https://api.{cluster}.solana.com"

            sigs = await _rpc_request("getSignaturesForAddress", [owner, {"limit": limit}], rpc_url)
            # Fetch parsed transactions for each signature (best-effort)
            results = []
            for s in sigs or []:
                sig = s.get("signature")
                try:
                    tx = await _rpc_request("getParsedTransaction", [sig, {"commitment": "confirmed"}], rpc_url)
                except Exception:
                    tx = None
                results.append({"signature": sig, "meta": s, "tx": tx})
            return {"signatures": sigs, "transactions": results}
        except Exception as e:
            from fastapi import HTTPException
            raise HTTPException(status_code=502, detail=str(e))

    @app.get("/api/rpc/largest_accounts")
    async def rpc_largest_accounts(mint: str = Query(...), cluster: str = Query("devnet")):
        try:
            # telemetry
            try:
                from .monitoring import increment
                increment("proxy_largest_accounts")
            except Exception:
                pass

            from .helius import get_helius_rpc_url
            helius = await get_helius_rpc_url(cluster)
            if helius:
                rpc_url = helius
            else:
                rpc_url = f"https://api.{cluster}.solana.com"

            res = await _rpc_request("getTokenLargestAccounts", [mint, {"commitment": "confirmed"}], rpc_url)
            return res
        except Exception as e:
            from fastapi import HTTPException
            raise HTTPException(status_code=502, detail=str(e))

    # Admin: metrics and RPC status
    try:
        from .monitoring import get_metrics, check_rpc_url

        @app.get("/api/admin/metrics")
        async def admin_metrics():
            return get_metrics()

        @app.get("/api/admin/rpc_status")
        async def admin_rpc_status():
            from .config import settings
            out = {}
            # Check configured Solana RPC URL
            sol_url = settings.solana_rpc_url
            out['solana_rpc_url'] = {'url': sol_url}
            sol_check = await check_rpc_url(sol_url)
            out['solana_rpc_url']['status'] = sol_check

            # Check helius if present
            try:
                from .helius import get_helius_rpc_url
                helius = await get_helius_rpc_url('devnet')
                out['helius'] = {'configured': bool(helius), 'url': helius}
                if helius:
                    out['helius']['status'] = await check_rpc_url(helius)
            except Exception as e:
                out['helius'] = {'configured': False, 'error': str(e)}

            return out
    except Exception:
        pass
except Exception:
    # If token_analyzer.rpc_request not available, skip adding proxy routes
    pass


@app.get("/api/hello")
async def hello():
    return {"message": "Hello from FastAPI!"}


@app.on_event("startup")
async def startup_checks():
    """Log important configuration about external services and keys for debugging."""
    try:
        from .config import settings
        logger.info(f"SOLANA_RPC_URL={settings.solana_rpc_url}")
        logger.info(f"HELIUS configured? {'yes' if settings.helius_api_key else 'no'}")
        logger.info(f"MCP configured? {'yes' if settings.mint_llm_mcp_url else 'no'}")
        logger.info(f"OpenAI configured? {'yes' if settings.openai_api_key else 'no'} (model={settings.openai_model})")
        logger.info(f"Jupiter API key configured? {'yes' if settings.jup_api_key else 'no'}")
        if not (settings.mint_llm_mcp_url or settings.openai_api_key):
            logger.warning('Neither MCP URL nor OpenAI API key is configured — LLM-based analysis will be unavailable.')
    except Exception as e:
        logger.exception('Failed to run startup checks: %s', e)

