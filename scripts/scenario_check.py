"""대표 시나리오 검증 (명세 4.2 ~ 4.5, 4.7) — 세 서버를 띄운 뒤 실행한다.

    .venv/Scripts/python scripts/scenario_check.py

화면과 같은 입구(Spring :8080)로 대화를 보내고, 응답과 실행 이벤트로 기대한 동작을 확인한다.
GMS 사용량이 조금 든다. 결과 전문은 scripts/out/scenario-<시각>.json 에 남긴다.
"""
import json
import os
import sys
import time
import uuid
from datetime import datetime
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
AI_DIR = Path(os.getenv("AI_REPO_DIR", ROOT.parent / "ai"))
sys.path.insert(0, str(AI_DIR))
from app.tools import TOOLS  # noqa: E402  재계획 시나리오의 기준값을 지금 시세로 정하려고 쓴다

SPRING, AI = "http://localhost:8080/api", "http://localhost:8000/api"
results, records = [], []


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(f"  [{'PASS' if cond else 'FAIL'}] {name} {detail}")


def say(sid, message):
    started = time.perf_counter()
    r = requests.post(f"{SPRING}/chat", json={"message": message, "session_id": sid},
                      headers={"Idempotency-Key": uuid.uuid4().hex}, timeout=300)
    body = r.json()
    ev = body.get("trace", [])
    calls = [e["payload"] for e in ev if e["event"] == "tool.call"]
    info = {
        "status": r.status_code, "intent": body.get("intent"), "replans": body.get("replans"),
        "tools": [c["tool"] for c in calls], "recommended": [x["symbol"] for x in body.get("recommended", [])],
        "stop": body.get("stop_reason"), "clarify": body.get("clarify"), "conditions": body.get("conditions"),
        "seconds": round(time.perf_counter() - started, 1),
    }
    records.append({"message": message, "summary": info, "response": body})
    print(f"\n>> {message}\n   intent={info['intent']} replans={info['replans']} tool_calls={len(calls)} "
          f"rec={info['recommended']} {info['seconds']}s")
    return body, ev, calls


