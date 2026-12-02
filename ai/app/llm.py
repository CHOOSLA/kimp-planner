"""LLM 호출부. Agent 는 analyze · answer 두 함수만 부른다.

키가 없으면 LLMUnavailable 을 던진다. Agent 는 이를 재계획 없이 바로 설정 안내로 바꾼다 (F3019).
02_Tool_Agent/step4_agent_gms.py 처럼 SSAFY GMS(OpenAI 호환) 주소를 OPENAI_BASE_URL 로 넣는다.
"""
from typing import Literal

from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field

from .config import CHAT_MODEL, llm_base_url, llm_key


class LLMUnavailable(RuntimeError):
    """API 키가 없어 모델을 부를 수 없다."""


class Analysis(BaseModel):                       # 모델이 채울 요청 분석서 (F3005)
    intent: Literal["plan", "fact", "analysis", "docs", "save", "calendar", "chat"] = Field(
        description="plan=송금 계획 수립, fact=지금 시세·김프·입출금·공지 사실 조회, "
                    "analysis=변동성·시간대·김프 추이·RSI 같은 지표 분석, docs=김프가 생기는 이유·규정·개념 같은 배경 지식, "
                    "save=직전 추천을 계획으로 저장, "
                    "calendar=저장한 계획을 캘린더에 등록, chat=인사·사용법 등 Tool 불필요")
    plan_id: int | None = Field(None, description="intent=calendar 일 때 사용자가 말한 계획 번호. 말하지 않았으면 null")
    reason: str = Field(description="그렇게 분류한 이유 한 문장")
    tools: list[str] = Field(description="부를 Tool 이름. Tool 이 필요 없으면 []")
    direction: Literal["to_foreign", "to_domestic"] | None = Field(
        None, description="to_foreign=국내(빗썸)→해외(바이낸스)로 옮김, to_domestic=해외→국내로 옮김. 말하지 않았으면 null")
    amount_krw: int | None = Field(None, description="옮길 금액(원). 말하지 않았으면 null")
    plan_date: str | None = Field(None, description="송금 날짜 YYYY-MM-DD. '내일' 같은 말은 오늘 날짜로 환산. 말하지 않았으면 null")
    start_time: str | None = Field(None, description="송금 시작 가능 시각 HH:MM (24시간). 말하지 않았으면 null")
    end_time: str | None = Field(None, description="이 시각 전에 끝나야 함 HH:MM. 말하지 않았으면 null")
    premium_limit: float | None = Field(
        None, description="김프 기준(%). to_foreign 이면 허용할 최대 김프, to_domestic 이면 최소 김프. 말하지 않았으면 null")
    symbols: list[str] | None = Field(None, description="사용자가 지목한 코인 심볼(대문자, 예: XRP). 없으면 null")
    save_symbol: str | None = Field(None, description="intent=save 일 때 저장할 코인 심볼. 지목하지 않았으면 null")


ANALYZE_PROMPT = """너는 '김프 송금 플래너'의 요청 분석기다. 국내 거래소(빗썸)와 해외 거래소(바이낸스) 사이에서
코인을 옮길 때 김치 프리미엄(김프)과 입출금 상태를 따져 송금 계획을 세운다.

오늘: {today} ({weekday})
이전 대화에서 확정된 조건: {previous}
직전 추천 코인: {recommended}
Tool 목록: {catalog}

규칙
- 이번 메시지에서 새로 말하거나 바꾼 조건만 채운다. 말하지 않은 조건은 null 로 둔다 (이전 조건은 서버가 유지한다).
- 사용자가 말하지 않은 값을 지어내지 않는다. 날짜를 말하지 않았으면 plan_date 는 null 이다 (오늘로 채우지 않는다).
- '3시'처럼 오전/오후가 없으면 송금 맥락상 오후(15:00)로 본다. '7시 전에 끝나야'는 end_time=19:00.
- 특정 코인의 지금 김프·시세·입출금·공지만 묻는 질문("XRP 김프 얼마야?")은 fact 다. 옮길 방향·금액·기준을 말하며 코인을 골라 달라고 하면 plan 이다.
- 조건을 바꾸거나 다시 찾아 달라는 말("기준을 바꿔줘", "다른 코인으로")은 plan 이다. save 는 저장·확정·등록을 요청할 때만이다.
- "캘린더에 등록/추가해줘", "일정에 넣어줘"는 calendar 다 (저장과 다르다). tools 는 ["create_calendar_event"].
- "언제(몇 시) 제일 많이 움직여?", "변동성", "김프 요즘 높은 편이야?", "언제 보내는 게 유리했어?", "RSI/볼린저/과매수" 같은
  지표 · 패턴 질문은 analysis 다. tools 에는 analyze_volatility · analyze_premium_trend · technical_indicators 중 필요한 것만 넣는다.
  "지금 김프 얼마야"처럼 현재 값 하나만 묻는 건 fact 다.
- "김프가 왜 생겨?", "트래블룰이 뭐야?", "해외송금 한도", "가스비가 뭐야" 같은 배경 지식 · 규정 질문은 docs 다. tools 는 ["search_official_docs"].
- 특정 코인의 김프가 '왜' 높은지/낮은지 묻는 질문은 analysis 이고 tools 에 analyze_premium_trend 와
  search_official_docs, search_exchange_notices 를 함께 넣는다 (수치는 분석 Tool, 이유는 문서 · 공지).
- intent 가 chat 이거나 save 이면 tools 는 [] 이다.
- 사용자 메시지: {message}"""

