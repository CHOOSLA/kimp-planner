"""AI 서버 (FastAPI) — Agent 와 Tool 호출을 맡는다

실행 (ai 저장소 루트에서):
    uvicorn app.main:app --port 8000 --reload

화면은 Spring Boot(8080)를 부르고, Spring 이 대화 요청을 이 서버로 넘긴다.
개발 중에는 화면(5500)이 이 서버를 직접 불러도 되도록 CORS 를 열어 둔다.
"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from . import plan_client, rag, store
from .api import calendar, chat, logs, market, meta, plans
from .config import FRONT_ORIGINS, LOGGING_AGENT_ENABLED
from .events import bus
from .logging_agent import agent as logging_agent

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


@asynccontextmanager
async def lifespan(_app):
    store.init()
    if LOGGING_AGENT_ENABLED:          # 이 한 줄을 빼도 Agent 는 그대로 돈다. 기록만 안 쌓인다
        logging_agent.attach(bus)
    rag.start()                        # 공식 문서 수집 · 색인은 백그라운드. 끝나기 전에는 RAG Tool 이 NO_INDEX
    yield
    logging_agent.detach(bus)


app = FastAPI(title="Kimp Planner AI", version="0.2.0", lifespan=lifespan,
              description="김프 송금 플래너 — Agent · Tool 호출 서버")
app.add_middleware(CORSMiddleware, allow_origins=FRONT_ORIGINS, allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def propagate_authorization(request: Request, call_next):
    """Spring 게이트웨이가 전달한 Authorization 헤더를 plan_client 컨텍스트에 실어 콜백 시 유지한다."""
    token = plan_client.set_auth_header(request.headers.get("authorization"))
    try:
        return await call_next(request)
    finally:
        plan_client.reset_auth_header(token)


for r in (chat.router, plans.router, logs.router, calendar.router, market.router, meta.router):
    app.include_router(r)
