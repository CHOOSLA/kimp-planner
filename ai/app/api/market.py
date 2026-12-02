"""시세 라우터 — 화면의 김프 현황 표와 차트. Agent 를 거치지 않는 읽기 전용 API"""
from fastapi import APIRouter, HTTPException, Query

from .. import analyst, market

router = APIRouter(prefix="/api/market", tags=["market"])


@router.get("")
def overview(limit: int = Query(20, ge=1, le=60)):
    try:
        return market.overview(limit)
    except Exception:
        raise HTTPException(status_code=502, detail="시세를 가져오지 못했습니다.")


@router.get("/{symbol}/chart")
def chart(symbol: str, period: str = "24H", bb_period: int = Query(20, ge=5, le=60), bb_k: float = Query(2.0, ge=0.5, le=4),
          rsi_period: int = Query(14, ge=2, le=50)):
    """가격 · 김프 시계열과 볼린저 밴드 · RSI. 지표는 분석가 Tool 과 같은 함수로 계산한다"""
    try:
        rows = market.premium_series(symbol, period)
    except market.MarketError as e:
        raise HTTPException(status_code=404 if e.code in ("NOT_LISTED", "NO_DATA") else 400 if e.code == "BAD_ARGUMENT" else 502,
                            detail=e.message)
    except Exception:
        raise HTTPException(status_code=502, detail="차트 데이터를 가져오지 못했습니다.")
    closes = [r["close"] for r in rows]
    _, up, lo = analyst.bollinger(closes, bb_period, bb_k)
    rs = analyst.rsi(closes, rsi_period)
    r = lambda x, d: None if x is None else round(x, d)
    return {"symbol": symbol.upper(), "period": period,
            "points": [{"t": p["iso"], "price": p["close"], "premium": p["premium"], "bb_upper": r(u, 6), "bb_lower": r(l, 6),
                        "rsi": r(x, 1)} for p, u, l, x in zip(rows, up, lo, rs)],
            "note": "김프는 같은 시각 빗썸 원화 종가 ÷ (바이낸스 USDT 종가 × 그날 기준환율) 로 다시 계산한 값입니다."}
