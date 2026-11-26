"""캘린더 라우터 (심화 F3023). Agent 가 부르는 Tool 을 화면에도 그대로 열어 둔다.

응답은 Tool 과 같은 ok/fail 모양이다. 구현체(local · google)가 바뀌어도 이 모양은 그대로다.
"""
from fastapi import APIRouter

from ..schemas import CalendarEventIn
from ..tools import TOOLS

router = APIRouter(prefix="/api/calendar", tags=["calendar"])


@router.get("/busy")
def busy(date: str):
    return TOOLS["get_free_busy"].run(date=date)


@router.post("/events")
def register(body: CalendarEventIn):
    return TOOLS["create_calendar_event"].run(plan_id=body.plan_id)
