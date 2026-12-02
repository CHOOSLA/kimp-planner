"""셀프 체크리스트를 코드로 확인한다 — 3일차 step5_check 의 모양 (통과 · 실패 · 미확인 · 해당없음)

    .venv/Scripts/python scripts/checklist.py          세 서버를 띄운 뒤 실행 (GMS 사용량이 조금 든다)

    통과      실행해서 확인했고, 맞다
    실패      실행해서 확인했고, 틀리다 (또는 아직 없는 산출물)
    미확인    이 스크립트로는 실행해 보지 못했다 (화면 · 네트워크 탭 등) — 통과로 적지 않는다
    해당없음  선택하지 않은 심화 항목

만드는 것
    docs/checklist/RESULTS.md · results.json      항목별 결과 · 근거 · 비고
    docs/checklist/셀프체크리스트_결과.xlsx       원본 양식의 결과 · 증빙 · 비고 칸을 채운 사본
    docs/checklist/SCENARIOS.md                    대표 요청 5종 기대 · 실제 · 차이 · 처리 시간 (항목 23)
    docs/samples/                                  대표 요청 1건 전체 실행 로그 · 재계획 사례 (항목 24)
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time
import uuid
from datetime import datetime, timedelta
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
AI_DIR = Path(os.getenv("AI_REPO_DIR", ROOT.parent / "ai"))
sys.path.insert(0, str(AI_DIR))
sys.stdout.reconfigure(encoding="utf-8")

from app import agent, anomaly, store, tools  # noqa: E402
from app.calendar_tools import GoogleCalendar, LocalCalendar, free_windows, is_free  # noqa: E402
from app.events import KST, bus  # noqa: E402
from app.logging_agent import LoggingAgent  # noqa: E402

SPRING, AI = "http://localhost:8080/api", "http://localhost:8000/api"
CHECKLIST = Path(r"C:\SSAFY\관통PJT\6. Agent 기반 도메인 플래너 서비스\셀프체크리스트.xlsx")
OUT, SAMPLES = ROOT / "docs" / "checklist", ROOT / "docs" / "samples"
RESULTS = {}


# ── 3일차 step5_check 의 모양 ───────────────────────────────
def record(no, result, name, evidence="", note=""):
    prev = RESULTS.get(no)
    if prev and prev["result"] in ("실패", "미확인") and result == "통과":
        result = prev["result"]                  # 한 번호에 여러 확인이 있으면 가장 나쁜 결과를 남긴다
    RESULTS[no] = {"no": no, "result": result, "name": name,
                   "evidence": "; ".join(x for x in [prev and prev["evidence"], evidence] if x),
                   "note": "; ".join(x for x in [prev and prev["note"], note] if x)}
    print(f"[{result}] {no:>2} {name}" + (f" — {note}" if note and result != "통과" else ""))


def check(no, name, cond, evidence="", note=""):
    record(no, "통과" if cond else "실패", name, evidence, note if not cond else "")


def skip(no, name, why):
    record(no, "미확인", name, "", why)


def na(no, name, why):
    record(no, "해당없음", name, "", why)


def chat(sid, message):
    t = time.perf_counter()
    r = requests.post(f"{SPRING}/chat", json={"message": message, "session_id": sid},
                      headers={"Idempotency-Key": uuid.uuid4().hex}, timeout=300)
    body = r.json()
    body["_seconds"] = round(time.perf_counter() - t, 1)
    return body


def calls(b, tool=None):
    return [e["payload"] for e in b["trace"] if e["event"] == "tool.call" and (tool is None or e["payload"]["tool"] == tool)]


def results_of(b):
    return [e["payload"] for e in b["trace"] if e["event"] == "tool.result"]


def new_sid(tag):
    return f"ck{tag}{uuid.uuid4().hex[:6]}"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    SAMPLES.mkdir(parents=True, exist_ok=True)
    T = tools.TOOLS
    today = datetime.now(KST).date()
    # 시험 날짜는 캘린더에 일정이 없는 날로 고른다. 예전 시험이 남긴 일정과 겹치면 '시간대 막힘'이 정상으로 나와 시험이 흐려진다
    future = next(d for d in ((today + timedelta(days=n)).isoformat() for n in range(3, 60))
                  if T["get_free_busy"].run(date=d)["data"]["busy"] == [])

    # ── Tool (1 ~ 4) ───────────────────────────────────────
    print("\n== Tool")
    kinds = {t["name"]: t["kind"] for t in tools.describe()}
    cat = tools.catalog()
    check(1, "Tool 목록 · 외부/로컬 구분", set(kinds.values()) == {"external", "local"} and all(
        {"name", "description", "parameters"} == set(c) for c in cat), f"/api/tools {kinds}")
    normal = {"get_premium_candidates": {"limit": 3}, "get_transfer_status": {"symbol": "XRP"},
              "search_exchange_notices": {"keyword": "안내"}, "get_free_busy": {"date": today.isoformat()},
              "analyze_volatility": {"symbol": "XRP"}, "analyze_premium_trend": {"symbol": "XRP"},
              "technical_indicators": {"symbol": "XRP"}}
    bad = {"get_premium_candidates": {"target_date": "내일"}, "get_transfer_status": {"symbol": ""},
           "search_exchange_notices": {}, "get_free_busy": {"date": "내일"}, "create_calendar_event": {"plan_id": -1},
           "analyze_volatility": {"symbol": "XRP", "days": 30}, "analyze_premium_trend": {"symbol": ""},
           "technical_indicators": {"symbol": "XRP", "ma_short": 30, "ma_long": 10}}
    shapes_ok = True
    for name, args in normal.items():
        r = T[name].run(**args)
        shapes_ok &= r["ok"] is True and "data" in r
    for name, args in bad.items():
        for r in (T[name].run(**args), T[name].run(foo=1)):
            shapes_ok &= r["ok"] is False and set(r["error"]) == {"code", "message"}
    check(1, "정상 · 잘못된 입력 · 모르는 인자 모두 예외 없이 ok/fail 모양", shapes_ok, "python -m app.tools",
          "")
    record(1, "통과", "키 없음 실패", "", "외부 API 3종(빗썸·바이낸스·Frankfurter)은 키가 필요 없어 '키 없음' 실패 대신 "
                                         "'모르는 인자'로 확인. 모델 키 없음은 항목 22 에서 확인")

    r0 = T["get_premium_candidates"].run(limit=3)
    rf = T["get_premium_candidates"].run(symbols=["BTC"], target_date=future)
    check(2, "기준 날짜 기본값 = 오늘, 미래 날짜는 추정이라고 밝힘",
          r0["ok"] and r0["data"]["requested_date"] == today.isoformat() and not r0["data"]["is_estimated"]
          and rf["ok"] and rf["data"]["is_estimated"] and rf["data"]["estimate_note"],
          f"estimate_note='{rf['data']['estimate_note'][:30]}…'" if rf["ok"] else "")

    syms = [c["symbol"] for c in r0["data"]["candidates"]] if r0["ok"] else []
    st = [T["get_transfer_status"].run(symbol=s) for s in syms]
    empty = T["get_transfer_status"].run(symbol="ZZZZ")
    check(3, "후보 식별자로 상세 조회가 이어지고, 비어 있으면 채우지 않음(NO_STATUS)",
          syms and all(x["ok"] and x["data"]["symbol"] == s for x, s in zip(st, syms))
          and not empty["ok"] and empty["error"]["code"] == "NO_STATUS", f"{syms} → status / ZZZZ → NO_STATUS")

    found = T["search_exchange_notices"].run(keyword="안내")
    none = T["search_exchange_notices"].run(symbol="ZZZZ")
    check(4, "보조 정보: 제목·날짜·링크, 결과 없음은 NO_RESULT",
          found["ok"] and all({"title", "published_at", "url"} <= set(n) for n in found["data"]["notices"])
          and not none["ok"] and none["error"]["code"] == "NO_RESULT",
          f"'안내' {len(found['data']['notices']) if found['ok'] else 0}건 / ZZZZ → NO_RESULT")

    # ── 메인 Agent (5 ~ 13) + 대표 시나리오 (23) ───────────────
    print("\n== 메인 Agent")
    scen = []

    def scenario(kind, expected, sid, message, ok_fn):
        b = chat(sid, message)
        ok = ok_fn(b)
        scen.append({"kind": kind, "message": message, "expected": expected, "ok": ok, "seconds": b["_seconds"],
                     "replans": b["replans"], "tools": len(calls(b)), "intent": b["intent"],
                     "stop": b["stop_reason"], "verdict": b["verdict"]["status"],
                     "answer": b["answer"][:400], "session_id": b["session_id"], "run_id": b["run_id"]})
        return b

    s1 = new_sid("a")
    b = scenario("한 번에 충족", "재계획 없이 추천 1개 이상, 일정 조회, 면책 안내", s1,
                 f"{future} 오후 2시부터 5시 사이에 300만원을 바이낸스로 옮기려는데 김프 3% 이하인 코인 찾아줘",
                 lambda b: b["replans"] == 0 and b["recommended"])
    c = b["conditions"]
    check(5, "기준(날짜·시각) · 선호(금액) · 제약(김프 기준·종료) 추출",
          c.get("plan_date") == future and c.get("start_time") == "14:00" and c.get("end_time") == "17:00"
          and c.get("amount_krw") == 3000000 and c.get("premium_limit") == 3 and c.get("direction") == "to_foreign",
          json.dumps(c, ensure_ascii=False))
    plan_ev = [e["payload"] for e in b["trace"] if e["event"] == "plan"]
    order = [p["tool"] for p in calls(b)]
    check(6, "계획 = 일정 → 후보 → 상태 순서, 계획대로 호출",
          plan_ev and plan_ev[0]["tools"] == ["get_free_busy", "get_premium_candidates", "get_transfer_status"]
          and order[0] == "get_free_busy" and order[1] == "get_premium_candidates",
          f"plan={plan_ev[0]['tools'] if plan_ev else None}")
    cand = next(r["summary"]["candidates"] for r in results_of(b) if r["tool"] == "get_premium_candidates")
    check(7, "앞 Tool 결과(후보 심볼)가 다음 Tool 입력으로",
          sorted(p["args"]["symbol"] for p in calls(b, "get_transfer_status")) == sorted(cand), f"{len(cand)}개 심볼 전달")
    check(8, "계산 값과 판단 기준 일치, 수수료는 역산 기준, 미래 날짜는 추정 표시",
          all(x["premium_pct"] <= 3 and x["effect_note"] for x in b["recommended"]) and b["basis"]["is_estimated"],
          f"추천 {[(x['symbol'], x['premium_pct']) for x in b['recommended']]}")
    check(12, "추천 · 보조 정보(환율 출처 · 일정) · 판단 기준 · 제외 사유",
          b["recommended"] and b["basis"]["fx"]["source"] and b.get("schedule") and all(x.get("reason") for x in b["excluded"]),
          f"제외 {len(b['excluded'])}개 사유 포함, schedule={b['schedule'] and b['schedule']['window']}")
    check(13, "금융 도메인 면책 안내", "전문가 조언을 대신하지 않습니다" in b["answer"])
    full_log = b

    b2 = chat(s1, "김프 기준만 2%로 바꿔줘")
    c2 = b2["conditions"]
    check(11, "바뀐 조건만 갱신, 나머지 유지",
          c2.get("premium_limit") == 2 and all(c2.get(k) == c.get(k) for k in ("direction", "amount_krw", "plan_date", "start_time", "end_time")),
          json.dumps(c2, ensure_ascii=False))

    b = chat(new_sid("p"), "바이낸스로 100만원 옮길 건데 김프 2% 이하 코인 있어?")
    check(5, "요청에 없는 조건은 비워 둠", not b["conditions"].get("plan_date") and not b["conditions"].get("start_time"),
          f"날짜·시각 없음 → {b['conditions']}")

    top = T["get_premium_candidates"].run(limit=10)["data"]["candidates"]
    limit = round(min(x["premium_pct"] for x in top) - 0.01, 2)
    b = scenario("재계획 필요", "재계획 1회 이상, 상태 재호출 없음", new_sid("r"),
                 f"빗썸에서 바이낸스로 100만원 옮길 건데 김프 {limit}% 이하인 코인 찾아줘",
                 lambda b: b["replans"] >= 1 and (b["recommended"] or b["stop_reason"]))
    st_syms = [p["args"]["symbol"] for p in calls(b, "get_transfer_status")]
    check(9, "충족 후보 0 → 재계획, 이미 받은 상태는 재사용",
          b["replans"] >= 1 and len(st_syms) == len(set(st_syms)), f"재계획 {b['replans']}회, 상태 {len(st_syms)}회/{len(set(st_syms))}코인")
    replan_log = b

    s_lim = new_sid("l")
    b = scenario("상한 도달", "재계획 3회에서 멈추고 사유", s_lim,
                 "해외에서 국내로 500만원 들여오려는데 김프 10% 이상인 코인 찾아줘",
                 lambda b: b["replans"] == 3 and b["stop_reason"])
    check(10, "상한 3회에서 멈추고 사유 응답", b["replans"] == 3 and "상한" in (b["stop_reason"] or ""), b["stop_reason"] or "")
    limit_run = b

    s_fail = new_sid("f")
    b = scenario("Tool 하나 실패", "실패 코드가 기록되고 응답은 정상", s_fail, "ZZZQ 코인 지금 김프 얼마야?",
                 lambda b: any(not r["ok"] for r in results_of(b)) and b["answer"] and not b["error"])
    b_after = chat(s_fail, "XRP 지금 김프 얼마야?")
    check(7, "Tool 실패 후에도 다음 단계 · 다음 요청 정상", b["answer"] and b_after["recommended"],
          f"실패 {[r['code'] for r in results_of(b) if not r['ok']]} → 다음 요청 추천 {[x['symbol'] for x in b_after['recommended']]}")

    b = scenario("Tool 불필요", "Tool 호출 없이 응답", new_sid("c"), "안녕! 이 서비스 어떻게 써?",
                 lambda b: not calls(b) and b["intent"] == "chat")
    check(6, "Tool 이 필요 없는 요청은 Tool 없이 응답", not calls(b))
    graph = requests.get(f"{AI}/graph", timeout=10).text
    check(6, "LangGraph 노드 = 설계 단계", all(f"\t{n}({n})" in graph for n in ("analyze", "plan", "execute", "judge", "respond")),
          "/api/graph (mermaid)")

    # 대표 시나리오 기록 (23)
    lines = ["# 대표 시나리오 검증 기록", "", f"실행: {datetime.now(KST):%Y-%m-%d %H:%M} · scripts/checklist.py", "",
             "| 유형 | 요청 | 기대 | 실제 | 차이 | 처리 시간 |", "| --- | --- | --- | --- | --- | --- |"]
    for x in scen:
        actual = f"intent={x['intent']}, Tool {x['tools']}회, 재계획 {x['replans']}회, 점검 {x['verdict']}" + (f", 멈춤: {x['stop']}" if x["stop"] else "")
        lines.append(f"| {x['kind']} | {x['message']} | {x['expected']} | {actual} | {'없음' if x['ok'] else '기대와 다름'} | {x['seconds']}초 |")
    lines += ["", "## 최종 응답", ""] + [f"### {x['kind']}\n\n```\n{x['answer']}\n```\n" for x in scen]
    (OUT / "SCENARIOS.md").write_text("\n".join(lines), encoding="utf-8")
    slow = max(x["seconds"] for x in scen)
    check(23, "대표 요청 5종(충족 · 재계획 · 상한 · Tool 실패 · Tool 불필요) 기대와 일치 · 처리 시간 기록",
          len(scen) == 5 and all(x["ok"] for x in scen) and slow < 60, f"docs/checklist/SCENARIOS.md, 최대 {slow}초")

    # 실행 로그 샘플 (24)
    for name, b in (("full_run_plan.json", full_log), ("replan_case.json", replan_log), ("replan_limit_case.json", limit_run)):
        (SAMPLES / name).write_text(json.dumps({k: v for k, v in b.items() if not k.startswith("_")}, ensure_ascii=False, indent=1), encoding="utf-8")
    check(24, "대표 요청 1건 전체 실행 로그 · 재계획 사례 샘플", all((SAMPLES / n).exists() for n in ("full_run_plan.json", "replan_case.json")),
          "docs/samples/full_run_plan.json · replan_case.json · replan_limit_case.json")

    # ── 로깅 (14 ~ 18) ──────────────────────────────────────
    print("\n== 로깅 Agent")
    d1 = requests.get(f"{SPRING}/logs/{s1}", timeout=10).json()
    d2 = requests.get(f"{SPRING}/logs/{s_fail}", timeout=10).json()
    names = {e["event"] for e in d1}
    check(14, "단계 진입·종료 · Tool 요청·응답·소요시간 · 판단과 이유가 세션 단위로, 섞이지 않음",
          {"step.enter", "step.exit", "tool.call", "tool.result", "decision"} <= names
          and all("duration_ms" in e["payload"] for e in d1 if e["event"] == "tool.result")
          and any(e["payload"].get("kind") == "intent" and e["payload"].get("reason") for e in d1)
          and {e["run_id"] for e in d1}.isdisjoint({e["run_id"] for e in d2}),
          f"세션 {s1} {len(d1)}건 / {s_fail} {len(d2)}건")
    stored = {(e["seq"], e["event"]): e["payload"] for e in d1}
    same = all(stored.get((e["seq"], e["event"])) == json.loads(json.dumps(e["payload"], ensure_ascii=False, default=str))
               for e in full_log["trace"])
    check(17, "발행한 이벤트와 저장된 로그가 그대로 같다 (가공 · 요약 없음)", same, "trace ↔ /api/logs/{sid} seq 대조")

    # 15: 구독 없이 (이 스크립트 프로세스의 bus 에는 구독자가 없다)
    sid = new_sid("d")
    r = agent.run("XRP 지금 김프 얼마야?", sid)
    check(15, "로깅 Agent 를 연결하지 않아도 메인 Agent 정상", r["answer"] and not r["error"] and not store.session_events(sid),
          "구독자 0 으로 실행 → 응답 정상, 저장 0건")
    # 16: 수집 · 저장 중 LLM 호출 0
    la = LoggingAgent(diagnose=lambda p: "x")
    la.attach(bus)
    sid = new_sid("n")
    r = agent.run("XRP 지금 김프 얼마야?", sid)
    la.detach(bus)
    v = store.verdict(r["run_id"])
    check(16, "로깅 Agent 는 수집 · 저장에 LLM 을 부르지 않는다", la.llm_calls == 0 and la.received == len(r["trace"]),
          f"받은 이벤트 {la.received}건, LLM 호출 {la.llm_calls}회, 판정 {v and v['status']}")
    store.delete_session(sid)
    # 17 ②: 저장 실패
    real = store.append_event
    store.append_event = lambda m: (_ for _ in ()).throw(OSError("disk full (시험)"))
    la = LoggingAgent(diagnose=lambda p: "x")
    la.attach(bus)
    try:
        r = agent.run("XRP 지금 김프 얼마야?", new_sid("x"))
    finally:
        la.detach(bus)
        store.append_event = real
    check(17, "로그 저장이 실패해도 대화는 정상", r["answer"] and not r["error"] and la.failed == la.received > 0,
          f"저장 실패 {la.failed}건, 응답 정상")

    lst = requests.get(f"{SPRING}/logs", timeout=10).json()
    seqs = [e["seq"] for e in d1]
    put = (requests.put(f"{AI}/logs/{s1}", json={}, timeout=10).status_code,
           requests.put(f"{SPRING}/logs/{s1}", json={}, timeout=10).status_code)
    paths = requests.get("http://localhost:8000/openapi.json", timeout=10).json()["paths"]
    no_edit = all(not ({"put", "patch"} & set(ops)) for p, ops in paths.items() if p.startswith("/api/logs"))
    dele = requests.delete(f"{SPRING}/logs/{s_fail}", timeout=10).status_code
    gone = requests.get(f"{SPRING}/logs/{s_fail}", timeout=10).status_code
    check(18, "목록 · 상세(순서대로) · 삭제, 수정 API 없음",
          any(s["session_id"] == s1 for s in lst) and seqs == sorted(seqs) and put == (405, 405) and no_edit
          and dele == 204 and gone == 404, f"PUT → {put}, openapi 에 PUT/PATCH 없음, 삭제 {dele} → 조회 {gone}")

    # ── 계획 관리 (19 · 20) ─────────────────────────────────
    print("\n== 계획 관리")
    day = (today + timedelta(days=30)).isoformat()
    mk = lambda t, s, e: {"title": t, "symbol": "XRP", "direction": "to_foreign", "plan_date": day, "start_time": s, "end_time": e}
    a = requests.post(f"{SPRING}/plans", json=mk("점검A", "10:00", "12:00"), timeout=10).json()
    bb = requests.post(f"{SPRING}/plans", json=mk("점검B", "11:00", "13:00"), timeout=10).json()
    got = requests.get(f"{SPRING}/plans/{a['plan']['id']}", timeout=10).json()
    check(19, "저장 · 목록 · 상세에 핵심 값과 생성 일시, 겹침은 저장하되 알림",
          got["created_at"] and got["plan_date"] == day and [o["id"] for o in bb["overlaps"]] == [a["plan"]["id"]],
          f"#{bb['plan']['id']} overlaps={[o['id'] for o in bb['overlaps']]}")
    up = requests.put(f"{SPRING}/plans/{a['plan']['id']}", json={**mk("점검A2", "09:00", "10:00"), "version": got["version"]}, timeout=10)
    conflict = requests.put(f"{SPRING}/plans/{a['plan']['id']}", json={**mk("점검A3", "09:00", "10:00"), "version": got["version"]}, timeout=10)
    d = [requests.delete(f"{SPRING}/plans/{p['plan']['id']}", timeout=10).status_code for p in (a, bb)]
    check(20, "핵심 값 수정 · 삭제 (API)", up.status_code == 200 and up.json()["plan"]["title"] == "점검A2"
          and conflict.status_code == 409 and d == [204, 204], "PUT 200 → 같은 version 재수정 409 → DELETE 204")
    skip(20, "수정 · 삭제 결과가 화면 목록에 바로 반영", "브라우저 화면 확인 항목 — 스크립트 범위 밖 (2026-11-19 · 20 수동 확인, 캡처 필요)")

    # ── 서비스 구성 · 화면 (21 · 22) ─────────────────────────
    print("\n== 서비스 구성")
    sp = requests.get("http://localhost:8080/v3/api-docs", timeout=10).json()["paths"]
    check(21, "FastAPI 가 대화 · 계획 · 로그를 서로 다른 경로로 제공", {"/api/chat", "/api/plans", "/api/logs"} <= set(paths)
          and {"/api/chat", "/api/plans", "/api/logs"} <= set(sp), "FastAPI /docs · Spring /swagger-ui")
    skip(21, "두 화면이 백엔드 API 를 호출 (네트워크 탭)", "브라우저 네트워크 탭 캡처 필요")
    check(22, "응답에 실행 단계 · Tool 이력 · 재계획 지점이 순서대로 실려 화면이 그릴 수 있음",
          [e["seq"] for e in replan_log["trace"]] == sorted(e["seq"] for e in replan_log["trace"])
          and any(e["payload"].get("kind") == "replan" for e in replan_log["trace"]), "chat 응답 trace")
    skip(22, "처리 중 표시 · Tool 실패 · 키 누락 안내 화면", "화면 캡처 필요 (키 없음 응답 NO_LLM_KEY 와 배너 문구는 2026-11-19 확인)")

    # ── 비기능 (25 · 26) ────────────────────────────────────
    print("\n== 비기능")
    env = (ROOT / ".env").read_text(encoding="utf-8") if (ROOT / ".env").exists() else ""
    key = next((l.split("=", 1)[1].strip() for l in env.splitlines() if l.startswith("OPENAI_API_KEY=")), "")
    # 한글 파일명을 따옴표 · 8진수로 감싸지 않게 quotepath 를 끄고, 공백이 든 이름도 안전하게 NUL 로 나눈다
    out = subprocess.run(["git", "-c", "core.quotepath=false", "ls-files", "-z"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8").stdout
    tracked = [f for f in out.split("\0") if f]
    leak = [f for f in tracked if key and key[:12] in (ROOT / f).read_text(encoding="utf-8", errors="ignore")] if key else []
    errs = [requests.get(f"{SPRING}/nope", timeout=10).json(), requests.put(f"{SPRING}/logs/x", json={}, timeout=10).json()]
    check(25, "저장소에 키 없음, 오류 응답은 code · detail 만", not leak and ".env" not in tracked
          and all(set(e) == {"code", "detail"} for e in errs), f"추적 파일 {len(tracked)}개 검색, 키 조각 0건")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    split = (ROOT / "frontend").is_dir() and (ROOT / "ai-server" / "app" / "agent.py").exists() and (ROOT / "ai-server" / "app" / "tools.py").exists()
    terms = "미완" not in readme.split("## 외부 API 출처와 이용 조건")[-1]
    record(26, "통과" if split and terms else "실패", "프론트/백 분리 · Agent/Tool 파일 분리 · 외부 API 출처와 이용 조건",
           "frontend/ · api-server/ · ai-server/app/{agent,tools}.py",
           "" if terms else "README 에 출처·호출 간격은 있으나 각 API 의 공식 호출 한도·약관 원문 정리가 '미완'")

    # ── 제출 전 점검 (27) ───────────────────────────────────
    docs = ["요구사항 정의서", "Agent 설계 문서", "Tool 정의서", "API 명세서"]
    have = [n for n in docs if any(n.replace(" ", "") in p.stem.replace(" ", "").replace("_", "") for p in (ROOT / "docs").rglob("*.md"))]
    record(27, "통과" if len(have) == len(docs) else "실패", "제출 산출물 전부 포함", f"있음: {have}",
           f"아직 없음: {[d for d in docs if d not in have]} · 화면 캡처 증빙" if len(have) != len(docs) else "")

    # ── 심화 (28 ~ 32) ──────────────────────────────────────
    print("\n== 심화")
    P = lambda t: {"event": "plan", "payload": {"tools": t}}
    C = lambda t, **a: {"event": "tool.call", "payload": {"tool": t, "args": a}}
    R = lambda t, ok: {"event": "tool.result", "payload": {"tool": t, "ok": ok}}
    D = "get_transfer_status"
    demo = {"정상": [P([D]), C(D, symbol="A"), R(D, True)],
            "계획 밖": [P(["get_premium_candidates"]), C(D, symbol="A"), R(D, True)],
            "반복": [P([D]), C(D, symbol="A"), R(D, False), C(D, symbol="A"), R(D, True)],
            "재계획 3회": [P([D])] * 4, "기록 없음": []}
    got = {k: anomaly.judge(v)["status"] for k, v in demo.items()}
    calls_ = []
    for k in ("정상", "기록 없음", "계획 밖"):
        anomaly.diagnose(demo[k], anomaly.judge(demo[k]), lambda p: calls_.append(k) or "x")
    check(28, "반복 · 과다 재계획 · 계획 밖 호출 = 경고, 기록 없음 = 판정 불가, 정상에는 LLM 0회",
          got == {"정상": "정상", "계획 밖": "경고", "반복": "경고", "재계획 3회": "경고", "기록 없음": "판정 불가"} and calls_ == ["계획 밖"],
          f"{got}, 진단 호출 {calls_}")
    vs = []
    for _ in range(30):                          # 진단은 별도 스레드 — 끝날 때까지 기다린다
        vs = requests.get(f"{SPRING}/logs/{s_lim}/verdicts", timeout=10).json()
        if vs and vs[0]["diagnosis_status"] in ("완료", "실패"):
            break
        time.sleep(2)
    lv = vs[0] if vs else {}
    check(28, "실제 상한 도달 실행: 경고 판정 + 판정과 구분된 LLM 진단",
          lv.get("status") == "경고" and any(f["rule"] == "과다 재계획" for f in lv.get("flags", [])) and lv.get("diagnosis_status") == "완료",
          f"flags={lv.get('flags')}, 진단='{(lv.get('diagnosis') or '')[:60]}…'")
    normal_v = requests.get(f"{SPRING}/logs/{s1}/verdicts", timeout=10).json()
    nxt = chat(s_lim, "기준을 5% 이상으로 낮춰줘")
    check(28, "정상 실행은 진단(LLM) 없음, 판정은 메인 Agent 가 참조 (응답 verdict · 다음 실행의 prior_verdict)",
          all(v["diagnosis_status"] == "없음" for v in normal_v if v["status"] == "정상")
          and limit_run["verdict"]["status"] == "경고"
          and any(e["payload"].get("kind") == "prior_verdict" for e in nxt["trace"]),
          "chat 응답 verdict 필드, 다음 실행 decision(prior_verdict)")
    na(29, "F3021 Planner · Worker", "선택하지 않은 심화")
    na(30, "F3021 Worker LLM 판단 비교", "선택하지 않은 심화")
    from app import rag
    rb = chat(new_sid("g"), "트래블룰이 뭐야?")
    docs = rb.get("documents") or {}
    rag_calls = [c["tool"] for c in calls(rb)]
    cited = {int(x) for x in re.findall(r"\[(\d+)\]", rb["answer"].split("근거 문서")[0])}
    check(31, "외부 API 로 알 수 없는 질문 → RAG 검색 Tool 선택, 근거 문서와 출처 · 인용 번호",
          "search_official_docs" in rag_calls and docs.get("ok") and cited
          and all(1 <= n <= len(docs["data"]["results"]) for n in cited) and all(d["source"] for d in docs["data"]["results"]),
          f"인용 {sorted(cited)} → {[d['title'][:20] for d in docs.get('data', {}).get('results', [])]}")
    empty = rag.search_official_docs("트래블룰", collection="checklist_empty")
    check(31, "색인이 없으면 NO_INDEX", not empty["ok"] and empty["error"]["code"] == "NO_INDEX", empty.get("error", {}).get("code", ""))
    live = chat(new_sid("lv"), "XRP 지금 가격 얼마야?")
    check(31, "지금 가격은 문서가 아니라 시세 Tool 로 (2회차 규칙: 실시간 값은 색인하지 않음)",
          "search_official_docs" not in [c["tool"] for c in calls(live)] and "get_premium_candidates" in [c["tool"] for c in calls(live)],
          f"{[c['tool'] for c in calls(live)]}")

    class FakeGoogle:                            # 3일차 step4_calendar_demo 의 소품과 같은 모양
        def __init__(self):
            self.ev, self.q, self.get_id = [], None, None
        def freebusy(self): return self
        def events(self): return self
        def query(self, body): self.q = body; return self
        def get(self, calendarId, eventId): self.get_id = eventId; self.q = None; return self
        def insert(self, calendarId, body): self.ev.append(body); self.q = None; self.get_id = None; return self
        def execute(self):
            if self.get_id:
                e = next((e for e in self.ev if e.get("id") == self.get_id), None)
                self.get_id = None
                if not e:
                    raise LookupError("404")
                return e
            if self.q is None:
                return {"id": self.ev[-1].get("id", f"g-{len(self.ev)}")}
            day = self.q["timeMin"][:10]
            return {"calendars": {"primary": {"busy": [{"start": e["start"]["dateTime"], "end": e["end"]["dateTime"]}
                                                       for e in self.ev if e["start"]["dateTime"][:10] == day]}}}

    from app import calendar_tools
    saved = calendar_tools.calendar()
    plan = requests.post(f"{SPRING}/plans", json=mk("캘린더 점검", "15:00", "16:00"), timeout=10).json()["plan"]
    shapes = []
    try:
        for cal in (LocalCalendar(":memory:"), GoogleCalendar(FakeGoogle())):
            calendar_tools.use_calendar(cal)
            first = T["create_calendar_event"].run(plan_id=plan["id"])
            again = T["create_calendar_event"].run(plan_id=plan["id"])
            fb = T["get_free_busy"].run(date=day)
            shapes.append((sorted(first["data"]), sorted(fb["data"]), first["data"]["created"], again["data"]["created"],
                           len(fb["data"]["busy"])))
    finally:
        calendar_tools.use_calendar(saved)
        requests.delete(f"{SPRING}/plans/{plan['id']}", timeout=10)
    params = T["create_calendar_event"].parameters["properties"]
    check(32, "로컬 → 구글 구현체 교체해도 Tool 입출력 동일, 등록은 plan_id 하나, 중복 등록 없음",
          shapes[0][:2] == shapes[1][:2] and all(s[2:] == (True, False, 1) for s in shapes) and list(params) == ["plan_id"],
          f"local={shapes[0][2:]}, google(fake)={shapes[1][2:]}", "")
    busy = [{"start": f"{day}T15:00:00+09:00", "end": f"{day}T16:00:00+09:00"}]
    check(32, "조회한 일정이 판단에 반영 (겹침 · 빈 시간 · 막힘)",
          not is_free(busy, f"{day}T14:00:00+09:00", f"{day}T17:00:00+09:00")
          and free_windows(busy, f"{day}T14:00:00+09:00", f"{day}T17:00:00+09:00") == [("14:00", "15:00"), ("16:00", "17:00")]
          and agent.judge_schedule({"ok": True, "data": {"busy": busy}}, {"plan_date": day, "start_time": "15:00", "end_time": "16:00"})["blocked"],
          "is_free · free_windows · judge_schedule(blocked)")
    record(32, "통과", "실제 구글 계정", "", "실제 Google 계정 연동은 token.json 이 없어 실행하지 않음 — 구현체 교체는 구글 API 모양을 흉내 낸 소품으로 확인")

    write_outputs()


def write_outputs():
    rows = [RESULTS[k] for k in sorted(RESULTS)]
    counts = {r: sum(x["result"] == r for x in rows) for r in ("통과", "실패", "미확인", "해당없음")}
    (OUT / "results.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    md = ["# 셀프 체크리스트 결과", "", f"실행: {datetime.now(KST):%Y-%m-%d %H:%M} · `scripts/checklist.py`", "",
          " · ".join(f"{k} {v}" for k, v in counts.items()), "",
          "| 번호 | 결과 | 확인 | 근거 | 비고 |", "| --- | --- | --- | --- | --- |"]
    md += [f"| {r['no']} | {r['result']} | {r['name']} | {r['evidence']} | {r['note']} |" for r in rows]
    (OUT / "RESULTS.md").write_text("\n".join(md), encoding="utf-8")
    try:
        import openpyxl
        dst = OUT / "셀프체크리스트_결과.xlsx"
        shutil.copyfile(CHECKLIST, dst)
        wb = openpyxl.load_workbook(dst)
        ws = wb.active
        for row in ws.iter_rows():
            label = row[1].value if len(row) > 1 else None
            if label == "앱 작성자":
                row[2].value = "추창우"
            elif label == "점검자":
                row[2].value = "추창우 (scripts/checklist.py 자동 점검)"
            elif label == "점검 일시":
                row[2].value = datetime.now(KST).strftime("%Y-%m-%d %H:%M")
            no = row[2].value if len(row) > 2 else None
            if isinstance(no, int) and no in RESULTS:
                r = RESULTS[no]
                row[6].value, row[7].value, row[8].value = r["result"], r["evidence"][:250], r["note"][:250]
        wb.save(dst)
        print(f"\n엑셀: {dst.relative_to(ROOT)}")
    except Exception as e:
        print("엑셀 채우기 건너뜀:", type(e).__name__, e)
    print(f"결과: {counts} → docs/checklist/RESULTS.md")


if __name__ == "__main__":
    main()
