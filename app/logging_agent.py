"""로깅 서브 Agent (F3013 · 심화 F3020)

수집 · 저장 (F3013)
    이벤트를 구독해 세션 단위 실행 로그에 발생 순서대로 덧붙인다.
    수집과 저장에는 LLM 을 부르지 않는다. 받은 이벤트를 가공하지 않고 그대로 남긴다.
    저장이 실패해도 대화는 정상 동작한다 (EventBus 가 구독자 예외를 삼킨다).

판정 · 진단 (F3020) — 3일차 step3 의 모양
    실행이 끝나는 이벤트(session.end)를 받으면 그 실행의 기록으로 규칙 판정을 한다. LLM 없이 센다.
    경고가 난 실행에만 별도 스레드에서 LLM 진단을 붙인다. 대화 응답을 기다리게 하지 않고,
    진단이 실패해도 판정과 실행 로그는 그대로 남는다.
"""
import logging
import os
import threading
from datetime import datetime

from . import anomaly, store
from .events import KST, EventBus

log = logging.getLogger(__name__)


def now():
    return datetime.now(KST).isoformat(timespec="seconds")


class LoggingAgent:
    def __init__(self, diagnose=None):
        self.received = 0
        self.failed = 0
        self.llm_calls = 0          # 진단 때문에 LLM 을 부른 횟수 (정상 실행에서는 늘지 않아야 한다)
        self._diagnose = diagnose
        self.diagnose_enabled = os.getenv("ANOMALY_DIAGNOSE", "true").lower() != "false"

    # ── 수집 · 저장 ─────────────────────────────────────────
    def handle(self, msg: dict):
        self.received += 1
        try:
            store.append_event(msg)
        except Exception as e:
            self.failed += 1
            log.warning("실행 로그 저장 실패: %s", type(e).__name__)
            return
        if msg["event"] == "session.end":
            self.judge_run(msg["run_id"], msg["session_id"])

    # ── 판정 (규칙) ─────────────────────────────────────────
    def judge_run(self, run_id, session_id):
        try:
            events = store.run_events(run_id)
            verdict = anomaly.judge(events)
            wants = verdict["status"] == "경고" and self.diagnose_enabled
            store.save_verdict(run_id, session_id, verdict, now(), "진행 중" if wants else "없음")
        except Exception as e:
            log.warning("판정 실패: %s", type(e).__name__)
            return
        if wants:
            threading.Thread(target=self.diagnose_run, args=(run_id, events, verdict), daemon=True).start()

    # ── 진단 (LLM, 경고가 난 실행에만) ────────────────────────
    def diagnose_run(self, run_id, events, verdict):
        def ask(prompt):
            self.llm_calls += 1
            if self._diagnose:
                return self._diagnose(prompt)
            from . import llm
            return llm.diagnose(prompt)
        try:
            text = anomaly.diagnose(events, verdict, ask)
            store.save_diagnosis(run_id, "완료", text, now())
        except Exception as e:
            log.warning("진단 실패: %s", type(e).__name__)
            try:
                store.save_diagnosis(run_id, "실패", None, now())
            except Exception:
                pass

    def attach(self, bus: EventBus):
        bus.subscribe(self.handle)

    def detach(self, bus: EventBus):
        bus.unsubscribe(self.handle)


agent = LoggingAgent()
