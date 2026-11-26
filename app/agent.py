"""메인 Agent 실행 흐름 (F3005 ~ F3011)

02_Tool_Agent/step3_agent.py 의 make_graph 를 키운 것.
    analyze  (LLM)  의도 분류 · 조건 추출 · 부를 Tool 선택. 모자란 조건은 Tool 전에 되묻는다
    plan     (코드) Tool 과 호출 순서, 인자를 계획으로 만든다. 재계획이면 후보 범위를 넓힌다
    execute  (코드) 계획대로 Tool 을 부르고 앞 Tool 의 결과(심볼)를 다음 Tool 의 입력으로 넘긴다
    judge    (코드) 김프 · 입출금 · 경보로 제약을 계산해 판단한다. 충족 후보가 0이면 재계획
    respond  (LLM)  판단 결과만 근거로 답한다. 실패하면 규칙 문장으로 대신 답한다

모델이 판단할 필요 없는 일(계산, 순서, 저장)은 Tool 로 두지 않고 노드가 직접 한다.
이벤트는 emit 으로만 내보낸다. 누가 듣는지(로깅 Agent) 모른다 (F3012).
"""
import logging
import re
import time
import uuid
from datetime import datetime
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from . import llm, memory, plan_client, store
from .analyst import DEFAULT_SETTINGS
from .calendar_tools import free_windows, is_free
from .config import REPLAN_LIMIT
from .events import KST, bus
from .tools import FATAL_CODES, TOOLS, catalog, fail

log = logging.getLogger(__name__)

ORDER = ["get_free_busy", "get_premium_candidates", "get_transfer_status", "search_exchange_notices", "create_calendar_event",
         "analyze_premium_trend", "analyze_volatility", "technical_indicators", "search_official_docs"]
ANALYST = ("analyze_premium_trend", "analyze_volatility", "technical_indicators")
DIRECTION_LABEL = {"to_foreign": "국내→해외", "to_domestic": "해외→국내"}
SAVE_WORDS = ("저장", "확정", "등록", "담아", "기록해")
SUSPECT_PREMIUM = 10.0   # 김프 절댓값이 이 이상이면 같은 심볼의 다른 코인일 수 있어 판단 보류
BATCH = 10          # 첫 후보 수. 재계획마다 다음 순위로 넓힌다 (10 → 10 → 20 → 40)
DISCLAIMER = ("※ 공개 시세로 계산한 참고 정보이며 투자·송금에 대한 전문가 조언을 대신하지 않습니다. "
              "실제 수수료, 입출금 소요 시간, 해외 거래소 상태와 외국환 관련 규정은 실행 전에 직접 확인하세요.")
USAGE = ("김프 송금 플래너입니다. 빗썸과 바이낸스 사이에서 코인을 옮길 때 김프·입출금 가능 여부·투자 경보를 따져 송금할 코인과 시간을 계획해 드려요.\n"
         "예) \"내일 오후 2시부터 5시 사이에 300만원을 바이낸스로 옮기려는데 김프 1% 이하인 코인 찾아줘\"\n"
         "예) \"해외에서 국내로 들여올 때 김프 3% 이상인 코인 있어?\"  ·  \"XRP 지금 김프 얼마야?\"  ·  \"1번으로 저장해줘\"")
GUIDE = {
    "NO_LLM_KEY": "AI 모델 키가 설정되지 않아 요청을 분석할 수 없습니다. 프로젝트 루트의 .env 에 OPENAI_API_KEY 와 "
                  "OPENAI_BASE_URL(SSAFY GMS 주소)을 넣고 AI 서버를 다시 시작하세요. (.env.example 참고)",
    "INVALID_LLM_KEY": "AI 모델 키가 거부되었습니다(만료 또는 오타). .env 의 OPENAI_API_KEY 를 새 GMS 키로 바꾸고 AI 서버를 다시 시작하세요.",
    "LLM_ERROR": "AI 모델 호출에 실패했습니다. 잠시 후 다시 시도해 주세요.",
    "INTERNAL": "요청을 처리하는 중 오류가 발생했습니다. 잠시 후 다시 시도해 주세요.",
}


class Busy(RuntimeError):
    """같은 세션의 이전 요청이 아직 처리 중이다."""


class State(TypedDict, total=False):
    user: str
    session_id: str
    analysis: dict        # LLM 분석 결과 (의도 · 이유 · Tool · 이번에 말한 조건)
    conditions: dict      # 이전 조건 + 이번에 바꾼 조건
    clarify: str          # 되물을 말
    error: dict           # 치명적 실패 {code, message}
    plan: dict            # {round, tools, args}
    rounds: int           # 지금까지 한 재계획 횟수
    candidates: dict      # symbol → 후보 행 (재계획 때 재사용)
    basis: dict           # 후보 조회 기준 (환율 · 추정 여부 · 조회 시각)
    details: dict         # symbol → get_transfer_status 결과 (재계획 때 다시 부르지 않는다)
    notices: dict         # symbol → search_exchange_notices 결과
    failures: list        # Tool 실패 사유
    exhausted: bool       # 더 넓힐 후보가 없다
    judged: dict
    replan: bool
    stop_reason: str
    saved: dict
    schedule: dict        # get_free_busy 결과 (재계획 때 다시 부르지 않는다)
    calendar: dict        # create_calendar_event 결과
    prior_verdict: dict   # 로깅 Agent 가 직전 실행에 내린 판정 (F3020, 메인 Agent 가 참조)
    settings: dict        # 화면 '지표 설정' 값. 분석 Tool 에 고정 인자로 넘긴다 (모델이 바꾸지 못한다)
    insights: dict        # "Tool:심볼" → 분석가 Tool 결과
    documents: dict       # search_official_docs 결과 (공식 문서 근거, F3022)
    answer: str


