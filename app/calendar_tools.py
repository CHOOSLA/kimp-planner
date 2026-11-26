"""캘린더 연동 Tool (심화 F3023) — 3일차 step4_calendar_tools.py 의 모양을 그대로 옮겼다

핵심 하나
    Tool 의 입력과 출력(ok/fail 모양)은 그대로 두고, 뒤의 '달력 구현체'만 바꿔 끼운다.
    CALENDAR_BACKEND=local(기본) · google

    LocalCalendar   — SQLite 파일 달력 (busy · insert · find 세 메서드)
    GoogleCalendar  — 이름과 반환 모양은 같고, 안에서 부르는 API 만 다르다
    get_free_busy · create_calendar_event — 로컬 서버 API 툴 두 개. 구글이라는 말이 한 번도 나오지 않는다
    is_free · free_windows — 송금 시간대가 일정과 겹치는지 판정하는 순수 함수

등록 Tool 은 계획 식별자(plan_id) 하나만 받는다. 제목과 시각은 서버가 계획 저장소(Spring)에서 읽는다.
모델이 제목·시각을 지어낼 자리가 없다.

동시성: 같은 계획을 두 번(또는 동시에) 등록해도 일정은 하나다.
    로컬은 plan_id UNIQUE + INSERT OR IGNORE, 구글은 plan_id 로 만든 고정 이벤트 id (중복이면 409 → 기존 것 반환).
"""
import os
import sqlite3
import threading
from datetime import datetime

from . import plan_client
from .config import DATA_DIR
from .tool_base import Tool, fail, ok

KST_OFFSET = "+09:00"


class LocalCalendar:                     # 로컬 저장소 구현체
    def __init__(self, path=None):
        self.path = path or str(DATA_DIR / "calendar.db")
        if self.path != ":memory:":
            DATA_DIR.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.path, check_same_thread=False, timeout=10)
        self.db.execute("CREATE TABLE IF NOT EXISTS ev(id INTEGER PRIMARY KEY, summary TEXT, start TEXT, end TEXT, "
                        "plan_id INTEGER UNIQUE)")
        self.lock = threading.Lock()

    def busy(self, day):
        with self.lock:
            rows = self.db.execute("SELECT summary, start, end FROM ev WHERE substr(start,1,10)=? ORDER BY start", (day,))
            return [{"start": s, "end": e, "summary": t} for t, s, e in rows]

    def find(self, plan_id):
        with self.lock:
            r = self.db.execute("SELECT id, start, end FROM ev WHERE plan_id=?", (plan_id,)).fetchone()
        return {"event_id": f"local-{r[0]}", "start": r[1], "end": r[2]} if r else None

    def insert(self, summary, start, end, plan_id=None):
        with self.lock:
            cur = self.db.execute("INSERT OR IGNORE INTO ev(summary, start, end, plan_id) VALUES(?,?,?,?)",
                                  (summary, start, end, plan_id))
            self.db.commit()
            created = cur.rowcount == 1
        found = self.find(plan_id) if plan_id is not None else {"event_id": f"local-{cur.lastrowid}"}
        return found["event_id"], created


class GoogleCalendar:                    # 같은 이름, 같은 반환 모양
    def __init__(self, service, cid="primary"):
        self.s, self.cid = service, cid

    @staticmethod
    def event_id(plan_id):               # 구글 이벤트 id 는 a-v · 0-9 만 쓴다. plan_id 로 고정해 중복 등록을 막는다
        return f"kimpplan{plan_id}"

    def busy(self, day):
        body = {"timeMin": f"{day}T00:00:00{KST_OFFSET}", "timeMax": f"{day}T23:59:59{KST_OFFSET}",
                "timeZone": "Asia/Seoul",          # 없으면 응답이 UTC(…Z)로 온다
                "items": [{"id": self.cid}]}
        r = self.s.freebusy().query(body=body).execute()["calendars"][self.cid]
        if r.get("errors"):                        # 못 읽었으면 '비어 있음'이 아니다
            raise LookupError(r["errors"][0].get("reason"))
        return [{"start": b["start"], "end": b["end"], "summary": None} for b in r.get("busy", [])]

    def find(self, plan_id):
        try:
            e = self.s.events().get(calendarId=self.cid, eventId=self.event_id(plan_id)).execute()
        except Exception:
            return None
        return {"event_id": e["id"], "start": e["start"]["dateTime"], "end": e["end"]["dateTime"]}

    def insert(self, summary, start, end, plan_id=None):
        body = {"summary": summary, "start": {"dateTime": start}, "end": {"dateTime": end}}
        if plan_id is not None:
            body["id"] = self.event_id(plan_id)
        try:
            return self.s.events().insert(calendarId=self.cid, body=body).execute()["id"], True
        except Exception as e:
            if plan_id is not None and "409" in str(e):     # 이미 등록됨 (동시 등록 포함)
                return self.event_id(plan_id), False
            raise


