"""실행 로그 라우터 (F3014 · F3020). 목록 · 상세 · 판정 · 삭제만 둔다. 수정 API 는 일부러 없다."""
from fastapi import APIRouter, HTTPException

from .. import store
from ..schemas import LogEvent, LogSession, RunVerdict

router = APIRouter(prefix="/api/logs", tags=["logs"])


@router.get("", response_model=list[LogSession])
def list_sessions():
    return store.list_sessions()


@router.get("/{session_id}", response_model=list[LogEvent])
def session_detail(session_id: str):
    events = store.session_events(session_id)
    if not events:
        raise HTTPException(status_code=404, detail="그런 실행 로그가 없습니다.")
    return events


@router.get("/{session_id}/verdicts", response_model=list[RunVerdict])
def session_verdicts(session_id: str):
    """로깅 Agent 가 실행마다 내린 이상 징후 판정(규칙)과 진단(LLM, 경고가 난 실행만). 둘은 다른 칸이다"""
    if not store.session_events(session_id):
        raise HTTPException(status_code=404, detail="그런 실행 로그가 없습니다.")
    return store.session_verdicts(session_id)


@router.delete("/{session_id}", status_code=204)
def delete_session(session_id: str):
    if store.delete_session(session_id) == 0:
        raise HTTPException(status_code=404, detail="그런 실행 로그가 없습니다.")
