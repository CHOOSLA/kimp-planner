"""Tool 정의와 등록 (F3001 ~ F3004)

01_FastAPI/tools_start.py 의 모양을 그대로 따른다.
    ①   ok / fail       — 성공도 실패도 같은 모양          (tool_base.py)
    ②   Tool            — 이름 · 종류 · 설명 · 입력 규격 · 함수 (tool_base.py)
    ③   외부 API Tool    — 김프 후보 조회 · 입출금 상태 조회 · 거래소 공지 검색
    ④   TOOLS · catalog — 등록과, 모델에게 넘기는 목록. 로컬 서버 API 툴(캘린더, calendar_tools.py)도 여기 등록

외부 API (모두 키 불필요, 출처와 이용 조건은 README 참고)
    빗썸 공개 API     원화 시세, 입출금 현황, 투자 경보, 공지 목록
    바이낸스 공개 API USDT 현물 시세 · 거래 상태 (실패하면 OKX 로 보충)
    Frankfurter       원/달러 기준 환율

지킬 약속
    · 예외를 밖으로 던지지 않는다. 실패는 fail(code, message) 로 돌려준다
    · 응답 원본을 통째로 넘기지 않는다. 판단에 쓸 값만 뽑는다
    · 비어 있는 값은 0 이나 "" 로 채우지 않는다 (None 으로 두고 판단하지 않는다)

python -m app.tools  → 등록 목록과 정상 · 실패 호출 결과를 찍는다 (검증 4.1)
"""
import threading
import time
from datetime import date, datetime, timedelta, timezone

import requests

# ① ② 약속(ok · fail · 실패 코드)과 Tool 명함은 로컬 서버 API 툴과 같이 쓰려고 tool_base.py 로 뺐다
from .analyst import ANALYST_TOOLS
from .rag import RAG_TOOLS
from .calendar_tools import CALENDAR_TOOLS
from .tool_base import FATAL_CODES, Tool, fail, ok  # noqa: F401  (agent 등이 tools 에서 가져다 쓴다)

KST = timezone(timedelta(hours=9))


# ── 공용 HTTP · 짧은 캐시 ─────────────────────────────────────
session = requests.Session()
session.headers.update({"User-Agent": "Mozilla/5.0 (compatible; KimpPlanner/0.1; SSAFY education)",
                        "Accept": "application/json"})
_cache: dict[str, tuple[float, object]] = {}
_key_locks: dict[str, threading.Lock] = {}
_guard = threading.Lock()


def _cached(key, ttl, fetch):
    """같은 원본을 짧은 시간 안에 다시 부르지 않는다. 재계획 때 이미 받은 시세를 재사용하는 근거.

    키마다 잠금을 두어(single-flight) 동시 요청 열 개가 같은 시세를 열 번 부르지 않게 한다.
    먼저 온 요청이 받아 오는 동안 나머지는 기다렸다가 그 값을 쓴다. 공개 API 호출 한도를 지키는 장치다.
    """
    with _guard:
        lock = _key_locks.setdefault(key, threading.Lock())
    with lock:
        hit = _cache.get(key)
        if hit and time.time() - hit[0] < ttl:
            return hit[1]
        value = fetch()
        _cache[key] = (time.time(), value)
        return value


def _get(url, params=None, timeout=8):
    r = session.get(url, params=params, timeout=timeout)
    r.raise_for_status()
    return r.json()


def _num(v):
    try:
        f = float(v)
        return f if f > 0 else None
    except (TypeError, ValueError):
        return None


BITHUMB = "https://api.bithumb.com"
BINANCE_HOSTS = ["https://api.binance.com", "https://data-api.binance.vision"]
FRANKFURTER = "https://api.frankfurter.dev/v2/rate/usd/krw"


def _bithumb_krw():
    body = _get(f"{BITHUMB}/public/ticker/ALL_KRW")
    if body.get("status") != "0000":
        raise ValueError("bithumb ticker status")
    out = {}
    for sym, row in body.get("data", {}).items():
        if isinstance(row, dict):
            price = _num(row.get("closing_price"))
            if price:
                out[sym] = {"krw": price, "value_24h": _num(row.get("acc_trade_value_24H")),
                            "change_24h": float(row["fluctate_rate_24H"]) if row.get("fluctate_rate_24H") not in (None, "") else None}
    return out


