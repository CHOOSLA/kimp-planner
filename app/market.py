"""시세 데이터 층 — 화면의 김프 표 · 차트와 분석가 Tool 이 같이 쓴다

김프 이력은 어느 API 도 주지 않는다. 대신 같은 시각의 캔들 종가로 다시 계산한다.
    김프(t) = 빗썸 원화 종가(t) / (바이낸스 USDT 종가(t) × 그날 원/달러 기준환율) − 1

캔들 맞추기
    빗썸 · 바이낸스 모두 1분 · 30분 · 1시간 캔들은 정각에 시작해 시작 시각으로 그대로 짝지을 수 있다.
    4시간 · 일 캔들은 빗썸이 한국 시각, 바이낸스가 UTC 기준이라 시작이 어긋나므로 쓰지 않는다.
    한쪽에만 있는 시각은 김프를 비워 둔다(지어내지 않는다).

호출 한도 보호: 같은 요청은 짧게 캐시한다 (tools._cached, 키마다 single-flight).
"""
from datetime import datetime, timedelta, timezone

from . import tools

KST = timezone(timedelta(hours=9))
# 기간 → (빗썸 경로, 바이낸스 간격, 캔들 수, 캐시 초)
PERIODS = {
    "1H": ("minutes/1", "1m", 60, 20),
    "24H": ("minutes/30", "30m", 48, 60),
    "7D": ("minutes/60", "1h", 168, 300),
}
HOURLY_MAX = 200          # 빗썸 1시간 캔들 한 번에 최대 200개 (약 8일)


class MarketError(RuntimeError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code, self.message = code, message


def _ms(utc_text):
    return int(datetime.fromisoformat(utc_text).replace(tzinfo=timezone.utc).timestamp() * 1000)


def bithumb_candles(symbol, path, count):
    def fetch():
        rows = tools._get(f"{tools.BITHUMB}/v1/candles/{path}", {"market": f"KRW-{symbol}", "count": count})
        if not isinstance(rows, list):
            raise MarketError("NOT_LISTED", f"{symbol} 은 빗썸 원화 마켓에 없습니다.")
        return sorted(({"t": _ms(r["candle_date_time_utc"]), "open": r["opening_price"], "high": r["high_price"],
                        "low": r["low_price"], "close": r["trade_price"], "value": r.get("candle_acc_trade_price")}
                       for r in rows), key=lambda r: r["t"])
    return tools._cached(f"bc:{symbol}:{path}:{count}", 30, fetch)


def binance_candles(symbol, interval, count):
    def fetch():
        last = None
        for host in tools.BINANCE_HOSTS:
            try:
                rows = tools._get(f"{host}/api/v3/klines", {"symbol": f"{symbol}USDT", "interval": interval, "limit": count})
                return [{"t": k[0], "close": float(k[4])} for k in rows]
            except Exception as e:     # 상장 안 된 심볼은 400. 다음 호스트도 같지만 장애와 구분하지 않는다
                last = e
        raise MarketError("NO_FOREIGN", f"{symbol}USDT 바이낸스 캔들을 받지 못했습니다.") from last
    return tools._cached(f"nc:{symbol}:{interval}:{count}", 30, fetch)


def fx_by_date(days):
    """{YYYY-MM-DD: 원/달러} (주말 포함). 실패하면 빈 dict — 호출 측이 오늘 환율로 대신하고 그 사실을 표시한다"""
    def fetch():
        to = datetime.now(KST).date()
        rows = tools._get("https://api.frankfurter.dev/v2/rates",
                          {"base": "USD", "quotes": "KRW", "from": (to - timedelta(days=days + 1)).isoformat(), "to": to.isoformat()})
        return {r["date"]: float(r["rate"]) for r in rows if r.get("quote") == "KRW"}
    try:
        return tools._cached(f"fx:{days}", 3600, fetch)
    except Exception:
        return {}


def premium_series(symbol, period="24H", count=None):
    """[{t, iso, krw, usdt, fx, premium, high, low, value}] 시간순. premium 은 짝이 없으면 None"""
    symbol = symbol.upper()
    if period not in PERIODS:
        raise MarketError("BAD_ARGUMENT", f"period 는 {', '.join(PERIODS)} 중 하나입니다.")
    path, interval, n, _ = PERIODS[period]
    n = min(count or n, HOURLY_MAX)
    try:
        krw = bithumb_candles(symbol, path, n)
    except MarketError:
        raise
    except Exception:
        raise MarketError("UPSTREAM_ERROR", "빗썸 캔들을 받지 못했습니다.") from None
    if not krw:
        raise MarketError("NO_DATA", f"{symbol} 캔들이 비어 있습니다.")
    try:
        usdt = {c["t"]: c["close"] for c in binance_candles(symbol, interval, n)}
    except MarketError:
        usdt = {}
    days = max(2, (krw[-1]["t"] - krw[0]["t"]) // 86_400_000 + 2)
    fx = fx_by_date(days)
    try:
        today_fx = tools._cached("fx.usdkrw", 3600, tools._usd_krw)["rate"]
    except Exception:
        today_fx = None
    out = []
    for c in krw:
        when = datetime.fromtimestamp(c["t"] / 1000, KST)
        rate = fx.get(when.date().isoformat()) or today_fx
        u = usdt.get(c["t"])
        out.append({**c, "iso": when.isoformat(timespec="minutes"), "usdt": u, "fx": rate,
                    "premium": round((c["close"] / (u * rate) - 1) * 100, 3) if u and rate else None})
    return out


def overview(limit=20):
    """김프 현황 표: 빗썸 거래대금 상위 코인의 김프 · 24시간 등락 · 입출금 · 경보"""
    domestic = tools._cached("bithumb.ticker", 10, tools._bithumb_krw)
    foreign, foreign_source = tools._cached("foreign.ticker", 10, tools._binance_usdt)
    fx = tools._cached("fx.usdkrw", 3600, tools._usd_krw)
    try:
        status = tools._cached("bithumb.status", 60, tools._bithumb_status)
    except Exception:
        status = {}
    try:
        warned = {w.get("market") for w in tools._cached("bithumb.warnings", 60, tools._bithumb_warnings)}
    except Exception:
        warned = None
    listed = sorted((s for s in domestic if s in foreign and s != "USDT"),
                    key=lambda s: domestic[s]["value_24h"] or 0, reverse=True)[:limit]
    rows = []
    for s in listed:
        nets = status.get(s) or []
        rows.append({"symbol": s, "krw_price": domestic[s]["krw"], "usdt_price": foreign[s],
                     "premium_pct": round((domestic[s]["krw"] / (foreign[s] * fx["rate"]) - 1) * 100, 3),
                     "change_24h": domestic[s].get("change_24h"), "trade_value_24h_krw": domestic[s]["value_24h"],
                     # 김프가 ±10% 를 넘으면 심볼만 같은 다른 코인일 수 있다 (예: 빗썸 AI=Gensyn, 바이낸스 AI=Sleepless AI)
                     "suspect": abs(domestic[s]["krw"] / (foreign[s] * fx["rate"]) - 1) >= 0.10,
                     "deposit_ok": any(str(n.get("deposit_status")) == "1" for n in nets) if nets else None,
                     "withdrawal_ok": any(str(n.get("withdrawal_status")) == "1" for n in nets) if nets else None,
                     "warning": (f"KRW-{s}" in warned) if warned is not None else None})
    return {"basis_time": datetime.now(KST).isoformat(timespec="seconds"), "fx": fx, "foreign_source": foreign_source,
            "rows": rows}
