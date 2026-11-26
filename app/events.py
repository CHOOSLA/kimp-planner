"""실행 이벤트 발행과 구독 (F3012)

02_Tool_Agent/step5_events.py 와 같은 구조.
    1. 에이전트 쪽에는 emit(…) 만 있다. 누가 듣는지 모른다
    2. 구독(bus.subscribe)을 빼도 에이전트는 그대로 돈다. 기록만 안 쌓인다
"""
import itertools
import threading
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))


class EventBus:
    def __init__(self):
        self._subs = []
        self._seq = itertools.count(1)
        self._lock = threading.Lock()

    def subscribe(self, fn):
        self._subs.append(fn)

    def unsubscribe(self, fn):
        if fn in self._subs:
            self._subs.remove(fn)

    def publish(self, event, session_id, run_id, payload=None):
        # payload 는 dict 하나로 받는다. 키워드로 받으면 payload 안의 'run_id' 같은 키가 인자와 부딪힌다
        payload = dict(payload or {})
        with self._lock:
            seq = next(self._seq)
        msg = {"seq": seq, "event": event, "session_id": session_id, "run_id": run_id,
               "ts": datetime.now(KST).isoformat(timespec="milliseconds"), "payload": payload}
        for fn in list(self._subs):
            try:
                fn(msg)
            except Exception:
                pass            # 구독자가 고장 나도 메인 흐름은 계속
        return msg


bus = EventBus()
