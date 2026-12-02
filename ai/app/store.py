"""실행 로그 저장소 (SQLite). 로깅 Agent 와 /api/logs 라우터만 이 파일을 쓴다.

run_events  이벤트 한 건이 한 행, 세션 단위로 묶어 조회한다 (F3013 · F3014)
            수정 함수는 두지 않는다. 기록을 고칠 수 있으면 관찰의 의미가 사라진다
계획(plans)의 원본은 Spring Boot 가 가진다 → plan_client.py

여러 요청 스레드가 동시에 쓰므로 WAL 모드로 연다. 읽기는 쓰기를 기다리지 않고, 쓰기끼리는 busy_timeout 동안 줄을 선다.
"""
import json
import sqlite3
from contextlib import contextmanager

from .config import DATA_DIR, DB_PATH


@contextmanager
def connect():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB_PATH, timeout=10)
    c.row_factory = sqlite3.Row
    try:
        yield c
        c.commit()
    finally:
        c.close()


def init():
    with connect() as c:
        c.execute("PRAGMA journal_mode=WAL")
        c.executescript("""
        CREATE TABLE IF NOT EXISTS run_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL, run_id TEXT NOT NULL, seq INTEGER NOT NULL,
            event TEXT NOT NULL, ts TEXT NOT NULL, payload TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS run_events_session ON run_events(session_id, seq);
        CREATE INDEX IF NOT EXISTS run_events_run ON run_events(run_id, seq);
        -- 이상 징후 판정 (F3020). 규칙 판정과 LLM 진단을 다른 칸에 둔다. 진단은 경고 수에 섞이지 않는다
        CREATE TABLE IF NOT EXISTS run_verdicts (
            run_id TEXT PRIMARY KEY, session_id TEXT NOT NULL,
            status TEXT NOT NULL, flags TEXT NOT NULL, events INTEGER NOT NULL, judged_at TEXT NOT NULL,
            diagnosis_status TEXT NOT NULL DEFAULT '없음', diagnosis TEXT, diagnosed_at TEXT);
        """)


def append_event(msg: dict):
    with connect() as c:
        c.execute("INSERT INTO run_events (session_id, run_id, seq, event, ts, payload) VALUES (?,?,?,?,?,?)",
                  (msg["session_id"], msg["run_id"], msg["seq"], msg["event"], msg["ts"],
                   json.dumps(msg["payload"], ensure_ascii=False, default=str)))


def list_sessions():
    with connect() as c:
        rows = c.execute("""
            SELECT session_id, MIN(ts) AS started_at, MAX(ts) AS last_at, COUNT(*) AS events,
                   COUNT(DISTINCT run_id) AS runs,
                   SUM(event='tool.call') AS tool_calls,
                   SUM(event='decision' AND json_extract(payload, '$.kind')='replan') AS replans,
                   (SELECT COUNT(*) FROM run_verdicts v WHERE v.session_id=e.session_id AND v.status='경고') AS warnings,
                   (SELECT json_extract(payload, '$.user') FROM run_events f
                     WHERE f.session_id=e.session_id AND f.event='session.start' ORDER BY seq LIMIT 1) AS first_message
            FROM run_events e GROUP BY session_id ORDER BY last_at DESC""").fetchall()
    return [dict(r) for r in rows]


def session_events(session_id):
    with connect() as c:
        rows = c.execute("SELECT seq, run_id, event, ts, payload FROM run_events WHERE session_id=? ORDER BY seq",
                         (session_id,)).fetchall()
    return [{**dict(r), "payload": json.loads(r["payload"])} for r in rows]


def delete_session(session_id):
    with connect() as c:
        c.execute("DELETE FROM run_verdicts WHERE session_id=?", (session_id,))
        return c.execute("DELETE FROM run_events WHERE session_id=?", (session_id,)).rowcount


def run_events(run_id):
    with connect() as c:
        rows = c.execute("SELECT seq, event, ts, payload FROM run_events WHERE run_id=? ORDER BY seq", (run_id,)).fetchall()
    return [{**dict(r), "payload": json.loads(r["payload"])} for r in rows]


# ── 판정 · 진단 ──────────────────────────────────────────────
def save_verdict(run_id, session_id, verdict, judged_at, diagnosis_status):
    with connect() as c:
        c.execute("INSERT INTO run_verdicts (run_id, session_id, status, flags, events, judged_at, diagnosis_status) "
                  "VALUES (?,?,?,?,?,?,?) ON CONFLICT(run_id) DO UPDATE SET status=excluded.status, flags=excluded.flags, "
                  "events=excluded.events, judged_at=excluded.judged_at, diagnosis_status=excluded.diagnosis_status",
                  (run_id, session_id, verdict["status"], json.dumps(verdict["flags"], ensure_ascii=False, default=str),
                   verdict["events"], judged_at, diagnosis_status))


def save_diagnosis(run_id, status, text, at):
    with connect() as c:
        c.execute("UPDATE run_verdicts SET diagnosis_status=?, diagnosis=?, diagnosed_at=? WHERE run_id=?",
                  (status, text, at, run_id))


def _verdict(r):
    return {**dict(r), "flags": json.loads(r["flags"])} if r else None


def verdict(run_id):
    with connect() as c:
        return _verdict(c.execute("SELECT * FROM run_verdicts WHERE run_id=?", (run_id,)).fetchone())


def session_verdicts(session_id):
    with connect() as c:
        rows = c.execute("SELECT * FROM run_verdicts WHERE session_id=? ORDER BY judged_at", (session_id,)).fetchall()
    return [_verdict(r) for r in rows]


def latest_verdict(session_id):
    with connect() as c:
        return _verdict(c.execute("SELECT * FROM run_verdicts WHERE session_id=? ORDER BY judged_at DESC LIMIT 1",
                                  (session_id,)).fetchone())