# ── 판단 계산 (F3008) ─────────────────────────────────────────
def favorable(direction):
    """방향별로 유리한 김프 순서. 국내→해외는 김프가 낮을수록, 해외→국내는 높을수록 유리하다."""
    return (lambda r: r["premium_pct"]) if direction == "to_foreign" else (lambda r: -r["premium_pct"])


def evaluate(row, detail, cond):
    """한 후보의 판단. (분류, 근거) — 분류는 ok · excluded · unjudged"""
    sym, prem, direction = row["symbol"], row["premium_pct"], cond.get("direction")
    if abs(prem) >= SUSPECT_PREMIUM:
        # 2026-11-20 실측: 빗썸 AI(Gensyn, 네트워크 GENSYN)와 바이낸스 AI(Sleepless AI)가 심볼만 같아 김프 15% 로 계산됐다.
        # 공개 API 로는 같은 코인인지 확인할 수 없어 추천하지 않고 보류한다
        return "unjudged", {"symbol": sym, "premium_pct": prem, "code": "SUSPECT_PREMIUM",
                            "reason": f"김프 {prem:.1f}% 는 비정상적으로 커서 이름만 같은 다른 코인일 수 있어 판단하지 않습니다."}
    if detail is None:
        return "unjudged", {"symbol": sym, "reason": "입출금 상태를 조회하지 않았습니다."}
    if not detail["ok"]:
        return "unjudged", {"symbol": sym, "code": detail["error"]["code"], "reason": detail["error"]["message"]}
    d = detail["data"]
    if direction == "to_foreign" and not d["withdrawal_ok"]:
        return "excluded", {"symbol": sym, "premium_pct": prem, "reason": "빗썸 출금이 막혀 있어 해외로 보낼 수 없습니다."}
    if direction == "to_domestic" and not d["deposit_ok"]:
        return "excluded", {"symbol": sym, "premium_pct": prem, "reason": "빗썸 입금이 막혀 있어 국내로 받을 수 없습니다."}
    if d["warnings"]:
        kinds = ", ".join(w["type"] or "?" for w in d["warnings"])
        return "excluded", {"symbol": sym, "premium_pct": prem, "reason": f"빗썸 투자 경보 지정 중 ({kinds})"}
    limit = cond.get("premium_limit")
    if limit is not None and direction == "to_foreign" and prem > limit:
        return "excluded", {"symbol": sym, "premium_pct": prem, "reason": f"김프 {prem:.2f}% 가 허용 상한 {limit}% 보다 높습니다."}
    if limit is not None and direction == "to_domestic" and prem < limit:
        return "excluded", {"symbol": sym, "premium_pct": prem, "reason": f"김프 {prem:.2f}% 가 기준 {limit}% 보다 낮습니다."}

    amount = cond.get("amount_krw")
    effect = round(amount * prem / 100) if amount else None       # 김프만큼 생기는 원화 차이
    # 국내→해외: 국내에서 김프만큼 비싸게 사서 보내므로 김프>0 이면 손해. 해외→국내: 김프>0 이면 이득
    gain = None if effect is None or direction is None else (effect if direction == "to_domestic" else -effect)
    if direction is None:
        # 방향이 없으면 유불리를 말할 수 없다. 김프의 뜻만 정확히 전한다
        side = "비쌉니다" if prem >= 0 else "쌉니다"
        note = (f"빗썸 가격이 바이낸스 환산가보다 {abs(prem):.2f}% {side}. "
                "국내→해외로 옮기면 김프만큼 불리하고, 해외→국내로 들여오면 유리합니다.")
    elif gain is None:
        note = f"김프 {prem:.2f}% (금액을 말하면 원화 차이를 계산합니다)"
    elif gain >= 0:
        # 수수료는 공개 API 로 알 수 없다. 지어내지 않고 '이 금액보다 작아야 남는다'는 기준을 역산한다
        note = f"김프 덕분에 약 {gain:,}원 유리. 출금·전송 수수료가 {gain:,}원보다 작아야 이득이 남습니다."
    else:
        note = f"김프 때문에 약 {-gain:,}원 불리(수수료 별도)."
    return "ok", {**row, "networks": [n["net_type"] for n in d["networks"]],
                  "warnings_checked": d["warnings"] is not None,
                  "premium_effect_krw": effect, "gain_krw": gain,
                  "break_even_fee_krw": gain if gain and gain > 0 else None, "effect_note": note}


