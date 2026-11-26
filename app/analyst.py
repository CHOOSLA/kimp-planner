"""분석가 Tool — 전문가가 보는 지표를 계산하고, 사람이 읽을 쉬운 풀이를 같이 돌려준다

    analyze_volatility       하루 중 몇 시부터 몇 시가 가장 많이 출렁이는지 (시간대별 변동성 · 실현 변동성 · ATR)
    analyze_premium_trend    지금 김프가 평소보다 높은지 낮은지 (평균 · 표준편차 · z점수 · 백분위 · 시간대별 김프)
    technical_indicators     RSI · 볼린저 밴드 · 이동평균 교차 · 거래량 급증

계산은 전부 코드가 한다. 모델은 이 숫자와 풀이(explain)를 근거로 설명만 한다.
지표 설정값(기간 · 폭)은 화면의 '지표 설정'에서 사용자가 정하고, Agent 는 그 값을 고정 인자로 넘긴다.
데이터는 market.premium_series (빗썸 원화 캔들 + 바이낸스 USDT 캔들 + 그날 기준환율).
"""
import math
import statistics as st
from datetime import datetime, timedelta, timezone

from .tool_base import Tool, fail, ok

KST = timezone(timedelta(hours=9))
DEFAULT_SETTINGS = {"days": 7, "window_hours": 3, "interval": "1h", "rsi_period": 14,
                    "bb_period": 20, "bb_k": 2.0, "ma_short": 5, "ma_long": 20}
INTERVAL_PERIOD = {"1m": "1H", "30m": "24H", "1h": "7D"}


# ── 순수 계산 함수 (차트도 같이 쓴다) ─────────────────────────
def sma(xs, n):
    return [None if i + 1 < n else sum(xs[i + 1 - n:i + 1]) / n for i in range(len(xs))]


def bollinger(xs, n=20, k=2.0):
    mid, up, lo = [], [], []
    for i in range(len(xs)):
        if i + 1 < n:
            mid.append(None), up.append(None), lo.append(None)
            continue
        w = xs[i + 1 - n:i + 1]
        m, s = sum(w) / n, st.pstdev(w)
        mid.append(m), up.append(m + k * s), lo.append(m - k * s)
    return mid, up, lo


def rsi(xs, n=14):
    """Wilder RSI. 앞 n 개는 None"""
    out = [None] * len(xs)
    if len(xs) <= n:
        return out
    gains = [max(0, xs[i] - xs[i - 1]) for i in range(1, len(xs))]
    losses = [max(0, xs[i - 1] - xs[i]) for i in range(1, len(xs))]
    ag, al = sum(gains[:n]) / n, sum(losses[:n]) / n
    for i in range(n, len(xs)):
        if i > n:
            ag = (ag * (n - 1) + gains[i - 1]) / n
            al = (al * (n - 1) + losses[i - 1]) / n
        out[i] = 100.0 if al == 0 else 100 - 100 / (1 + ag / al)
    return out


def atr(rows, n=14):
    trs = [rows[0]["high"] - rows[0]["low"]] + [
        max(r["high"] - r["low"], abs(r["high"] - p["close"]), abs(r["low"] - p["close"])) for p, r in zip(rows, rows[1:])]
    return sum(trs[-n:]) / min(n, len(trs))


def _hour(t):
    return datetime.fromtimestamp(t / 1000, KST).hour


def _r(x, d=2):
    return None if x is None else round(x, d)


def _check_symbol(symbol):
    symbol = (symbol or "").strip().upper()
    if not symbol:
        raise ValueError("symbol 은 필수입니다.")
    return symbol


def _series(symbol, period, count=None):
    from . import market      # market 이 tools 를 쓰므로 import 순환을 피해 안에서 가져온다
    return market.premium_series(symbol, period, count)


def _market_fail(e):
    return fail(getattr(e, "code", "UPSTREAM_ERROR"), getattr(e, "message", "시세를 가져오지 못했습니다."))


