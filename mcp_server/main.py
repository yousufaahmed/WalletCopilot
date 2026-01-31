"""Minimal MCP server exposing analysis and chat helpers.

This is intentionally small — it can be run independently and configured via
`MCPSettings` in `config.py`. The server exposes the endpoints an LLM can
call to run tools and obtain structured results.
"""
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import Any, Dict, List, Optional

from .config import settings
from . import tools

app = FastAPI(title="WalletCopilot MCP Server")


class AnalyzeRequest(BaseModel):
    mint: str
    cluster: Optional[str] = "devnet"
    context: Optional[Dict[str, Any]] = None


class AnalyzeResponse(BaseModel):
    available: bool
    result: Optional[Dict[str, Any]] = None
    message: Optional[str] = None


class ChatRequest(BaseModel):
    message: str
    context: Optional[Dict[str, Any]] = None


class ChatResponse(BaseModel):
    available: bool
    answer: Optional[str] = None
    sources: Optional[List[Dict[str, Any]]] = None
    message: Optional[str] = None


@app.get("/")
async def root():
    return {"service": "walletcopilot-mcp", "status": "ok"}


@app.post("/analyze", response_model=AnalyzeResponse)
async def analyze(req: AnalyzeRequest):
    try:
        result = await tools.analyze_mint(req.mint, req.cluster or "devnet")
        if result.get("error"):
            return {"available": False, "message": result.get("error")}
        # Add a short textual summary to help LLMs
        summary = " ".join(result.get("hints", [])[:3])
        out = {"available": True, "result": {"analysis": result, "summary": summary}}
        return out
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# Full token check endpoint exposes a broader set of checks
class FullCheckRequest(BaseModel):
    mint: str
    cluster: Optional[str] = "devnet"


class FullCheckResponse(BaseModel):
    available: bool
    result: Optional[Dict[str, Any]] = None
    message: Optional[str] = None


@app.post("/full_check", response_model=FullCheckResponse)
async def full_check(req: FullCheckRequest):
    try:
        res = await tools.full_token_check(req.mint, req.cluster or "devnet")
        if res.get("error"):
            return {"available": False, "message": res.get("error")}
        return {"available": True, "result": res}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# Assess investability using deterministic heuristics (scoring + recommendation)
class AssessRequest(BaseModel):
    mint: str
    cluster: Optional[str] = "devnet"


class AssessResponse(BaseModel):
    available: bool
    result: Optional[Dict[str, Any]] = None
    message: Optional[str] = None


@app.post("/assess", response_model=AssessResponse)
async def assess(req: AssessRequest):
    try:
        res = await tools.assess_investability(req.mint, req.cluster or "devnet")
        if res.get("error"):
            return {"available": False, "message": res.get("error")}
        return {"available": True, "result": res}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/chat", response_model=ChatResponse)
async def chat(req: ChatRequest):
    """A tiny conversational layer that can call tools and return an answer.

    Note: This is NOT a full LLM. The idea is to give your LLM a place to
    call tools in a predictable way. For example, an LLM can call `/analyze`
    first, then call `/chat` to synthesize a user-facing answer.
    """
    msg = req.message.lower()
    ctx = req.context or {}
    try:
        # If a user asks about concentration or top holders, compute for tokens in context
        if "top" in msg or "holder" in msg or "concentration" in msg:
            tokens = ctx.get("tokens") or []
            if not tokens:
                return {"available": False, "message": "No token context provided."}
            # analyze all tokens and pick highest top3_ratio
            best = None
            for t in tokens:
                mint = t.get("mint")
                if not mint:
                    continue
                a = await tools.analyze_mint(mint, ctx.get("cluster", "devnet"))
                if a.get("top3_ratio") is not None:
                    if not best or (a["top3_ratio"] > best["top3_ratio"]):
                        best = {"mint": mint, **a}
            if not best:
                return {"available": True, "answer": "No top holder data available for your tokens.", "sources": []}

            ans = f"Token {best['mint']} has top 3 holders controlling {(best['top3_ratio'] * 100):.2f}% of supply (risk_score: {best.get('risk_score')})."
            return {"available": True, "answer": ans, "sources": [{"tool": "analyze_mint", "mint": best['mint']}]}

        # Fallback: try to call analyze if user mentions a mint
        words = req.message.split()
        possible = [w for w in words if len(w) > 30]
        if possible:
            mint = possible[0]
            a = await tools.analyze_mint(mint, ctx.get("cluster", "devnet"))
            if a.get("error"):
                return {"available": False, "message": "Could not analyze mint"}
            ans = f"Analysis for {mint}: {' '.join(a.get('hints', [])[:2])}"
            return {"available": True, "answer": ans, "sources": [{"tool": "analyze_mint", "mint": mint}]}

        return {"available": False, "message": "I don't understand the question; try asking about top holders or include a mint address."}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/tools")
async def list_tools():
    return {"tools": ["analyze_mint", "get_largest_accounts", "simple_news_for_mint", "full_token_check", "assess_investability"]}


# uvicorn.run if executed directly
if __name__ == "__main__":
    import uvicorn

    uvicorn.run("mcp_server.main:app", host=settings.host, port=settings.port, reload=False)