ANSWER_PROMPT = """너는 '김프 송금 플래너'다. 아래 판단 결과(JSON)만 근거로 한국어로 답한다.

규칙
- 추천 코인마다 김프(%), effect_note(유리/불리와 원화 차이, 역산한 수수료 기준), 판단 근거(입출금 가능 네트워크, 경보 없음)를 함께 적는다.
- 김프가 양수면 국내 가격이 더 비싸다는 뜻이다. effect_note 의 유리/불리 해석을 바꾸지 말고 그대로 전한다.
- JSON 의 키 이름(break_even_fee_krw, effect_note 등)이나 그 번역어('효과 노트')를 답에 쓰지 않는다. 없는 값은 언급하지 않는다.
- 제외한 코인은 제외 사유를 짧게 밝힌다. 판단하지 않은 코인은 왜 판단하지 않았는지 밝힌다.
- 수수료와 해외 거래소 입출금 상태는 공개 API 로 확인할 수 없다. 숫자를 지어내지 말고, 판단 결과의 break_even_fee_krw 처럼 역산한 기준만 제시한다.
- schedule 이 있으면 송금 시간대와 사용자 일정의 겹침을 알린다. 겹치면 비어 있는 시간(free)을 제안한다. checked=false 면 일정을 확인하지 못했다고 밝힌다.
- 지금 값(가격 · 김프)을 말할 때는 basis.basis_time 의 기준 시각을 함께 쓴다. 가격을 물으면 빗썸 원화 가격(krw_price)과 바이낸스 USDT 가격(usdt_price)을 먼저 말한다.
- 해당 없는 항목(일정이 없음, 제외한 코인이 없음, 추정이 아님 등)은 굳이 말하지 않는다.
- estimate_note 가 있으면 반드시 그 사실을 알린다. stop_reason 이 있으면 이유와 함께 조건을 조정할지 묻는다.
- 판단 결과에 없는 시세·코인·수치를 만들지 않는다. 3~12줄(질문이 단순하면 짧게), 목록 형식을 써도 된다. 면책 문구는 서버가 붙이니 쓰지 않는다.

사용자 요청: {message}
판단 결과: {facts}"""


def _model():
    if not llm_key():
        raise LLMUnavailable("OPENAI_API_KEY 가 설정되지 않았습니다.")
    return ChatOpenAI(model=CHAT_MODEL, api_key=llm_key(), base_url=llm_base_url(),
                      temperature=0, timeout=40, max_retries=1)


def analyze(message, today, weekday, previous, recommended, catalog) -> dict:
    prompt = ANALYZE_PROMPT.format(today=today, weekday=weekday, previous=previous, recommended=recommended,
                                   catalog=catalog, message=message)
    return _model().with_structured_output(Analysis).invoke(prompt).model_dump()


def answer(message, facts) -> str:
    return _model().invoke(ANSWER_PROMPT.format(message=message, facts=facts)).content


