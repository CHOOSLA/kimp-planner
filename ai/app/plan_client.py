"""계획 저장소 클라이언트. 계획의 원본은 Spring Boot(서비스 백엔드)가 가진다.

Agent 의 '저장' 의도와 FastAPI 의 /api/plans 라우터가 이 함수들을 쓴다.
같은 날짜 겹침 판단과 동시 수정 충돌(낙관적 잠금)은 Spring 쪽에서 한 번에 처리한다.
Spring /api/v1/plans 는 JWT 인증이 필요하므로 요청 미들웨어가 저장한 Authorization 헤더를 그대로 전달한다.
"""
from contextvars import ContextVar
import os

import requests

from . import config  # noqa: F401  .env 를 먼저 읽어 SPRING_URL 을 반영한다

SPRING_URL = os.getenv("SPRING_URL", "http://localhost:8080").rstrip("/")
_session = requests.Session()
_auth_header: ContextVar[str | None] = ContextVar("kimp_auth_header", default=None)


def set_auth_header(value: str | None):
    return _auth_header.set(value)


def reset_auth_header(token) -> None:
    _auth_header.reset(token)


class PlanServiceError(RuntimeError):
    def __init__(self, status, detail):
        super().__init__(detail)
        self.status, self.detail = status, detail


def _call(method, path, **kw):
    headers = dict(kw.pop("headers", None) or {})
    auth = _auth_header.get()
    if auth and "Authorization" not in headers:
        headers["Authorization"] = auth
    try:
        r = _session.request(method, f"{SPRING_URL}/api/v1/plans{path}", headers=headers, timeout=10, **kw)
    except requests.RequestException:
        raise PlanServiceError(503, "계획 저장 서버(Spring)에 연결하지 못했습니다.") from None
    if r.status_code >= 400:
        try:
            body = r.json()
            detail = body.get("detail") or body.get("message")
        except ValueError:
            detail = None
        raise PlanServiceError(r.status_code, detail or "계획 저장 서버 오류입니다.")
    return r.json() if r.content else None


def create(data):
    return _call("POST", "", json=data)


def list_all():
    return _call("GET", "")


def get(plan_id):
    return _call("GET", f"/{plan_id}")


def update(plan_id, data):
    return _call("PUT", f"/{plan_id}", json=data)


def delete(plan_id):
    return _call("DELETE", f"/{plan_id}")