def _binance_usdt():
    last = None
    for host in BINANCE_HOSTS:
        try:
            prices = {x["symbol"][:-4]: float(x["price"]) for x in _get(f"{host}/api/v3/ticker/price")
                      if x["symbol"].endswith("USDT") and float(x["price"]) > 0}
            try:
                info = _cached("binance.info", 3600, lambda: _get(
                    f"{host}/api/v3/exchangeInfo", {"permissions": "SPOT"}, timeout=15))
                # 거래가 멈춘(BREAK) 심볼도 마지막 가격이 남아 있어 김프가 수천 %로 나온다. TRADING 만 남긴다
                trading = {s["baseAsset"] for s in info.get("symbols", [])
                           if s.get("status") == "TRADING" and s.get("quoteAsset") == "USDT"}
                prices = {k: v for k, v in prices.items() if k in trading}
            except Exception:
                pass
            return prices, "Binance"
        except Exception as e:
            last = e
    # 바이낸스가 모두 막히면 OKX 로 보충한다 (F3002: 다른 API 로 후보 보충)
    body = _get("https://www.okx.com/api/v5/market/tickers", {"instType": "SPOT"})
    if str(body.get("code")) != "0":
        raise ValueError(f"okx code {body.get('code')}") from last
    prices = {x["instId"][:-5]: float(x["last"]) for x in body["data"]
              if x["instId"].endswith("-USDT") and _num(x.get("last")) and _num(x.get("vol24h"))}
    return prices, "OKX (바이낸스 응답 실패로 대체)"


def _usd_krw():
    body = _get(FRANKFURTER)
    rate = _num(body.get("rate"))
    if not rate or body.get("base") != "USD" or body.get("quote") != "KRW":
        raise ValueError("unexpected fx")
    return {"rate": rate, "date": body.get("date"), "source": "Frankfurter 공개 기준환율"}


# ── ③ 외부 API Tool 1 — 후보 조회 (F3002) ────────────────────
def get_premium_candidates(symbols: list[str] | None = None, limit: int = 10,
                           exclude: list[str] | None = None, target_date: str = ""):
    """빗썸 원화가 · 바이낸스 USDT가 · 원/달러 기준환율로 김프 후보를 만든다.

    기본값: target_date 가 없으면 오늘(지금 시세), symbols 가 없으면 빗썸 24시간 거래대금 상위 limit 개.
    """
    if limit is None or not 1 <= int(limit) <= 100:
        return fail("BAD_ARGUMENT", "limit 은 1~100 사이여야 합니다.")
    today = datetime.now(KST).date()
    if target_date:
        try:
            requested = date.fromisoformat(target_date)
        except ValueError:
            return fail("BAD_ARGUMENT", "target_date 는 YYYY-MM-DD 형식이어야 합니다.")
    else:
        requested = today

    try:
        domestic = _cached("bithumb.ticker", 10, _bithumb_krw)
    except Exception:
        return fail("UPSTREAM_ERROR", "빗썸 시세를 가져오지 못했습니다.")
    try:
        foreign, foreign_source = _cached("foreign.ticker", 10, _binance_usdt)
    except Exception:
        return fail("UPSTREAM_ERROR", "해외 거래소 시세를 가져오지 못했습니다.")
    try:
        fx = _cached("fx.usdkrw", 3600, _usd_krw)
    except Exception:
        return fail("NO_FX", "원/달러 기준환율을 확보하지 못해 김프를 계산할 수 없습니다.")

    listed = {s for s in domestic if s in foreign and s != "USDT"}
    not_listed = []
    if symbols:
        wanted = [s.strip().upper() for s in symbols if s and s.strip()]
        not_listed = [s for s in wanted if s not in listed]
        pool = [s for s in wanted if s in listed]
        if not pool:
            return fail("NOT_LISTED", f"{', '.join(wanted)} 는 빗썸·바이낸스 양쪽에서 거래되는 코인이 아닙니다.")
    else:
        skip = {s.upper() for s in (exclude or [])}
        pool = sorted((s for s in listed if s not in skip),
                      key=lambda s: domestic[s]["value_24h"] or 0, reverse=True)[:int(limit)]
        if not pool:
            return fail("NO_DATA", "더 살펴볼 후보 코인이 없습니다.")

    rows = []
    for s in pool:
        krw, usdt = domestic[s]["krw"], foreign[s]
        rows.append({"symbol": s, "krw_price": krw, "usdt_price": usdt,
                     "premium_pct": round((krw / (usdt * fx["rate"]) - 1) * 100, 3),
                     "trade_value_24h_krw": domestic[s]["value_24h"]})
    estimated = requested != today
    return ok({
        "basis_time": datetime.now(KST).isoformat(timespec="seconds"),
        "requested_date": requested.isoformat(),
        "is_estimated": estimated,
        "estimate_note": (f"{requested.isoformat()} 시세는 미리 알 수 없어 지금 시세로 계산했습니다. 실행 시점 김프는 달라집니다."
                          if estimated else None),
        "fx": fx,
        "foreign_source": foreign_source,
        "candidates": rows,
        "not_listed": not_listed,
    })