SUMMARY = {   # tool.result 이벤트에 남길 요약 (원본 응답은 남기지 않는다)
    "get_premium_candidates": lambda d: {"candidates": [c["symbol"] for c in d["candidates"]], "is_estimated": d["is_estimated"]},
    "get_transfer_status": lambda d: {"withdrawal_ok": d["withdrawal_ok"], "deposit_ok": d["deposit_ok"],
                                      "warnings": len(d["warnings"]) if d["warnings"] is not None else None},
    "search_exchange_notices": lambda d: {"notices": len(d["notices"])},
    "get_free_busy": lambda d: {"busy": len(d["busy"])},
    "create_calendar_event": lambda d: {"event_id": d["event_id"], "created": d["created"]},
    "analyze_volatility": lambda d: {"busiest": d["most_volatile_window"]["window"], "calmest": d["calmest_window"]["window"]},
    "analyze_premium_trend": lambda d: {"current": d["current_pct"], "mean": d["mean_pct"], "z": d["z_score"]},
    "technical_indicators": lambda d: {"rsi": d["rsi"]["value"], "percent_b": d["bollinger"]["percent_b"]},
    "search_official_docs": lambda d: {"results": [r["title"][:40] for r in d["results"]]},
}


def analyst_args(tool, symbol, settings):
    """분석 Tool 인자. 코인은 대화에서, 나머지는 사용자가 정한 지표 설정에서 온다"""
    st = {**DEFAULT_SETTINGS, **(settings or {})}
    if tool == "analyze_volatility":
        return {"symbol": symbol, "days": st["days"], "window_hours": st["window_hours"]}
    if tool == "analyze_premium_trend":
        return {"symbol": symbol, "days": st["days"]}
    return {"symbol": symbol, "interval": st["interval"], "rsi_period": st["rsi_period"], "bb_period": st["bb_period"],
            "bb_k": st["bb_k"], "ma_short": st["ma_short"], "ma_long": st["ma_long"]}


def window(cond):
    """송금 시간대 (ISO 두 개). 날짜와 시작 · 종료 시각이 모두 있어야 만든다"""
    if cond.get("plan_date") and cond.get("start_time") and cond.get("end_time"):
        return (f"{cond['plan_date']}T{cond['start_time']}:00+09:00", f"{cond['plan_date']}T{cond['end_time']}:00+09:00")
    return None


def judge_schedule(schedule, cond):
    """조회한 일정을 송금 시간대 판단에 반영한다 (F3023). 확인 못 했으면 '판단 안 함'으로 남긴다"""
    w = window(cond)
    if not schedule or not w:
        return None
    if not schedule["ok"]:
        return {"checked": False, "reason": schedule["error"]["message"]}
    busy = schedule["data"]["busy"]
    free = free_windows(busy, *w)
    return {"checked": True, "window": f"{cond['start_time']}~{cond['end_time']}", "conflict": not is_free(busy, *w),
            "busy": [f"{b['start'][11:16]}~{b['end'][11:16]} {b.get('summary') or ''}".strip() for b in busy],
            "free": [f"{a}~{b}" for a, b in free], "blocked": not free}


