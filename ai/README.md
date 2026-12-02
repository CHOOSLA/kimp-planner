# 김프 송금 플래너 — AI Server (AI 두뇌 · 도구 · 로깅)

> **한 줄 요약**: 사람의 질문을 이해하고, **실시간 시세 조회 · 지표 분석 · 공식 문서 검색(RAG) · 캘린더 확인**을 스스로 수행하는 FastAPI + LangGraph AI 서버입니다.

![FastAPI Swagger 문서](docs/screenshots/14_fastapi_docs.jpg)

---

## 1. 이 저장소는 무슨 일을 하나요?

식당으로 치면 **주방장(메인 AI Agent), 요리 도구(Tool 8종), 주방 CCTV(로깅 Agent)** 가 모두 모여 있는 주방입니다.

- **그냥 말만 하는 챗봇이 아닙니다**: 지금 코인 가격이 얼마인지 AI가 기억으로 찍어서 말하지 않고, **실시간 거래소 API 도구를 직접 실행**해서 나온 정확한 숫자로만 답합니다.
- **조건이 안 맞으면 스스로 다시 찾습니다**: 10개 코인에서 못 찾으면 20개 → 40개로 범위를 넓혀 최대 3번 **재계획(Replan)** 합니다.
- **모든 과정을 투명하게 기록합니다**: AI가 어떤 도구를 왜 불렀는지 기록 담당(**로깅 Agent**)이 SQLite에 남기고, 이상한 반복이 없었는지 자동으로 점검합니다.

| 재계획 과정이 기록된 모습 | 로깅 Agent 이상 징후 점검과 AI 진단 |
| --- | --- |
| ![재계획 실행 과정](docs/screenshots/08_trace_replan.jpg) | ![실행 로그 판정](docs/screenshots/13_logs_verdict.jpg) |

---

## 2. AI 두뇌는 어떻게 생각하나요? (5단계 다이어그램)

`app/agent.py`는 **LangGraph**라는 도구로 AI의 작업 순서를 5단계 흐름도로 딱 정해 두었습니다.

```mermaid
flowchart LR
  S(["질문 도착"]) --> A["1. 알아듣기<br/>(analyze · LLM)<br/>의도와 조건 추출"]
  A -->|"인사 · 되묻기 · 바로 저장"| R["5. 쉬운 말로 답변<br/>(respond · LLM)"]
  A -->|"시세·분석·문서·계획 필요"| P["2. 계획 세우기<br/>(plan · 규칙)<br/>호출할 Tool 결정"]
  P --> E["3. 도구 실행<br/>(execute · 규칙)<br/>시세·분석·문서·일정 조회"]
  E --> J["4. 조건 판단<br/>(judge · 규칙)<br/>김프·입출금·일정 검사"]
  J -->|"조건 충족 또는 종료"| R
  J -->|"조건 0개 충족<br/>(최대 3회 재계획)"| P
  R --> Done(["답변 + 실행 기록 반환"])
```

- **왜 2·3·4단계에는 LLM을 쓰지 않나요?**  
  숫자 비교(김프 ≤ 2%)나 출금 가능 여부 필터링은 **AI의 감이 아니라 정확한 파이썬 코드(규칙)** 로 계산해야 실수가 없기 때문입니다!

---

## 3. AI가 골라 쓰는 도구(Tool)와 내부 구조

```mermaid
flowchart TB
  Agent["메인 Agent<br/>(agent.py)"] --> Tools["도구 상자 (tools.py)"]

  subgraph Ext["외부 실시간 API 도구 (6종)"]
    T1["get_premium_candidates<br/>실시간 김프 후보 코인"]
    T2["get_transfer_status<br/>빗썸 입출금 · 투자경보"]
    T3["search_exchange_notices<br/>거래소 최근 공지 검색"]
    T4["analyze_volatility<br/>24시간 변동성 · ATR"]
    T5["analyze_premium_trend<br/>과거 김프 추이 · z점수"]
    T6["technical_indicators<br/>RSI · 볼린저 · 이동평균"]
  end

  subgraph Loc["로컬 서버 도구 (3종)"]
    T7["search_official_docs<br/>공식 문서 RAG (ChromaDB)"]
    T8["get_free_busy<br/>내 캘린더 빈 시간 확인"]
    T9["create_calendar_event<br/>계획을 캘린더에 등록"]
  end

  Tools --> Ext
  Tools --> Loc
  Agent -. "이벤트 발행 (events.py)" .-> Bus["EventBus"]
  Bus -. "구독" .-> Log["로깅 Agent<br/>(logging_agent.py + anomaly.py)"]
  Log --> SQLite[("SQLite WAL<br/>data/planner.db")]
  Agent -->|"계획 저장 콜백"| Spring["백엔드 서버<br/>(backend :8080/api/v1/plans)"]
```

### 공식 문서 RAG는 어떻게 동작하나요? (`app/rag.py`)