# ── ③ 외부 API Tool 2 — 상세정보 조회 (F3003) ────────────────
def _bithumb_status():
    body = _get(f"{BITHUMB}/public/assetsstatus/multichain/ALL", timeout=15)
    if body.get("status") != "0000" or not isinstance(body.get("data"), list):
        raise ValueError("bithumb status")
    out: dict[str, list] = {}
    for r in body["data"]:
        if r.get("currency"):
            out.setdefault(str(r["currency"]).upper(), []).append(r)
    return out


def _bithumb_warnings():
    body = _get(f"{BITHUMB}/v1/market/virtual_asset_warning")
    if not isinstance(body, list):
        raise ValueError("bithumb warnings")
    return body


def _flag(v):
    return None if v in (None, "") else int(v) == 1


def get_transfer_status(symbol: str):
    """빗썸의 네트워크별 입금 · 출금 가능 여부와 현재 걸린 투자 경보."""
    symbol = (symbol or "").strip().upper()
    if not symbol:
        return fail("BAD_ARGUMENT", "symbol 은 필수입니다.")
    try:
        status = _cached("bithumb.status", 60, _bithumb_status)
    except Exception:
        return fail("UPSTREAM_ERROR", "빗썸 입출금 현황을 가져오지 못했습니다.")
    nets = status.get(symbol)
    if not nets:
        return fail("NO_STATUS", f"{symbol} 의 입출금 상태가 빗썸 응답에 없어 판단하지 않습니다.")
    networks = [{"net_type": str(r.get("net_type") or symbol),
                 "deposit": _flag(r.get("deposit_status")),
                 "withdrawal": _flag(r.get("withdrawal_status"))} for r in nets]
    if all(n["deposit"] is None and n["withdrawal"] is None for n in networks):
        return fail("NO_STATUS", f"{symbol} 의 입출금 상태 값이 비어 있어 판단하지 않습니다.")
    try:
        market = f"KRW-{symbol}"
        warnings = [{"type": w.get("warning_type"), "step": w.get("warning_step"), "end_date": w.get("end_date")}
                    for w in _cached("bithumb.warnings", 60, _bithumb_warnings) if w.get("market") == market]
    except Exception:
        warnings = None       # 경보는 확인하지 못함. 빈 목록(경보 없음)과 구분한다
    return ok({
        "symbol": symbol,
        "networks": networks,
        "deposit_ok": any(n["deposit"] for n in networks),
        "withdrawal_ok": any(n["withdrawal"] for n in networks),
        "warnings": warnings,
        "source": "빗썸 공개 API (assetsstatus · virtual_asset_warning)",
        "note": "바이낸스 쪽 입출금 상태는 공개 API 로 확인할 수 없습니다.",
    })


# ── ③ 외부 API Tool 3 — 보조 정보 검색 (F3004) ───────────────
def _bithumb_notices():
    body = _get(f"{BITHUMB}/v1/notices", {"count": 20})
    if not isinstance(body, list):
        raise ValueError("bithumb notices")
    return body


def search_exchange_notices(symbol: str = "", keyword: str = ""):
    """빗썸 최근 공지 20건에서 코인(심볼) 또는 키워드가 들어간 공지를 찾는다."""
    symbol, keyword = (symbol or "").strip().upper(), (keyword or "").strip()
    if not symbol and not keyword:
        return fail("BAD_ARGUMENT", "symbol 과 keyword 중 하나는 필요합니다.")
    try:
        rows = _cached("bithumb.notices", 120, _bithumb_notices)
    except Exception:
        return fail("UPSTREAM_ERROR", "빗썸 공지를 가져오지 못했습니다.")

    def hit(title):
        return (symbol and (f"({symbol})" in title or f" {symbol} " in f" {title} ")) or (keyword and keyword in title)

    found = [{"title": r.get("title"), "published_at": r.get("published_at"), "url": r.get("pc_url"),
              "categories": r.get("categories") or []} for r in rows if hit(r.get("title") or "")]
    query = " ".join(x for x in (symbol, keyword) if x)
    if not found:
        return fail("NO_RESULT", f"빗썸 최근 공지 {len(rows)}건 중 '{query}' 관련 공지가 없습니다.")
    return ok({"query": query, "searched": len(rows), "notices": found, "source": "빗썸 공지 (api.bithumb.com/v1/notices)"})