# ── Tool 1: 시간대별 변동성 ──────────────────────────────────
def analyze_volatility(symbol: str, days: int = 7, window_hours: int = 3):
    try:
        symbol = _check_symbol(symbol)
    except ValueError as e:
        return fail("BAD_ARGUMENT", str(e))
    if not (1 <= int(days) <= 8 and 1 <= int(window_hours) <= 12):
        return fail("BAD_ARGUMENT", "days 는 1~8, window_hours 는 1~12 입니다.")
    try:
        rows = _series(symbol, "7D", 24 * int(days))
    except Exception as e:
        return _market_fail(e)
    if len(rows) < 24:
        return fail("NO_DATA", f"{symbol} 1시간 캔들이 {len(rows)}개뿐이라 시간대를 나눌 수 없습니다.")
    by_hour = {h: [] for h in range(24)}
    for r in rows:
        if r["open"]:
            by_hour[_hour(r["t"])].append((r["high"] - r["low"]) / r["open"] * 100)
    profile = [{"hour": h, "avg_range_pct": _r(sum(v) / len(v), 3) if v else None, "samples": len(v)} for h, v in by_hour.items()]
    vals = [p["avg_range_pct"] or 0 for p in profile]
    w = int(window_hours)
    sums = [(sum(vals[(s + i) % 24] for i in range(w)), s) for s in range(24)]
    hi, lo = max(sums), min(sums)
    rets = [math.log(b["close"] / a["close"]) for a, b in zip(rows, rows[1:]) if a["close"] and b["close"]]
    daily_vol = st.pstdev(rets) * math.sqrt(24) * 100 if len(rets) > 2 else None
    atr_pct = atr(rows) / rows[-1]["close"] * 100
    span = lambda s: f"{s:02d}:00~{(s + w) % 24:02d}:00"
    busiest = sorted(profile, key=lambda p: p["avg_range_pct"] or 0, reverse=True)[:3]
    return ok({
        "symbol": symbol, "days": int(days), "candles": len(rows), "interval": "1h",
        "most_volatile_window": {"window": span(hi[1]), "avg_range_pct_per_hour": _r(hi[0] / w, 3)},
        "calmest_window": {"window": span(lo[1]), "avg_range_pct_per_hour": _r(lo[0] / w, 3)},
        "top_hours": [{"hour": f"{p['hour']:02d}시", "avg_range_pct": p["avg_range_pct"]} for p in busiest],
        "daily_volatility_pct": _r(daily_vol), "atr14_pct": _r(atr_pct, 3), "hourly_profile": profile,
        "explain": [
            f"최근 {days}일 동안 {span(hi[1])} 에 가격이 가장 많이 출렁였습니다 (한 시간에 평균 {hi[0] / w:.2f}% 오르내림).",
            f"가장 잠잠한 시간은 {span(lo[1])} 입니다 (한 시간 평균 {lo[0] / w:.2f}%). 송금처럼 가격이 덜 움직이길 바랄 때 고를 만합니다.",
            f"하루 변동성은 약 {daily_vol:.2f}% 입니다. 하루에 보통 이 정도 폭으로 오르내린다는 뜻입니다." if daily_vol else "하루 변동성은 계산하지 못했습니다.",
            f"ATR(14) 은 가격의 {atr_pct:.2f}% 로, 최근 한 시간 캔들이 평균 이만큼 움직였다는 뜻입니다.",
        ],
        "source": "빗썸 1시간 캔들 (KST 기준 시간대)",
    })