def make_graph(emit, analyzer=llm.analyze, answerer=llm.answer, chatter=llm.chat, explainer=llm.explain,
               documenter=llm.answer_with_docs):
    def run_tool(name, **args):              # 호출 앞뒤로 기록 (요청 · 응답 · 소요 시간)
        emit("tool.call", tool=name, args=args)
        started = time.perf_counter()
        tool = TOOLS.get(name)
        out = tool.run(**args) if tool else fail("NOT_FOUND", "등록되지 않은 Tool 입니다.")
        summary = SUMMARY.get(name, lambda d: None)(out["data"]) if out["ok"] else None
        emit("tool.result", tool=name, ok=out["ok"], duration_ms=round((time.perf_counter() - started) * 1000),
             code=None if out["ok"] else out["error"]["code"], summary=summary)
        return out

    # ① 분석 ────────────────────────────────────────────────
    def analyze(s):
        mem = memory.get(s["session_id"])
        now = datetime.now(KST)
        try:
            a = analyzer(s["user"], now.date().isoformat(), "월화수목금토일"[now.weekday()] + "요일",
                         mem["conditions"], mem["recommended"], catalog())
        except llm.LLMUnavailable:
            emit("decision", kind="error", code="NO_LLM_KEY", reason="API 키가 없어 재시도해도 같은 결과 → 재계획 없이 안내")
            return {"error": {"code": "NO_LLM_KEY", "message": GUIDE["NO_LLM_KEY"]}}
        except Exception as e:
            # 키가 틀린 경우(401)도 다시 시도해 봐야 같은 결과다. 일시 오류와 나눠 안내한다
            code = "INVALID_LLM_KEY" if type(e).__name__ in ("AuthenticationError", "PermissionDeniedError") else "LLM_ERROR"
            log.warning("분석 LLM 실패: %s", type(e).__name__)
            emit("decision", kind="error", code=code, reason=type(e).__name__)
            return {"error": {"code": code, "message": GUIDE[code]}}

        if a["intent"] == "save" and not any(w in s["user"] for w in SAVE_WORDS):
            # 저장은 되돌리기 어려운 동작이라 '저장·확정' 같은 말이 있을 때만 받는다. 나머지 조건 변경은 재검색이다
            a = {**a, "intent": "plan", "reason": a["reason"] + " (저장 표현이 없어 조건 변경으로 처리)"}
        if (a["intent"] == "plan" and a.get("symbols") and not (a.get("direction") or mem["conditions"].get("direction"))
                and a.get("premium_limit") is None and a.get("amount_krw") is None):
            # "XRP 김프 얼마야?"처럼 코인만 지목한 시세 질문은 방향이 없어도 답할 수 있다. 되묻지 않고 사실 조회로 처리한다
            a = {**a, "intent": "fact", "reason": a["reason"] + " (코인을 지목한 시세 질문이라 사실 조회로 처리)"}
        if a["intent"] == "analysis" and not a.get("symbols") and mem["recommended"]:
            a = {**a, "symbols": [mem["recommended"][0]["symbol"]],
                 "reason": a["reason"] + f" (코인을 말하지 않아 직전 추천 1위 {mem['recommended'][0]['symbol']} 을 분석)"}
        if a["intent"] in ("fact", "analysis"):
            # 사실 조회 · 분석에서 지목한 코인은 이번 질문에만 쓴다. 대화 조건에 남기면 다음 계획 요청의 후보가 그 코인으로 좁혀진다
            cond = {**memory.merge(mem["conditions"], {**a, "symbols": None}), "symbols": a.get("symbols")}
        else:
            cond = memory.merge(mem["conditions"], a)
        emit("decision", kind="intent", intent=a["intent"], reason=a["reason"], tools=a["tools"],
             extracted={k: a.get(k) for k in memory.CONDITION_KEYS if a.get(k) is not None}, conditions=cond)

        prior = None
        try:
            prior = store.latest_verdict(s["session_id"])      # 로깅 Agent 의 직전 판정 (없으면 None — 판정 불가)
        except Exception:
            pass
        if prior and prior["status"] == "경고":
            emit("decision", kind="prior_verdict", prior_run_id=prior["run_id"], flags=prior["flags"],
                 reason="직전 실행에 이상 징후 경고가 있었다. 같은 조건이면 같은 패턴이 반복될 수 있다")

        clarify = None
        plan_id = a.get("plan_id") or mem.get("last_plan_id")
        if a["intent"] == "analysis" and not a.get("symbols"):
            clarify = "어떤 코인을 분석할까요? 예) \"XRP 요즘 몇 시에 제일 많이 움직여?\", \"BTC 김프 지금 높은 편이야?\""
        elif a["intent"] == "calendar" and not plan_id:
            clarify = "어느 계획을 캘린더에 등록할까요? 먼저 계획을 저장하거나 계획 번호를 알려 주세요. 예) \"3번 계획 캘린더에 등록해줘\""
        elif a["intent"] == "plan" and not cond.get("direction"):
            clarify = "어느 쪽으로 옮기시나요? 국내(빗썸)→해외(바이낸스)인지, 해외→국내인지 알려 주세요. 방향에 따라 유리한 김프가 반대입니다."
        elif a["intent"] == "plan" and cond.get("end_time") and not cond.get("start_time"):
            clarify = f"{cond['end_time']} 전에 끝내려면 언제부터 송금을 시작할 수 있는지가 필요해요. 몇 시부터 가능하신가요?"
        elif a["intent"] == "save":
            if not mem["recommended"]:
                clarify = "저장할 추천 결과가 아직 없어요. 먼저 송금 계획을 요청해 주세요."
            elif not (cond.get("plan_date") and cond.get("start_time") and cond.get("end_time")):
                clarify = "계획을 저장하려면 날짜와 시작·종료 시각이 필요해요. 예) \"11월 21일 14시부터 17시\""
        if clarify:
            emit("decision", kind="clarify", reason=clarify)
        return {"analysis": {**a, "plan_id": plan_id}, "conditions": cond, "clarify": clarify, "prior_verdict": prior}

    def after_analyze(s):
        if s.get("error") or s.get("clarify") or s["analysis"]["intent"] in ("chat", "save"):
            return "respond"
        return "plan"

    # ② 계획 ────────────────────────────────────────────────
    def plan(s):
        a, cond, rounds = s["analysis"], s["conditions"], s.get("rounds", 0)
        chosen = [t for t in a["tools"] if t in TOOLS]
        if a["intent"] == "plan" or (a["intent"] == "fact" and cond.get("symbols")):
            # 제약 판단과 코인 시세 답변에는 후보(김프)와 입출금 상태가 함께 필요하다
            chosen += ["get_premium_candidates", "get_transfer_status"]
        if rounds:                                     # 재계획: 후보를 넓히고 상태만 새로 본다
            chosen = [t for t in chosen if t != "search_exchange_notices"] + \
                     (["search_exchange_notices"] if "search_exchange_notices" in a["tools"] else [])
        if a["intent"] == "calendar":                  # 등록은 계획 번호 하나만 넘긴다. 시세 Tool 은 부르지 않는다
            chosen = ["create_calendar_event"]
        elif a["intent"] == "analysis":                # 분석가 Tool 만. 모델이 고르지 않았으면 셋 다 본다
            # "왜 김프가 높아?"처럼 이유를 물으면 공식 문서 · 거래소 공지도 근거로 같이 본다
            chosen = ([t for t in a["tools"] if t in ANALYST] or list(ANALYST)) + \
                     [t for t in a["tools"] if t in ("search_official_docs", "search_exchange_notices")]
        elif a["intent"] == "docs":                    # 배경 지식 · 규정 질문. 지금 값은 문서에서 가져오지 않는다
            chosen = ["search_official_docs"] + (["search_exchange_notices"]
                                                 if "search_exchange_notices" in a["tools"] and cond.get("symbols") else [])
        elif a["intent"] == "plan" and window(cond) and "schedule" not in s:
            chosen.append("get_free_busy")               # 날짜 · 시간대가 정해지면 그 날 일정을 본다 (재계획 때는 재사용)
        else:
            chosen = [t for t in chosen if t not in ("get_free_busy", "create_calendar_event")]
        tools = [t for t in ORDER if t in set(chosen)]
        args = {}
        if "get_free_busy" in tools:
            args["get_free_busy"] = {"date": cond["plan_date"]}
        if "create_calendar_event" in tools:
            args["create_calendar_event"] = {"plan_id": int(a["plan_id"])}
        if "search_official_docs" in tools:
            args["search_official_docs"] = {"query": s["user"], "symbol": (cond.get("symbols") or [""])[0]}
        for t in tools:
            if t in ANALYST:                           # 코인마다 한 번씩. 설정값은 고정 인자
                args[t] = [analyst_args(t, sym.upper(), s.get("settings")) for sym in (cond.get("symbols") or [])[:3]]
        if "get_premium_candidates" in tools:
            if cond.get("symbols"):
                args["get_premium_candidates"] = {"symbols": cond["symbols"]}
            else:
                args["get_premium_candidates"] = {"limit": BATCH * max(1, 2 ** (rounds - 1)),
                                                  "exclude": sorted(s.get("candidates", {}))}
            if cond.get("plan_date"):
                args["get_premium_candidates"]["target_date"] = cond["plan_date"]
        p = {"round": rounds, "tools": tools, "args": args}
        emit("plan", **p)
        return {"plan": p}

    # ③ 실행 ────────────────────────────────────────────────
    def execute(s):
        p, cond = s["plan"], s["conditions"]
        candidates, details = dict(s.get("candidates", {})), dict(s.get("details", {}))
        notices, failures = dict(s.get("notices", {})), list(s.get("failures", []))
        basis, exhausted = s.get("basis"), s.get("exhausted", False)
        new = [x.upper() for x in cond.get("symbols") or []]
        schedule, cal = s.get("schedule"), s.get("calendar")
        insights = dict(s.get("insights", {}))
        documents = s.get("documents")
        if "search_official_docs" in p["tools"] and documents is None:
            documents = run_tool("search_official_docs", **p["args"]["search_official_docs"])
            if not documents["ok"]:
                failures.append({"tool": "search_official_docs", **documents["error"]})
        for t in [t for t in p["tools"] if t in ANALYST]:
            for args in p["args"][t]:
                key = f"{t}:{args['symbol']}"
                if key not in insights:
                    insights[key] = run_tool(t, **args)
                    if not insights[key]["ok"]:
                        failures.append({"tool": t, "symbol": args["symbol"], **insights[key]["error"]})

        if "get_free_busy" in p["tools"]:
            schedule = run_tool("get_free_busy", **p["args"]["get_free_busy"])
            if not schedule["ok"]:
                failures.append({"tool": "get_free_busy", **schedule["error"]})
        if "create_calendar_event" in p["tools"]:
            cal = run_tool("create_calendar_event", **p["args"]["create_calendar_event"])
            if not cal["ok"]:
                failures.append({"tool": "create_calendar_event", **cal["error"]})

        if "get_premium_candidates" in p["tools"]:
            out = run_tool("get_premium_candidates", **p["args"]["get_premium_candidates"])
            if out["ok"]:
                data = out["data"]
                basis = {k: v for k, v in data.items() if k != "candidates"}
                new = [r["symbol"] for r in data["candidates"] if r["symbol"] not in candidates]
                candidates.update({r["symbol"]: r for r in data["candidates"]})
                if cond.get("symbols"):
                    exhausted = True                   # 사용자가 코인을 지목했으면 넓힐 범위가 없다
            else:
                failures.append({"tool": "get_premium_candidates", **out["error"]})
                new = []
                exhausted = exhausted or out["error"]["code"] in ("NO_DATA", "NOT_LISTED")

        if "get_transfer_status" in p["tools"]:
            for sym in new:
                if sym not in details:                 # 이미 받은 상태는 다시 부르지 않는다 (F3009)
                    details[sym] = run_tool("get_transfer_status", symbol=sym)
                    if not details[sym]["ok"]:
                        failures.append({"tool": "get_transfer_status", "symbol": sym, **details[sym]["error"]})

        if "search_exchange_notices" in p["tools"]:
            targets = new
            if candidates:                             # 유리한 순서로 상위 3개만 공지를 찾는다
                rows = [candidates[x] for x in new if x in candidates]
                targets = [r["symbol"] for r in sorted(rows, key=favorable(cond.get("direction")))][:3]
            for sym in targets[:3]:
                if sym not in notices:
                    notices[sym] = run_tool("search_exchange_notices", symbol=sym)
        out = {"candidates": candidates, "details": details, "notices": notices, "failures": failures,
               "basis": basis, "exhausted": exhausted, "calendar": cal, "insights": insights, "documents": documents}
        if schedule is not None:
            out["schedule"] = schedule
        return out

    # ④ 판단 ────────────────────────────────────────────────
    def judge(s):
        cond, rounds = s["conditions"], s.get("rounds", 0)
        if s["analysis"]["intent"] == "calendar":
            emit("decision", kind="judge", calendar=bool(s.get("calendar") and s["calendar"]["ok"]))
            return {"judged": {}, "replan": False}
        if s["analysis"]["intent"] in ("analysis", "docs"):   # 계산 · 검색은 Tool 이 끝냈다. 몇 개가 성공했는지만 센다
            ins = s.get("insights", {})
            emit("decision", kind="judge", analysis_ok=sum(v["ok"] for v in ins.values()), analysis_failed=sum(not v["ok"] for v in ins.values()))
            return {"judged": {}, "replan": False}
        sched = judge_schedule(s.get("schedule"), cond)
        groups = {"ok": [], "excluded": [], "unjudged": []}
        for row in s.get("candidates", {}).values():
            kind, item = evaluate(row, s.get("details", {}).get(row["symbol"]), cond)
            groups[kind].append(item)
        if cond.get("direction"):
            groups["ok"].sort(key=favorable(cond["direction"]))
        fatal = next((f for f in s.get("failures", []) if f["code"] in FATAL_CODES and f["tool"] == "get_premium_candidates"), None)
        intent = s["analysis"]["intent"]
        blocked = bool(sched and sched.get("blocked"))
        replan = (intent == "plan" and not groups["ok"] and not fatal and not s.get("exhausted")
                  and not blocked and rounds < REPLAN_LIMIT)
        stop = None
        if blocked:   # 코인을 바꿔도 시간대는 그대로 막혀 있다. 재계획하지 않고 시간대를 묻는다
            fit = len(groups["ok"])
            stop = ((f"김프 조건을 만족한 코인은 {fit}개 있었지만, " if fit else "")
                    + f"요청한 시간대 {sched['window']} 에 일정({', '.join(sched['busy'])})이 있어 송금 시간을 잡을 수 없습니다. "
                    "다른 시간대를 알려 주세요.")
            groups["ok"] = []
        elif intent == "plan" and not groups["ok"] and not replan:
            stop = (f"외부 API 실패로 판단할 수 없습니다: {fatal['message']}" if fatal else
                    f"재계획 상한({REPLAN_LIMIT}회)까지 후보를 넓혔지만 조건을 충족하는 코인이 없습니다." if rounds >= REPLAN_LIMIT else
                    "살펴볼 수 있는 후보를 모두 확인했지만 조건을 충족하는 코인이 없습니다.")
        judged = {"recommended": groups["ok"][:3], "satisfied": len(groups["ok"]),
                  "excluded": groups["excluded"], "unjudged": groups["unjudged"], "schedule": sched}
        emit("decision", kind="judge", satisfied=len(groups["ok"]), excluded=len(groups["excluded"]),
             unjudged=len(groups["unjudged"]), recommended=[r["symbol"] for r in judged["recommended"]],
             schedule=sched and {k: sched[k] for k in ("checked", "conflict", "free") if k in sched})
        if replan:
            emit("decision", kind="replan", round=rounds + 1,
                 reason=f"조건 충족 후보 0개 → 이미 본 {len(s.get('candidates', {}))}개를 빼고 다음 거래대금 순위로 후보를 넓힌다")
        elif stop:
            emit("decision", kind="stop", reason=stop)
        return {"judged": judged, "replan": replan, "rounds": rounds + 1 if replan else rounds, "stop_reason": stop}

    # ⑤ 응답 ────────────────────────────────────────────────
    def save(s):
        mem, cond, a = memory.get(s["session_id"]), s["conditions"], s["analysis"]
        pick = (a.get("save_symbol") or mem["recommended"][0]["symbol"]).upper()
        rec = next((r for r in mem["recommended"] if r["symbol"] == pick), None)
        body = {"title": f"{pick} {DIRECTION_LABEL.get(cond.get('direction'), '')} 송금".strip(),
                "symbol": pick, "direction": cond.get("direction") or "to_foreign",
                "amount_krw": cond.get("amount_krw"), "plan_date": cond["plan_date"],
                "start_time": cond["start_time"], "end_time": cond["end_time"],
                "premium_pct": rec["premium_pct"] if rec else None, "memo": "대화에서 저장"}
        try:
            result = plan_client.create(body)
        except plan_client.PlanServiceError as e:
            emit("decision", kind="save", ok=False, reason=e.detail)
            return {"saved": None, "answer": f"계획을 저장하지 못했습니다: {e.detail}"}
        emit("decision", kind="save", ok=True, plan_id=result["plan"]["id"],
             overlaps=[o["id"] for o in result["overlaps"]])
        memory.get(s["session_id"])["last_plan_id"] = result["plan"]["id"]   # "캘린더에 등록해줘"가 이 계획을 가리킨다
        msg = f"{body['plan_date']} {body['start_time']}~{body['end_time']} {body['title']} 계획을 저장했어요 (#{result['plan']['id']})."
        if result["overlaps"]:
            msg += " 같은 날 시간이 겹치는 계획이 있어요: " + ", ".join(
                f"#{o['id']} {o['title']} {o['start_time']}~{o['end_time']}" for o in result["overlaps"])
        return {"saved": result, "answer": msg}

    def respond(s):
        if s.get("error"):
            return {"answer": s["error"]["message"]}
        if s.get("clarify"):
            return {"answer": s["clarify"]}
        intent = s["analysis"]["intent"]
        if intent == "save":
            out = save(s)
            return {**out, "answer": out["answer"] + "\n\n" + DISCLAIMER}
        if intent == "calendar":
            return {"answer": calendar_answer(s.get("calendar"))}
        if s.get("documents") is not None:             # 문서 근거가 있으면 인용 번호를 달아 답한다 (2회차 인용 검사)
            return {"answer": docs_answer(s, documenter) + "\n\n" + DISCLAIMER}
        if intent == "analysis":
            # 복사본에서 지운다. 원본은 화면의 시간대 막대그래프가 쓴다
            facts = {k: ({**v["data"]} if v["ok"] else {"error": v["error"]["message"]}) for k, v in s.get("insights", {}).items()}
            for v in facts.values():
                v.pop("hourly_profile", None)          # 시간대 24칸 원본은 화면 차트용. 설명에는 요약만
            try:
                text = explainer(s["user"], facts)
            except Exception as e:
                log.warning("분석 설명 LLM 실패, 규칙 문장으로 대신함: %s", type(e).__name__)
                text = "\n".join(line for v in facts.values() for line in v.get("explain", [v.get("error", "")]))
            return {"answer": text + "\n\n" + DISCLAIMER}
        if intent == "chat":
            try:
                text = chatter(s["user"], USAGE)
            except Exception:
                text = USAGE
            return {"answer": text}
        facts = {"conditions": s["conditions"], "basis": s.get("basis"), **(s.get("judged") or {}),
                 "notices": {k: (v["data"]["notices"] if v["ok"] else v["error"]["message"]) for k, v in s.get("notices", {}).items()},
                 "replans": s.get("rounds", 0), "stop_reason": s.get("stop_reason"),
                 "tool_failures": s.get("failures", [])}
        try:
            text = answerer(s["user"], facts)
        except Exception as e:
            log.warning("응답 LLM 실패, 규칙 문장으로 대신함: %s", type(e).__name__)
            text = fallback_answer(facts)
        return {"answer": text + "\n\n" + DISCLAIMER}

    def traced(name, fn):                    # 단계 진입 · 종료 기록
        def run(s):
            emit("step.enter", step=name)
            out = fn(s)
            emit("step.exit", step=name)
            return out
        return run

    g = StateGraph(State)
    for name, fn in [("analyze", analyze), ("plan", plan), ("execute", execute), ("judge", judge), ("respond", respond)]:
        g.add_node(name, traced(name, fn))
    g.add_edge(START, "analyze")
    g.add_conditional_edges("analyze", after_analyze, {"plan": "plan", "respond": "respond"})
    g.add_edge("plan", "execute")
    g.add_edge("execute", "judge")
    g.add_conditional_edges("judge", lambda s: "plan" if s.get("replan") else "respond",
                            {"plan": "plan", "respond": "respond"})
    g.add_edge("respond", END)
    return g.compile()