# ── ④ 등록 ───────────────────────────────────────────────────
TOOLS = {t.name: t for t in [
    Tool(name="get_premium_candidates", kind="external",
         description="송금할 코인을 아직 정하지 않았거나 김프(국내 프리미엄)를 알아야 할 때 먼저 부른다. "
                     "빗썸 원화가와 바이낸스 USDT가, 원/달러 기준환율로 코인별 김프(%)를 계산한 후보 목록을 준다. "
                     "symbols 를 주면 그 코인만, 없으면 거래대금 상위 limit 개를 준다.",
         parameters={"type": "object", "properties": {
             "symbols": {"type": "array", "items": {"type": "string"}, "description": "예: [\"XRP\",\"SOL\"]"},
             "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 10},
             "exclude": {"type": "array", "items": {"type": "string"}, "description": "이미 살펴본 코인"},
             "target_date": {"type": "string", "description": "송금 예정일 YYYY-MM-DD, 없으면 오늘"}}},
         func=get_premium_candidates),
    Tool(name="get_transfer_status", kind="external",
         description="후보 코인을 실제로 옮길 수 있는지 판단하기 전에 부른다. "
                     "빗썸의 네트워크별 입금·출금 가능 여부와 현재 걸린 투자 경보를 준다.",
         parameters={"type": "object", "properties": {"symbol": {"type": "string"}}, "required": ["symbol"]},
         func=get_transfer_status),
    Tool(name="search_exchange_notices", kind="external",
         description="사용자가 공지·점검·일정·상장/유의 소식을 궁금해하거나, 추천 코인에 최근 공지가 있는지 함께 보여 줄 때 부른다. "
                     "빗썸 최근 공지에서 코인 심볼이나 키워드가 들어간 공지 제목·날짜·링크를 준다.",
         parameters={"type": "object", "properties": {"symbol": {"type": "string"}, "keyword": {"type": "string"}}},
         func=search_exchange_notices),
]}


# 로컬 서버 API 툴 (심화 F3023 캘린더)
TOOLS.update({t.name: t for t in ANALYST_TOOLS + RAG_TOOLS + CALENDAR_TOOLS})


def catalog():
    """Agent 에게 넘기는 것은 이름 · 설명 · 입력 규격뿐"""
    return [{"name": t.name, "description": t.description, "parameters": t.parameters} for t in TOOLS.values()]


def describe():
    """API(/api/tools)와 문서용. 종류(외부/로컬)까지 보여 준다."""
    return [{"name": t.name, "kind": t.kind, "description": t.description, "parameters": t.parameters}
            for t in TOOLS.values()]


if __name__ == "__main__":
    import json
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    for c in describe():
        print(f"[Tool:{c['kind']}]", c["name"], "—", c["description"][:60], "…")

    def trial(label, name, **args):
        r = TOOLS[name].run(**args)
        shown = r["data"] if r["ok"] else r["error"]
        print(f"{r['ok']!s:<5} {name} {label} →", json.dumps(shown, ensure_ascii=False)[:300])

    trial("기본값(날짜·코인 없음)", "get_premium_candidates", limit=3)
    trial("미래 날짜", "get_premium_candidates", symbols=["BTC"],
          target_date=(datetime.now(KST).date() + timedelta(days=3)).isoformat())
    trial("없는 코인", "get_premium_candidates", symbols=["ZZZZ"])
    trial("잘못된 날짜", "get_premium_candidates", target_date="내일")
    trial("정상", "get_transfer_status", symbol="XRP")
    trial("빈 입력", "get_transfer_status", symbol="")
    trial("상태 없음", "get_transfer_status", symbol="ZZZZ")
    trial("결과 없음", "search_exchange_notices", symbol="ZZZZ")
    trial("모르는 인자", "get_transfer_status", foo=1)