# ── Tool 2: 김프 추이 · 통계 ─────────────────────────────────
def analyze_premium_trend(symbol: str, days: int = 7):
    try:
        symbol = _check_symbol(symbol)
    except ValueError as e:
        return fail("BAD_ARGUMENT", str(e))
    if not 1 <= int(days) <= 8:
        return fail("BAD_ARGUMENT", "days 는 1~8 입니다.")
    try:
        rows = _series(symbol, "7D", 24 * int(days))
    except Exception as e:
        return _market_fail(e)
    pts = [r for r in rows if r["premium"] is not None]
    if len(pts) < 24:
        return fail("NO_DATA", f"{symbol} 은 김프를 계산할 수 있는 시각이 {len(pts)}개뿐입니다 (바이낸스 미상장 또는 데이터 부족).")
    ps = [p["premium"] for p in pts]
    cur, mean, sd = ps[-1], st.mean(ps), st.pstdev(ps)
    z = (cur - mean) / sd if sd else 0.0
    pct = sum(p <= cur for p in ps) / len(ps) * 100
    by_hour = {}
    for p in pts:
        by_hour.setdefault(_hour(p["t"]), []).append(p["premium"])
    hourly = sorted(({"hour": h, "avg_premium_pct": round(sum(v) / len(v), 3)} for h, v in by_hour.items()), key=lambda x: x["hour"])
    low3 = sorted(hourly, key=lambda x: x["avg_premium_pct"])[:3]
    high3 = sorted(hourly, key=lambda x: x["avg_premium_pct"], reverse=True)[:3]
    last24 = ps[-24:]
    slope = (last24[-1] - last24[0])
    lo_p, hi_p = min(pts, key=lambda p: p["premium"]), max(pts, key=lambda p: p["premium"])
    level = "평소보다 꽤 높은 편" if z >= 1 else "평소보다 꽤 낮은 편" if z <= -1 else "평소 수준"
    hrs = lambda xs: ", ".join(f"{x['hour']:02d}시({x['avg_premium_pct']:.2f}%)" for x in xs)
    return ok({
        "symbol": symbol, "days": int(days), "points": len(pts),
        "current_pct": cur, "mean_pct": round(mean, 3), "std_pct": round(sd, 3), "z_score": round(z, 2),
        "percentile": round(pct, 1), "level": level, "change_24h_pctp": round(slope, 3),
        "min": {"pct": lo_p["premium"], "at": lo_p["iso"]}, "max": {"pct": hi_p["premium"], "at": hi_p["iso"]},
        "good_hours_bithumb_to_binance": low3, "good_hours_binance_to_bithumb": high3, "hourly_profile": hourly,
        "explain": [
            f"지금 김프는 {cur:.2f}% 이고, 최근 {days}일 평균은 {mean:.2f}% 입니다. {level}입니다.",
            f"z점수 {z:.2f}: 평소 흔들림(표준편차 {sd:.2f}%p)의 몇 배만큼 평균에서 떨어져 있는지 나타냅니다. ±1 을 넘으면 드문 편입니다.",
            f"백분위 {pct:.0f}: 최근 {days}일 중 {pct:.0f}% 의 시간은 김프가 지금보다 낮거나 같았습니다.",
            f"하루 중 김프가 낮았던 시간: {hrs(low3)} → 빗썸에서 바이낸스로(국내→해외) 보낼 때 유리했던 시간대입니다 (김프가 낮을수록 덜 손해).",
            f"하루 중 김프가 높았던 시간: {hrs(high3)} → 바이낸스에서 빗썸으로(해외→국내) 들여올 때 유리했던 시간대입니다 (김프가 높을수록 이득).",
            f"최근 24시간 동안 김프가 {abs(slope):.2f}%p {'올랐' if slope > 0 else '내렸'}습니다." if slope else "최근 24시간 김프는 거의 그대로입니다.",
        ],
        "note": "과거 패턴이 앞으로도 그대로 반복된다는 보장은 없습니다.",
        "source": "빗썸 1시간 캔들 ÷ (바이낸스 USDT 1시간 캔들 × Frankfurter 일별 기준환율)",
    })


# ── Tool 3: 기술 지표 ────────────────────────────────────────
def technical_indicators(symbol: str, interval: str = "1h", rsi_period: int = 14, bb_period: int = 20,
                         bb_k: float = 2.0, ma_short: int = 5, ma_long: int = 20):
    try:
        symbol = _check_symbol(symbol)
    except ValueError as e:
        return fail("BAD_ARGUMENT", str(e))
    if interval not in INTERVAL_PERIOD:
        return fail("BAD_ARGUMENT", f"interval 은 {', '.join(INTERVAL_PERIOD)} 중 하나입니다.")
    rsi_period, bb_period, ma_short, ma_long, bb_k = int(rsi_period), int(bb_period), int(ma_short), int(ma_long), float(bb_k)
    if not (2 <= rsi_period <= 50 and 5 <= bb_period <= 60 and 0.5 <= bb_k <= 4 and 2 <= ma_short < ma_long <= 60):
        return fail("BAD_ARGUMENT", "rsi 2~50, 볼린저 기간 5~60 · 폭 0.5~4, 이동평균은 짧은 쪽 < 긴 쪽 (최대 60) 입니다.")
    try:
        rows = _series(symbol, INTERVAL_PERIOD[interval])
    except Exception as e:
        return _market_fail(e)
    closes = [r["close"] for r in rows]
    need = max(rsi_period + 1, bb_period, ma_long + 1, 21)
    if len(closes) < need:
        return fail("NO_DATA", f"캔들이 {len(closes)}개라 이 설정(최소 {need}개 필요)으로는 계산할 수 없습니다.")
    r = rsi(closes, rsi_period)[-1]
    mid, up, lo = bollinger(closes, bb_period, bb_k)
    pb = (closes[-1] - lo[-1]) / (up[-1] - lo[-1]) if up[-1] != lo[-1] else 0.5
    bw = (up[-1] - lo[-1]) / mid[-1] * 100
    s, l = sma(closes, ma_short), sma(closes, ma_long)
    cross = ("골든크로스(짧은 평균이 긴 평균을 방금 위로 뚫음)" if s[-2] <= l[-2] and s[-1] > l[-1] else
             "데드크로스(짧은 평균이 긴 평균을 방금 아래로 뚫음)" if s[-2] >= l[-2] and s[-1] < l[-1] else
             "짧은 평균이 위 — 최근 흐름이 오름세" if s[-1] > l[-1] else "짧은 평균이 아래 — 최근 흐름이 내림세")
    # 마지막 캔들은 아직 진행 중이라 거래대금이 덜 쌓였다. 직전에 완성된 캔들을 그 앞 20개 평균과 비교한다
    vals = [x["value"] for x in rows if x.get("value") is not None]
    spike = vals[-2] / (sum(vals[-22:-2]) / 20) if len(vals) >= 22 and sum(vals[-22:-2]) else None
    rsi_label = "많이 오른 편(과매수, 70 이상)" if r >= 70 else "많이 내린 편(과매도, 30 이하)" if r <= 30 else "보통 범위(30~70)"
    bb_label = ("밴드 위로 벗어남 — 평소보다 크게 오른 상태" if pb > 1 else "밴드 아래로 벗어남 — 평소보다 크게 내린 상태" if pb < 0
                else "밴드 위쪽" if pb > 0.8 else "밴드 아래쪽" if pb < 0.2 else "밴드 가운데")
    return ok({
        "symbol": symbol, "interval": interval, "candles": len(closes), "price": closes[-1],
        "settings": {"rsi_period": rsi_period, "bb_period": bb_period, "bb_k": bb_k, "ma_short": ma_short, "ma_long": ma_long},
        "rsi": {"value": round(r, 1), "label": rsi_label},
        "bollinger": {"upper": round(up[-1], 4), "middle": round(mid[-1], 4), "lower": round(lo[-1], 4),
                      "percent_b": round(pb, 2), "bandwidth_pct": round(bw, 2), "label": bb_label},
        "moving_average": {"short": round(s[-1], 4), "long": round(l[-1], 4), "label": cross},
        "volume_spike": None if spike is None else {"ratio": round(spike, 2),
                                                    "label": "거래가 평소의 2배 넘게 몰림" if spike >= 2 else "평소 수준"},
        "explain": [
            f"RSI({rsi_period}) {r:.0f}: 최근 오른 힘과 내린 힘을 0~100 으로 비교한 값입니다. 지금은 {rsi_label}.",
            f"볼린저 밴드({bb_period}, {bb_k:g}): 평균 가격 위아래로 '평소 출렁임' 폭을 그린 띠입니다. 지금 가격은 {bb_label} (%B {pb:.2f}).",
            f"이동평균({ma_short} · {ma_long}): {cross}.",
            (f"직전에 끝난 캔들의 거래대금은 그 앞 20개 평균의 {spike:.1f}배입니다." if spike is not None else "거래대금 비교는 할 수 없었습니다."),
        ],
        "note": "지표는 지난 가격에서 계산한 참고값이며 앞으로의 가격을 알려 주지 않습니다.",
        "source": f"빗썸 {interval} 캔들",
    })