```mermaid
flowchart LR
  Boot["서버 시작"] --> Fetch["허용된 공식 문서 7건 수집<br/>(정부 보도자료 · 거래소 · 코인 가이드)"]
  Fetch --> Split["800자 단위로 조각내기"]
  Split --> Embed["임베딩 벡터 생성 후<br/>ChromaDB 색인 저장"]
  Q["질문: 트래블룰이 뭐야?"] --> Search["의미 유사도 + 핵심어 점수 검색"]
  Embed --> Search
  Search --> Cite["근거 문단과 출처 번호 [n] 반환"]
```

---

## 4. 폴더 및 파일 구조

```text
ai/
├── requirements.txt           # 필요한 Python 라이브러리 목록 (버전 고정)
├── .env.example               # API 키 및 설정값 예시 파일
├── Dockerfile                 # 컨테이너 실행 설정
├── scripts/
│   └── google_auth.py         # (선택) 구글 캘린더 연동용 OAuth 토큰 발급 스크립트
└── app/
    ├── main.py                # FastAPI 서버 시작점 (라우터 등록, JWT 헤더 전달 미들웨어)
    ├── config.py              # .env 에서 키·모델·재계획 상한 등 설정 읽기
    ├── agent.py               # LangGraph 5단계 메인 Agent (analyze → plan → execute → judge → respond)
    ├── llm.py                 # SSAFY GMS (OpenAI 호환) 모델 호출 래퍼
    ├── memory.py              # 대화 세션별 기억과 동시 실행 잠금
    ├── tool_base.py           # 모든 Tool 의 공통 규칙 (ok / fail 형식으로만 응답)
    ├── tools.py               # 시세 Tool 3종 + 전체 Tool 카탈로그 등록
    ├── market.py              # 빗썸 · 바이낸스(실패 시 OKX) · 환율 공개 API 조회 및 캐시
    ├── analyst.py             # 분석가 Tool 3종 (변동성 · 김프 추이 · RSI/볼린저/이동평균)
    ├── rag.py                 # 공식 문서 7건 수집 · ChromaDB 색인 · 검색 Tool
    ├── calendar_tools.py      # 캘린더 Tool 2종 (로컬 SQLite / 구글 캘린더 교체 가능)
    ├── plan_client.py         # Spring 백엔드(/api/v1/plans)로 계획 저장을 요청하는 클라이언트
    ├── events.py              # 메인 Agent 와 로깅 Agent 를 느슨하게 연결하는 EventBus
    ├── logging_agent.py       # 이벤트를 받아 SQLite 에 기록하고 종료 시 이상 징후 판정 실행
    ├── anomaly.py             # 규칙 4종 점검 (계획 불일치 · 반복 호출 · 과다 재계획 · 연속 실패)
    ├── store.py               # SQLite(WAL) 로그·판정 저장소
    ├── schemas.py             # 요청/응답 데이터 형식 정의 (Pydantic)
    └── api/                   # FastAPI 엔드포인트 모음 (chat, plans, logs, calendar, market, meta)
```

---

## 5. 직접 실행해 보기

### 1단계: 가상환경 만들기 & 패키지 설치 (처음 한 번)

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
```

### 2단계: API 키 설정

```powershell
copy .env.example .env
```

생성된 `.env` 파일을 열어 `OPENAI_API_KEY=` 뒤에 발급받은 **SSAFY GMS 키**를 붙여 넣습니다. (`.env`는 `.gitignore`에 들어 있어 Git에 올라가지 않습니다.)

### 3단계: AI 서버 켜기

```powershell
.\.venv\Scripts\python -m uvicorn app.main:app --port 8000 --reload
```

켜진 뒤 **http://localhost:8000/docs** 에서 FastAPI 문서를 확인할 수 있습니다.

### (선택) 구글 캘린더 연동하기

기본값은 로컬 SQLite 달력(`CALENDAR_BACKEND=local`)으로 별도 설정 없이 바로 동작합니다.  
구글 캘린더를 쓰고 싶다면:
1. Google Cloud 콘솔에서 OAuth 클라이언트 JSON을 받아 저장소 루트에 `credentials.json`으로 저장합니다.
2. `.\.venv\Scripts\python scripts/google_auth.py`를 실행해 브라우저 로그인을 완료합니다 (`token.json` 생성).
3. `.env`에 `CALENDAR_BACKEND=google`을 넣고 서버를 다시 시작합니다.

---

## 6. 함께 동작하는 다른 저장소 (`kimplanner_10`)

- **Frontend**: [kimplanner_10/frontend](https://lab.ssafy.com/s16/a11/project/finalproject/kimplanner_10/frontend)
- **Backend**: [kimplanner_10/backend](https://lab.ssafy.com/s16/a11/project/finalproject/kimplanner_10/backend)
- **AI Server** (현재 저장소): [kimplanner_10/ai](https://lab.ssafy.com/s16/a11/project/finalproject/kimplanner_10/ai)
- **Infra & Docs**: [kimplanner_10/infra](https://lab.ssafy.com/s16/a11/project/finalproject/kimplanner_10/infra)