def status_calls(calls):
    return [c["args"]["symbol"] for c in calls if c.get("args", {}).get("symbol") and "symbol" in c["args"]]


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    print("\n[S1] Tool 이 필요 없는 요청")
    b, ev, calls = say("s1" + uuid.uuid4().hex[:6], "안녕! 이 서비스 어떻게 써?")
    check("intent=chat, 계획·Tool 호출 없음", b["intent"] == "chat" and not calls and not any(e["event"] == "plan" for e in ev))
    check("분석→응답만 거침", [e["payload"]["step"] for e in ev if e["event"] == "step.enter"] == ["analyze", "respond"])

    print("\n[S2] 조건이 모자라 되묻는 요청")
    b, ev, calls = say("s2" + uuid.uuid4().hex[:6], "300만원어치 코인을 옮기려는데 뭐가 좋아?")
    check("방향이 없으면 Tool 전에 되묻기", b["clarify"] and not calls, f"clarify={str(b['clarify'])[:40]}")

    print("\n[S3] 제약을 한 번에 충족 + [S7] 후속 조건 변경 + [S8] 대화로 저장 · 겹침 알림")
    sid = "s3" + uuid.uuid4().hex[:6]
    b, ev, calls = say(sid, "내일 오후 2시부터 5시 사이에 300만원을 바이낸스로 옮기려는데 김프 3% 이하인 코인 찾아줘")
    c = b["conditions"]
    check("조건 추출 (방향·금액·시각·기준)", c.get("direction") == "to_foreign" and c.get("amount_krw") == 3000000
          and c.get("start_time") == "14:00" and c.get("end_time") == "17:00" and c.get("premium_limit") == 3, json.dumps(c, ensure_ascii=False))
    check("재계획 없이 추천", b["replans"] == 0 and b["recommended"], f"{[x['symbol'] for x in b['recommended']]}")
    check("후보 Tool → 상태 Tool 순서, 후보가 준 심볼로 상태 조회",
          calls and [c["tool"] for c in calls if c["tool"] != "get_free_busy"][0] == "get_premium_candidates" and
          set(status_calls(calls)) == set(next(e["payload"]["summary"]["candidates"] for e in ev if e["event"] == "tool.result" and e["payload"]["tool"] == "get_premium_candidates")))
    check("추천마다 근거 문장, 미래 날짜는 추정 표시", all(x.get("effect_note") for x in b["recommended"]) and b["basis"]["is_estimated"])
    check("면책 안내", "전문가 조언을 대신하지 않습니다" in b["answer"])
    check("판단 기준이 응답 숫자와 일치 (추천 김프 ≤ 3%)", all(x["premium_pct"] <= 3 for x in b["recommended"]))
    first = b["recommended"][0]["symbol"]

    b, ev, calls = say(sid, "김프 기준만 2%로 바꿔줘")
    c2 = b["conditions"]
    check("바뀐 조건만 갱신, 나머지 유지", c2.get("premium_limit") == 2 and all(c2.get(k) == c.get(k) for k in ("direction", "amount_krw", "start_time", "end_time", "plan_date")),
          json.dumps(c2, ensure_ascii=False))

    date = c.get("plan_date")
    b1, _, _ = say(sid, f"{date} 14시부터 17시로 첫번째 코인 저장해줘")
    b2, _, _ = say(sid, f"{date} 15시부터 16시로 첫번째 코인 한 번 더 저장해줘")
    saved1, saved2 = (b1.get("saved") or {}).get("plan"), (b2.get("saved") or {}).get("plan")
    check("대화로 계획 저장 (직전 추천 1위 코인, 말한 시각)", saved1 and saved1["start_time"] == "14:00" and saved1["end_time"] == "17:00",
          f"#{saved1 and saved1['id']} {saved1 and saved1['symbol']} (직전 1위 {first})")
    check("겹치는 계획은 저장하되 알림", saved2 and saved1["id"] in [o["id"] for o in b2["saved"]["overlaps"]] and "겹치는" in b2["answer"])
    plans = requests.get(f"{SPRING}/plans", timeout=10).json()
    mine = [p for p in plans if p["id"] in (saved1 and saved1["id"], saved2 and saved2["id"])]
    check("목록에 핵심 값과 생성 일시", len(mine) == 2 and all(p["created_at"] and p["plan_date"] == date for p in mine))
    for p in mine:
        requests.delete(f"{SPRING}/plans/{p['id']}", timeout=10)
    check("삭제 후 목록에서 사라짐", not [p for p in requests.get(f"{SPRING}/plans", timeout=10).json() if p in mine])

    print("\n[S4] 재계획이 필요한 요청 (첫 후보 10개의 최저 김프보다 조금 낮은 기준)")
    top = TOOLS["get_premium_candidates"].run(limit=10)["data"]["candidates"]
    nxt = TOOLS["get_premium_candidates"].run(limit=10, exclude=[x["symbol"] for x in top])["data"]["candidates"]
    limit = round(min(x["premium_pct"] for x in top) - 0.01, 2)
    print(f"   기준 {limit}% (첫 10개 최저 {min(x['premium_pct'] for x in top)}%, 다음 10개 최저 {min(x['premium_pct'] for x in nxt)}%)")
    b, ev, calls = say("s4" + uuid.uuid4().hex[:6], f"빗썸에서 바이낸스로 100만원 옮길 건데 김프 {limit}% 이하인 코인 찾아줘")
    rounds = [e["payload"]["round"] for e in ev if e["event"] == "plan"]
    syms = status_calls(calls)
    check("재계획 발생, 재계획 이벤트로 구분", b["replans"] >= 1 and any(e["payload"].get("kind") == "replan" for e in ev), f"rounds={rounds}")
    check("이미 조회한 상태는 다시 부르지 않음", len(syms) == len(set(syms)), f"상태 호출 {len(syms)}회 / 코인 {len(set(syms))}개")
    check("재계획 뒤 결과 (충족 또는 사유)", b["recommended"] or b["stop_reason"], f"rec={[x['symbol'] for x in b['recommended']]} stop={b['stop_reason']}")

    print("\n[S5] 재계획 상한에 도달하는 요청")
    b, ev, calls = say("s5" + uuid.uuid4().hex[:6], "해외에서 국내로 500만원 들여오려는데 김프 10% 이상인 코인 찾아줘")
    syms = status_calls(calls)
    check("상한 3회에서 멈추고 사유 응답", b["replans"] == 3 and b["stop_reason"] and "상한" in b["stop_reason"], f"stop={b['stop_reason']}")
    check("라운드마다 후보를 넓힘 (10→10→20→40)", [e["payload"]["args"]["get_premium_candidates"].get("limit") for e in ev if e["event"] == "plan"] == [10, 10, 20, 40])
    check("상태 조회 중복 없음", len(syms) == len(set(syms)), f"{len(syms)}회")

    print("\n[S6] Tool 하나가 실패하는 요청")
    b, ev, calls = say("s6" + uuid.uuid4().hex[:6], "ZZZQ 코인 지금 김프 얼마야?")
    fails = [e["payload"] for e in ev if e["event"] == "tool.result" and not e["payload"]["ok"]]
    check("실패 코드가 이벤트에 남고 응답은 정상 반환", fails and b["answer"] and not b["error"], f"{[f['tool'] + ':' + f['code'] for f in fails]}")

    print("\n[S9] 코인 시세 질문은 되묻지 않고, 지목한 코인이 다음 계획의 후보를 좁히지 않음")
    sid9 = "s9" + uuid.uuid4().hex[:6]
    b9, ev9, calls9 = say(sid9, "XRP 지금 김프 얼마야?")
    check("사실 조회로 바로 답함 (되묻기 없음)", b9["intent"] == "fact" and not b9["clarify"] and calls9
          and calls9[0]["args"].get("symbols") == ["XRP"], f"intent={b9['intent']}")
    b9, ev9, calls9 = say(sid9, "그럼 300만원 바이낸스로 옮길 건데 김프 3% 이하인 코인 추천해줘")
    first_call = calls9[0]["args"] if calls9 else {}
    check("다음 계획은 XRP 로 좁히지 않고 거래대금 상위에서 찾음", "symbols" not in first_call and first_call.get("limit") == 10,
          json.dumps(first_call, ensure_ascii=False)[:80])

    print("\n[S10] 분석가 Tool — 질문에 맞는 지표만 고르고, 화면의 지표 설정을 고정 인자로 씀")
    st = {"days": 5, "window_hours": 2, "interval": "1h", "rsi_period": 9, "bb_period": 20, "bb_k": 2, "ma_short": 5, "ma_long": 20}
    r10 = requests.post(f"{SPRING}/chat", json={"message": "SOL RSI 랑 볼린저 밴드 어때?", "session_id": "s10" + uuid.uuid4().hex[:6],
                                                 "settings": st}, timeout=300).json()
    c10 = [e["payload"] for e in r10["trace"] if e["event"] == "tool.call"]
    check("기술 지표 질문 → technical_indicators 만, RSI 기간 9 고정", r10["intent"] == "analysis"
          and [c["tool"] for c in c10] == ["technical_indicators"] and c10[0]["args"]["rsi_period"] == 9
          and r10["insights"]["technical_indicators:SOL"]["ok"], f"{[(c['tool'], c['args'].get('rsi_period')) for c in c10]}")
    r11 = requests.post(f"{SPRING}/chat", json={"message": "XRP 요즘 몇 시에 제일 많이 움직여?", "session_id": "s11" + uuid.uuid4().hex[:6],
                                                 "settings": st}, timeout=300).json()
    c11 = [e["payload"] for e in r11["trace"] if e["event"] == "tool.call"]
    vol = r11["insights"].get("analyze_volatility:XRP", {})
    check("변동성 질문 → analyze_volatility, 분석 기간 5일 · 묶음 2시간, 24칸 막대 데이터 포함",
          "analyze_volatility" in [c["tool"] for c in c11] and vol.get("ok") and vol["data"]["days"] == 5
          and len(vol["data"]["hourly_profile"]) == 24 and "전문가 조언을 대신하지 않습니다" in r11["answer"],
          f"{vol.get('data', {}).get('most_volatile_window')}")

    print("\n[로그] 이벤트 · 실행 로그 (F3012 ~ F3014)")
    ev_names = {e["event"] for e in ev}
    check("단계 진입·종료, Tool 요청·응답·소요시간, 판단과 이유가 이벤트에",
          {"step.enter", "step.exit", "tool.call", "tool.result", "decision"} <= ev_names
          and all("duration_ms" in e["payload"] for e in ev if e["event"] == "tool.result")
          and any(e["payload"].get("kind") == "intent" and e["payload"].get("reason") for e in ev))
    sid = b["session_id"]
    detail = requests.get(f"{SPRING}/logs/{sid}", timeout=10).json()
    check("세션 상세가 실행 순서대로, 다른 세션과 섞이지 않음",
          [d["seq"] for d in detail] == sorted(d["seq"] for d in detail) and len(detail) == len(b["trace"]))
    put_codes = (requests.put(f"{AI}/logs/{sid}", json={}, timeout=10).status_code,
                 requests.put(f"{SPRING}/logs/{sid}", json={}, timeout=10).status_code)
    check("로그 수정 API 없음 (FastAPI · Spring 모두 PUT → 405)", put_codes == (405, 405), f"{put_codes}")
    check("로그 삭제", requests.delete(f"{SPRING}/logs/{sid}", timeout=10).status_code == 204
          and requests.get(f"{SPRING}/logs/{sid}", timeout=10).status_code == 404)

    print("\n[구성] API 문서 · 그래프 · Tool 목록")
    fa = requests.get("http://localhost:8000/openapi.json", timeout=10).json()["paths"]
    sp = requests.get("http://localhost:8080/v3/api-docs", timeout=10).json()["paths"]
    check("FastAPI 에 대화·계획·로그 경로", {"/api/chat", "/api/plans", "/api/logs"} <= set(fa))
    check("Spring 에 대화·계획·로그 경로", {"/api/chat", "/api/plans", "/api/logs"} <= set(sp))
    graph = requests.get(f"{AI}/graph", timeout=10).text
    check("그래프 노드 analyze·plan·execute·judge·respond", all(n in graph for n in ("analyze", "plan", "execute", "judge", "respond")))
    kinds = [t["kind"] for t in requests.get(f"{AI}/tools", timeout=10).json()]
    check("외부 API 툴 6종(시세 3 · 분석가 3) + 로컬 서버 API 툴 3종(문서 검색 · 캘린더 2)", kinds.count("external") == 6 and kinds.count("local") == 3, f"{kinds}")

    out = ROOT / "scripts" / "out"
    out.mkdir(exist_ok=True)
    path = out / f"scenario-{datetime.now():%Y%m%d-%H%M%S}.json"
    path.write_text(json.dumps(records, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n{sum(results)}/{len(results)} 통과 · 기록 {path.relative_to(ROOT)}")
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    main()
