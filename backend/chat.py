from typing import Any, Dict, Optional
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .chat_tool import chat_with_mcp

router = APIRouter()


class ChatRequest(BaseModel):
    message: str
    context: Optional[Dict[str, Any]] = None


class ChatResponse(BaseModel):
    available: bool
    result: Optional[Dict[str, Any]] = None
    message: Optional[str] = None


@router.post("/chat", response_model=ChatResponse)
async def chat(req: ChatRequest):
    try:
        result = await chat_with_mcp(req.message, req.context)
        if result.get("available"):
            return {"available": True, "result": result.get("result")}
        return {"available": False, "message": result.get("message")}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