def docs_answer(s, documenter):
    """공식 문서 근거 [n] 과 시세 · 분석 Tool 결과로 답한다.
    2회차 규칙: 인용 번호는 실제 근거 범위 안이어야 하고, 문서 속 숫자를 지금 값으로 쓰지 않는다."""
    docs = s["documents"]
    if not docs["ok"]:
        evidence, failure = [], docs["error"]["message"]
    else:
        evidence, failure = docs["data"]["results"], None
    facts = {k: ({**v["data"]} if v["ok"] else {"error": v["error"]["message"]}) for k, v in (s.get("insights") or {}).items()}
    for v in facts.values():
        v.pop("hourly_profile", None)
    notices = {k: (v["data"]["notices"] if v["ok"] else v["error"]["message"]) for k, v in (s.get("notices") or {}).items()}
    listing = "\n".join(f"[{r['n']}] {r['title']} — {r['source_type']}, {r['source']}" for r in evidence)
    try:
        text = documenter(s["user"], evidence, failure, facts, notices)
    except Exception as e:
        log.warning("문서 답변 LLM 실패: %s", type(e).__name__)
        text = failure or "문서를 찾았지만 설명을 만들지 못했습니다. 아래 근거 문서를 직접 확인해 주세요."
    cited = {int(x) for x in re.findall(r"\[(\d+)\]", text)}
    if any(n < 1 or n > len(evidence) for n in cited):
        # 없는 근거를 인용한 답은 쓰지 않는다
        text = "답변의 인용 번호를 검증하지 못해 내보내지 않습니다. 아래 근거 문서를 직접 확인해 주세요."
    elif evidence and not cited:
        text += "\n\n(답변이 문서를 인용하지 않았습니다. 아래 근거 문서와 대조해 주세요.)"
    return text + (f"\n\n근거 문서\n{listing}" if listing else "")