ANALYST_TOOLS = [
    Tool(name="analyze_volatility", kind="external",
         description="사용자가 '언제(몇 시) 가격이 가장 많이/적게 움직이는지', 변동성, 송금하기 잠잠한 시간대를 물을 때 부른다. "
                     "최근 며칠의 1시간 캔들로 시간대별 평균 변동폭, 가장 출렁이는 연속 시간대, 하루 변동성, ATR 을 계산한다.",
         parameters={"type": "object", "properties": {
             "symbol": {"type": "string"}, "days": {"type": "integer", "minimum": 1, "maximum": 8, "default": 7},
             "window_hours": {"type": "integer", "minimum": 1, "maximum": 12, "default": 3}}, "required": ["symbol"]},
         func=analyze_volatility),
    Tool(name="analyze_premium_trend", kind="external",
         description="사용자가 '지금 김프가 높은 편인지', 김프 추이, 김프가 낮아지는/높아지는 시간대, 언제 보내는 게 유리했는지를 물을 때 부른다. "
                     "최근 며칠의 김프를 시간마다 다시 계산해 평균 · 표준편차 · z점수 · 백분위 · 시간대별 평균을 준다.",
         parameters={"type": "object", "properties": {
             "symbol": {"type": "string"}, "days": {"type": "integer", "minimum": 1, "maximum": 8, "default": 7}},
             "required": ["symbol"]},
         func=analyze_premium_trend),
    Tool(name="technical_indicators", kind="external",
         description="사용자가 RSI, 볼린저 밴드, 이동평균, 과매수/과매도, 거래량 급증 같은 기술 지표나 '지금 많이 오른 상태인지'를 물을 때 부른다.",
         parameters={"type": "object", "properties": {
             "symbol": {"type": "string"}, "interval": {"type": "string", "enum": list(INTERVAL_PERIOD), "default": "1h"},
             "rsi_period": {"type": "integer", "default": 14}, "bb_period": {"type": "integer", "default": 20},
             "bb_k": {"type": "number", "default": 2.0}, "ma_short": {"type": "integer", "default": 5},
             "ma_long": {"type": "integer", "default": 20}}, "required": ["symbol"]},
         func=technical_indicators),
]
