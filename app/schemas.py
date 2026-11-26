"""요청 · 응답 형식 (F3017). 라우터가 가져다 쓴다. JSON 키는 snake_case 로 Spring 과 맞춘다."""
from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

TIME = r"^([01]\d|2[0-3]):[0-5]\d$"


class AnalysisSettings(BaseModel):
    """화면 '지표 설정'. 분석가 Tool 에 고정 인자로 넘어간다 (모델이 바꾸지 못한다)"""
    days: int = Field(7, ge=1, le=8, description="분석 기간(일)")
    window_hours: int = Field(3, ge=1, le=12, description="변동성 시간대 묶음(시간)")
    interval: Literal["1m", "30m", "1h"] = "1h"
    rsi_period: int = Field(14, ge=2, le=50)
    bb_period: int = Field(20, ge=5, le=60)
    bb_k: float = Field(2.0, ge=0.5, le=4)
    ma_short: int = Field(5, ge=2, le=59)
    ma_long: int = Field(20, ge=3, le=60)

    @model_validator(mode="after")
    def _ma(self):
        if self.ma_short >= self.ma_long:
            raise ValueError("ma_short 는 ma_long 보다 작아야 합니다.")
        return self


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    session_id: str | None = Field(None, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    settings: AnalysisSettings | None = None


class ChatOut(BaseModel):
    session_id: str
    run_id: str
    intent: str | None
    answer: str
    conditions: dict[str, Any]
    recommended: list[dict[str, Any]]
    excluded: list[dict[str, Any]]
    unjudged: list[dict[str, Any]]
    basis: dict[str, Any] | None
    notices: dict[str, Any]
    replans: int
    stop_reason: str | None
    clarify: str | None
    saved: dict[str, Any] | None
    error: dict[str, str] | None
    schedule: dict[str, Any] | None = Field(None, description="송금 시간대와 캘린더 일정 겹침 판단 (F3023)")
    calendar: dict[str, Any] | None = Field(None, description="캘린더 등록 Tool 결과 (F3023)")
    insights: dict[str, Any] = Field(default_factory=dict, description="분석가 Tool 결과 \"Tool:심볼\" → ok/fail")
    documents: dict[str, Any] | None = Field(None, description="공식 문서 검색(RAG) 결과. 답변의 [n] 이 results[n-1] 을 가리킨다 (F3022)")
    verdict: dict[str, Any] = Field(description="로깅 Agent 의 이상 징후 판정: 정상 · 경고 · 판정 불가 (F3020)")
    elapsed_ms: int
    trace: list[dict[str, Any]]


class PlanIn(BaseModel):
    title: str = Field(min_length=1, max_length=100)
    symbol: str = Field(min_length=1, max_length=20)
    direction: Literal["to_foreign", "to_domestic"]
    amount_krw: int | None = Field(None, ge=0)
    plan_date: date
    start_time: str = Field(pattern=TIME)
    end_time: str = Field(pattern=TIME)
    premium_pct: float | None = None
    memo: str | None = Field(None, max_length=500)
    version: int | None = Field(None, description="수정할 때 읽어 온 버전. 다르면 409 (동시 수정 충돌)")

    @model_validator(mode="after")
    def _order(self):
        if self.end_time <= self.start_time:
            raise ValueError("end_time 은 start_time 보다 늦어야 합니다.")
        return self


class PlanOut(PlanIn):
    id: int
    version: int
    created_at: str
    updated_at: str


class PlanSaveResult(BaseModel):
    plan: PlanOut
    overlaps: list[PlanOut] = Field(description="같은 날짜에 시간이 겹치는 다른 계획. 저장은 막지 않는다")


class LogSession(BaseModel):
    session_id: str
    started_at: str
    last_at: str
    events: int
    runs: int
    tool_calls: int | None
    replans: int | None
    warnings: int | None = Field(None, description="이상 징후 경고가 난 실행 수")
    first_message: str | None


class RunVerdict(BaseModel):
    run_id: str
    session_id: str
    status: Literal["정상", "경고", "판정 불가"]
    flags: list[dict[str, Any]]
    events: int
    judged_at: str
    diagnosis_status: str = Field(description="없음(경고 없음 · LLM 안 부름) · 진행 중 · 완료 · 실패")
    diagnosis: str | None
    diagnosed_at: str | None


class CalendarEventIn(BaseModel):
    plan_id: int = Field(gt=0, description="계획 번호 하나만 받는다. 제목과 시각은 서버가 저장소에서 읽는다")


class LogEvent(BaseModel):
    seq: int
    run_id: str
    event: str
    ts: str
    payload: dict[str, Any]