def calendar_answer(cal):
    if not cal:
        return "캘린더 등록을 하지 못했습니다."
    if not cal["ok"]:
        return f"캘린더에 등록하지 못했습니다: {cal['error']['message']}"
    d = cal["data"]
    head = "캘린더에 등록했어요." if d["created"] else "이미 캘린더에 등록된 계획이에요. 새로 만들지 않았습니다."
    return f"{head} #{d['plan_id']} {d.get('summary') or ''} {d['start'][:10]} {d['start'][11:16]}~{d['end'][11:16]} (일정 {d['event_id']})"


def fallback_answer(f):
    """응답 LLM 이 실패해도 판단 결과는 전달한다 (NF3003)."""
    lines = []
    if f.get("basis") and f["basis"].get("estimate_note"):
        lines.append(f["basis"]["estimate_note"])
    for r in f.get("recommended", []):
        extra = f", 차이 약 {r['premium_effect_krw']:,}원" if r.get("premium_effect_krw") is not None else ""
        lines.append(f"- 추천 {r['symbol']}: 김프 {r['premium_pct']:.2f}%{extra}")
    for r in f.get("excluded", [])[:5]:
        lines.append(f"- 제외 {r['symbol']}: {r['reason']}")
    sched = f.get("schedule")
    if sched and sched.get("conflict") and not sched.get("blocked"):
        lines.append(f"- 일정과 겹침: {', '.join(sched['busy'])} → 빈 시간 {', '.join(sched['free'])}")
    if f.get("stop_reason"):
        lines.append(f["stop_reason"] + " 조건(김프 기준 등)을 조정해 볼까요?")
    return "\n".join(lines) or "판단할 수 있는 결과가 없습니다."


