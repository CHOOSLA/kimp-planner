"""대화 라우터. Agent 실행 한 번 = 요청 한 번."""
from fastapi import APIRouter, HTTPException

from .. import agent, memory
from ..schemas import ChatIn, ChatOut

router = APIRouter(prefix="/api/chat", tags=["chat"])


@router.post("", response_model=ChatOut)
def chat(body: ChatIn):
    # def(동기) 라우터라 FastAPI 가 스레드풀에서 돌린다. LLM 을 기다리는 동안 다른 요청을 막지 않는다
    try:
        return agent.run(body.message, body.session_id, body.settings.model_dump() if body.settings else None)
    except agent.Busy as e:
        raise HTTPException(status_code=409, detail=str(e))


@router.delete("/{session_id}", status_code=204)
def reset(session_id: str):
    """대화 맥락(조건 · 직전 추천)을 비운다. 실행 로그는 그대로 둔다."""
    memory.reset(session_id)
