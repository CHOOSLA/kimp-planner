"""대화 맥락 (F3010)

보관하는 것   확정된 조건, 직전 추천 코인 요약, 최근 대화 3턴(앞부분만)
보관하지 않음 Tool 원본 응답, API 키, 오류 상세

같은 세션의 요청이 동시에 들어오면 조건이 서로 덮어써진다.
세션마다 잠금을 두고 한 번에 한 요청만 실행한다 (Spring 게이트웨이에서 한 번, 여기서 한 번 더).
"""
import threading
from collections import OrderedDict

MAX_SESSIONS = 500
_sessions: "OrderedDict[str, dict]" = OrderedDict()
_locks: dict[str, threading.Lock] = {}
_guard = threading.Lock()

CONDITION_KEYS = ("direction", "amount_krw", "plan_date", "start_time", "end_time", "premium_limit", "symbols")


def lock_for(session_id) -> threading.Lock:
    with _guard:
        return _locks.setdefault(session_id, threading.Lock())


def get(session_id) -> dict:
    with _guard:
        s = _sessions.get(session_id)
        if s is None:
            s = {"conditions": {}, "recommended": [], "history": [], "last_plan_id": None}
            _sessions[session_id] = s
            while len(_sessions) > MAX_SESSIONS:         # 오래된 세션부터 비운다
                old, _ = _sessions.popitem(last=False)
                _locks.pop(old, None)
        _sessions.move_to_end(session_id)
        return s


def merge(previous: dict, analysis: dict) -> dict:
    """이번 요청에서 말한 조건만 갱신하고 나머지는 유지한다."""
    merged = dict(previous)
    for k in CONDITION_KEYS:
        if analysis.get(k) is not None:
            merged[k] = analysis[k]
    return merged


def remember(session_id, conditions, recommended, user, answer):
    s = get(session_id)
    s["conditions"] = conditions
    if recommended is not None:
        s["recommended"] = [{"symbol": r["symbol"], "premium_pct": r["premium_pct"]} for r in recommended]
    s["history"] = (s["history"] + [{"user": user[:200], "answer": answer[:200]}])[-3:]


def reset(session_id):
    with _guard:
        _sessions.pop(session_id, None)