def google_service():
    """token.json(scripts/google_auth.py 로 한 번 만든다)으로 Calendar API 클라이언트를 만든다."""
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from .config import BACKEND
    token = os.getenv("GOOGLE_TOKEN_PATH", str(BACKEND / "token.json"))
    creds = Credentials.from_authorized_user_file(token, ["https://www.googleapis.com/auth/calendar"])
    return build("calendar", "v3", credentials=creds, cache_discovery=False)


_calendar = None
_calendar_lock = threading.Lock()


def calendar():
    """설정에 따라 구현체 하나를 만든다. Tool 은 이 함수가 준 것만 쓴다."""
    global _calendar
    with _calendar_lock:
        if _calendar is None:
            backend = os.getenv("CALENDAR_BACKEND", "local").lower()
            _calendar = GoogleCalendar(google_service(), os.getenv("GOOGLE_CALENDAR_ID", "primary")) \
                if backend == "google" else LocalCalendar()
        return _calendar


def use_calendar(cal):
    """구현체 바꿔 끼우기 (시험 · 데모용)"""
    global _calendar
    with _calendar_lock:
        _calendar = cal


# ── Tool 함수 ────────────────────────────────────────────────
def get_free_busy(date: str):
    try:
        datetime.strptime(date, "%Y-%m-%d")
    except (TypeError, ValueError):
        return fail("BAD_ARGUMENT", "날짜는 YYYY-MM-DD 형식입니다.")
    try:
        busy = calendar().busy(date)
    except Exception:
        return fail("UPSTREAM_ERROR", "달력을 읽지 못했습니다.")
    return ok({"date": date, "busy": busy})


def create_calendar_event(plan_id: int):
    if not isinstance(plan_id, int) or plan_id <= 0:
        return fail("BAD_ARGUMENT", "plan_id 는 양의 정수입니다.")
    try:
        p = plan_client.get(plan_id)                 # 값은 서버가 저장소에서 읽는다
    except plan_client.PlanServiceError as e:
        if e.status == 404:
            return fail("NOT_FOUND", f"{plan_id}번 계획이 없습니다.")
        return fail("UPSTREAM_ERROR", "계획 저장소를 읽지 못했습니다.")
    if not (p.get("plan_date") and p.get("start_time") and p.get("end_time")):   # 빈 값은 채우지 않는다
        return fail("BAD_ARGUMENT", "날짜와 시작·종료 시각이 있어야 등록합니다.")
    start = f"{p['plan_date']}T{p['start_time']}:00{KST_OFFSET}"
    end = f"{p['plan_date']}T{p['end_time']}:00{KST_OFFSET}"
    try:
        cal = calendar()
        existing = cal.find(plan_id)
        if existing:
            return ok({**existing, "plan_id": plan_id, "created": False, "summary": p["title"]})
        eid, created = cal.insert(p["title"], start, end, plan_id)
    except Exception:
        return fail("UPSTREAM_ERROR", "달력에 쓰지 못했습니다.")
    return ok({"event_id": eid, "plan_id": plan_id, "start": start, "end": end, "created": created, "summary": p["title"]})


# ── 일정 겹침 판정 (순수 함수) ────────────────────────────────
def _dt(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def is_free(busy, start, end):
    """후보 구간이 바쁜 구간과 겹치지 않으면 True"""
    s, e = _dt(start), _dt(end)
    return all(e <= _dt(b["start"]) or s >= _dt(b["end"]) for b in busy)


def free_windows(busy, start, end):
    """[start, end) 안에서 일정이 없는 구간들 (HH:MM 쌍)"""
    s, e = _dt(start), _dt(end)
    out, cur = [], s
    for b in sorted(busy, key=lambda b: _dt(b["start"])):
        bs, be = _dt(b["start"]), _dt(b["end"])
        if be <= cur or bs >= e:
            continue
        if bs > cur:
            out.append((cur, bs))
        cur = max(cur, be)
    if cur < e:
        out.append((cur, e))
    return [(a.strftime("%H:%M"), b.strftime("%H:%M")) for a, b in out]


CALENDAR_TOOLS = [
    Tool(name="get_free_busy", kind="local",
         description="송금 날짜와 시간대가 정해졌을 때, 그 날 사용자의 일정(바쁜 시간)을 확인해 송금 시간대가 비어 있는지 판단할 때 부른다.",
         parameters={"type": "object", "properties": {"date": {"type": "string", "description": "YYYY-MM-DD"}},
                     "required": ["date"]},
         func=get_free_busy),
    Tool(name="create_calendar_event", kind="local",
         description="사용자가 저장한 송금 계획을 캘린더에 등록해 달라고 할 때 부른다. 계획 번호(plan_id)만 넘긴다. "
                     "제목과 시각은 서버가 계획 저장소에서 읽는다.",
         parameters={"type": "object", "properties": {"plan_id": {"type": "integer"}}, "required": ["plan_id"]},
         func=create_calendar_event),
]