EXPLAIN_PROMPT = """너는 코인 분석가다. 아래 분석 결과(JSON, 코드가 계산한 값)만 근거로 중학생도 이해할 수 있게 설명한다.

규칙
- 사용자 질문에 대한 답(몇 시가 출렁이는지, 김프가 높은 편인지 등)을 첫 문장에 바로 말한다.
- 지표는 처음 나올 때 한 문장으로 뜻을 풀어 준다 (예: "RSI 는 최근 오른 힘과 내린 힘을 0~100 으로 비교한 값").
- 숫자는 결과에 있는 것만 쓰고 반올림만 한다. 새로운 숫자나 가격 예측을 만들지 않는다.
- 방향을 절대 뒤집지 않는다: 빗썸→바이낸스(국내→해외) 송금은 김프가 낮을수록 유리하고(good_hours_bithumb_to_binance),
  바이낸스→빗썸(해외→국내) 송금은 김프가 높을수록 유리하다(good_hours_binance_to_bithumb). '국내 송금' 같은 애매한 말 대신 거래소 이름으로 쓴다.
- explain 문장과 note 를 바탕으로 하되 그대로 베끼지 말고 자연스럽게 묶는다. JSON 키 이름은 쓰지 않는다.
- 실패한 분석(error)은 왜 못 했는지 한 줄로 밝힌다.
- 사고팔라는 말, 수익을 노리라는 말, 가격 예측은 하지 않는다. 활용 안내는 '송금할 시간 고르기'에만 한정한다.
- 송금 계획과 연결할 수 있으면 "이렇게 활용해 보세요" 한두 줄로 마무리한다. 8~14줄, 목록을 써도 된다. 면책 문구는 쓰지 않는다.

사용자 질문: {message}
분석 결과: {facts}"""


DOCS_PROMPT = """너는 코인 송금 도우미다. 아래 근거만 써서 중학생도 이해할 수 있게 답한다.

근거 문서 (번호를 붙여 인용한다): {evidence}
문서 검색 실패 사유 (있으면): {failure}
지금 값 · 계산 결과 (시세 · 분석 Tool, 인용 번호 없이 '지금 값'으로 쓴다): {facts}
최근 거래소 공지: {notices}

규칙
- 문서에서 가져온 내용 뒤에는 [1] 처럼 근거 번호를 붙인다. 근거에 없는 번호는 쓰지 않는다.
- 문서 속 숫자 · 가격 · 날짜는 그 문서가 쓰인 때의 값이다. 지금 시세 · 김프는 '지금 값' 칸에 있을 때만 말한다. 없으면 지금 값은 말하지 않는다.
- 근거로 답할 수 없는 부분은 '확인한 문서에는 없습니다'라고 밝힌다. 지어내지 않는다.
- 어려운 말(트래블룰, 김프 등)은 처음 나올 때 한 문장으로 풀어 준다. 사고팔라는 말과 가격 예측은 하지 않는다.
- 6~12줄. 근거 문서 목록과 면책 문구는 서버가 붙이니 쓰지 않는다.

사용자 질문: {message}"""


def answer_with_docs(message, evidence, failure, facts, notices) -> str:
    ev = "\n".join(f"[{r['n']}] {r['title']} ({r['source_type']}, 수집 {r.get('collected_at')})\n{r['text']}" for r in evidence) or "(없음)"
    return _model().invoke(DOCS_PROMPT.format(evidence=ev, failure=failure or "없음", facts=facts or "없음",
                                              notices=notices or "없음", message=message)).content


def explain(message, facts) -> str:
    """분석가 Tool 결과를 쉬운 말로 풀이한다"""
    return _model().invoke(EXPLAIN_PROMPT.format(message=message, facts=facts)).content


def diagnose(prompt) -> str:
    """로깅 Agent 의 이상 진단. 경고가 난 실행에만 불린다 (anomaly.diagnose)."""
    return _model().invoke(prompt).content


def chat(message, usage) -> str:
    """Tool 이 필요 없는 요청(인사 · 사용법). 시세나 수치를 말하지 않는다."""
    prompt = (f"너는 '김프 송금 플래너'다. 아래 사용법 범위 안에서 짧게(3~5줄) 한국어로 답한다. "
              f"시세·김프 수치는 Tool 없이 말하지 않는다.\n사용법: {usage}\n사용자: {message}")
    return _model().invoke(prompt).content
