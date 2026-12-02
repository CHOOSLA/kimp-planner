"""상태 · Tool 목록 · 그래프 구조 (검증 4.1, 4.2 용)"""
from fastapi import APIRouter
from fastapi.responses import PlainTextResponse

from .. import agent, rag
from ..config import CHAT_MODEL, REPLAN_LIMIT, llm_key
from ..logging_agent import agent as logging_agent
from ..events import bus
from ..tools import describe

router = APIRouter(prefix="/api", tags=["meta"])


@router.get("/health")
def health():
    return {"status": "ok", "llm_configured": bool(llm_key()), "model": CHAT_MODEL,
            "replan_limit": REPLAN_LIMIT,
            "logging_agent": {"attached": logging_agent.handle in bus._subs,
                              "received": logging_agent.received, "failed": logging_agent.failed},
            "rag": dict(rag.health)}


@router.get("/tools")
def tools():
    return describe()


@router.get("/graph", response_class=PlainTextResponse)
def graph():
    return agent.graph_mermaid()
