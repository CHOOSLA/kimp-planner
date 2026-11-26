"""이상 징후 판정 (심화 F3020) — 3일차 step3_anomaly.py 의 모양: 규칙은 코드, 진단만 LLM

판정 단위는 실행(run) 하나다. 한 세션에서 같은 질문을 다시 하는 건 정상이므로 세션 전체가 아니라 실행마다 본다.

    tool_calls   이벤트 목록에서 (Tool, 인자) 쌍을 뽑는다
    규칙 넷      계획 불일치 · 반복 호출 · 과다 재계획 · Tool 실패 연속
    judge        기록이 없으면 '이상 없음'이 아니라 '판정 불가'
    diagnose     경고가 난 실행에만 모델을 부른다 (단계 · 근거 · 고칠 점). 판정과 따로 저장한다

판정 결과 모양 (메인 Agent · API · 화면이 같이 읽는다)
    {"status": "정상" | "경고" | "판정 불가", "flags": [{"rule": ..., "detail": ...}], "events": n}
"""
import json

from .config import REPLAN_LIMIT


def tool_calls(events):
    return [(e["payload"]["tool"], json.dumps(e["payload"].get("args", {}), sort_keys=True, ensure_ascii=False))
            for e in events if e["event"] == "tool.call"]


def rule_mismatch(events):               # 계획에 없던 Tool 을 불렀나
    planned = {t for e in events if e["event"] == "plan" for t in e["payload"].get("tools", [])}
    extra = sorted({t for t, _ in tool_calls(events)} - planned)
    return {"rule": "계획 불일치", "detail": extra} if extra else None


def rule_repeat(events):                 # 같은 인자로 또 불렀나
    seen, dup = set(), []
    for c in tool_calls(events):
        if c in seen and c not in dup:
            dup.append(c)
        seen.add(c)
    return {"rule": "반복 호출", "detail": [f"{t}({a})" for t, a in dup]} if dup else None


def rule_replan(events, limit=REPLAN_LIMIT):   # 재계획이 상한에 닿았나
    n = sum(e["event"] == "plan" for e in events) - 1     # 첫 계획은 빼고
    return {"rule": "과다 재계획", "detail": n} if n >= limit else None


def rule_fail_streak(events):            # 같은 Tool 이 연달아 실패했나
    prev = None
    for e in events:
        if e["event"] == "tool.result":
            p = e["payload"]
            if not p["ok"] and p["tool"] == prev:
                return {"rule": "Tool 실패 연속", "detail": p["tool"]}
            prev = None if p["ok"] else p["tool"]
    return None


RULES = [rule_mismatch, rule_repeat, rule_replan, rule_fail_streak]


def judge(events):
    if not events:                       # 근거가 없으면 '이상 없음'이 아니다
        return {"status": "판정 불가", "flags": [{"rule": "판정 불가", "detail": "근거 이벤트 없음"}], "events": 0}
    flags = [f for r in RULES if (f := r(events))]
    return {"status": "경고" if flags else "정상", "flags": flags, "events": len(events)}


def compact(events, limit=120):
    """진단 프롬프트에 넣을 짧은 기록. 원본은 실행 로그에 그대로 있다."""
    lines = []
    for e in events:
        p = e["payload"]
        what = p.get("step") or p.get("tool") or p.get("kind") or ""
        extra = ""
        if e["event"] == "tool.call":
            extra = json.dumps(p.get("args", {}), ensure_ascii=False)[:80]
        elif e["event"] == "tool.result":
            extra = "ok" if p["ok"] else f"fail {p.get('code')}"
        elif e["event"] == "plan":
            extra = f"round={p.get('round')} tools={p.get('tools')}"
        elif e["event"] == "decision":
            extra = str(p.get("reason", ""))[:80]
        lines.append(f"{e['event']} {what} {extra}".strip())
    if len(lines) > limit:
        lines = lines[:limit // 2] + [f"... {len(lines) - limit} 줄 생략 ..."] + lines[-limit // 2:]
    return "\n".join(lines)


def diagnose(events, verdict, llm):
    """경고가 없으면(정상 · 판정 불가) 모델을 부르지 않는다."""
    if verdict["status"] != "경고":
        return None
    return llm(f"경고: {json.dumps(verdict['flags'], ensure_ascii=False)}\n근거 기록:\n{compact(events)}\n"
               "세 문장으로 답해. ① 분석 · 계획 · Tool 호출 · 판단 · 응답 중 어느 단계 문제인지 "
               "② 근거가 된 이벤트(Tool 이름 그대로) ③ 무엇을 고칠지. 기록에 없는 것은 추측하지 마.")