def run(message: str, session_id: str | None = None, settings: dict | None = None) -> dict:
    sid = session_id or uuid.uuid4().hex[:12]
    run_id = uuid.uuid4().hex[:8]
    trace = []

    def emit(event, **payload):
        trace.append(bus.publish(event, sid, run_id, payload))

    lock = memory.lock_for(sid)
    if not lock.acquire(timeout=1):
        raise Busy("같은 대화의 이전 요청을 처리하고 있습니다.")
    try:
        started = time.perf_counter()
        emit("session.start", user=message)
        try:
            out = make_graph(emit).invoke({"user": message, "session_id": sid, "settings": settings or {}}, {"recursion_limit": 40})
        except Exception as e:
            log.exception("Agent 실행 실패")
            emit("decision", kind="error", code="INTERNAL", reason=type(e).__name__)
            out = {"answer": GUIDE["INTERNAL"], "error": {"code": "INTERNAL", "message": GUIDE["INTERNAL"]}}
        judged = out.get("judged") or {}
        cond = out.get("conditions") or memory.get(sid)["conditions"]
        if not out.get("error"):
            keep = cond
            if (out.get("analysis") or {}).get("intent") in ("fact", "analysis"):   # 지목 코인은 대화 조건에 남기지 않는다
                keep = {k: v for k, v in cond.items() if k != "symbols"}
                if memory.get(sid)["conditions"].get("symbols"):
                    keep["symbols"] = memory.get(sid)["conditions"]["symbols"]
            memory.remember(sid, keep, judged.get("recommended") if judged else None, message, out.get("answer", ""))
        elapsed = round((time.perf_counter() - started) * 1000)
        emit("session.end", elapsed_ms=elapsed, replans=out.get("rounds", 0), answer=out.get("answer", "")[:80])
    finally:
        lock.release()
    try:
        verdict = store.verdict(run_id)      # 로깅 Agent 가 session.end 를 받아 판정한 결과. 구독이 없으면 None
    except Exception:
        verdict = None
    return {
        "session_id": sid, "run_id": run_id,
        "intent": (out.get("analysis") or {}).get("intent"),
        "answer": out.get("answer", ""),
        "conditions": cond,
        "recommended": judged.get("recommended", []),
        "excluded": judged.get("excluded", []),
        "unjudged": judged.get("unjudged", []),
        "basis": out.get("basis"),
        "notices": {k: v["data"]["notices"] for k, v in (out.get("notices") or {}).items() if v["ok"]},
        "replans": out.get("rounds", 0),
        "stop_reason": out.get("stop_reason"),
        "clarify": out.get("clarify"),
        "saved": out.get("saved"),
        "error": out.get("error"),
        "schedule": judged.get("schedule"),
        "insights": {k: v for k, v in (out.get("insights") or {}).items()},
        "documents": out.get("documents"),
        "calendar": out.get("calendar"),
        "verdict": verdict or {"status": "판정 불가", "flags": [], "diagnosis_status": "없음"},
        "elapsed_ms": elapsed,
        "trace": trace,
    }


def graph_mermaid() -> str:
    return make_graph(lambda *a, **k: None).get_graph().draw_mermaid()
