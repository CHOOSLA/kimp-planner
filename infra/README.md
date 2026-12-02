# 김프 송금 플래너 (Kimp Planner)

> **한 줄 요약**: 코인을 한국 거래소(빗썸)와 해외 거래소(바이낸스) 사이에서 옮길 때, **어떤 코인으로 언제 보내면 덜 손해 보는지 AI가 실시간 시세를 확인해서 알려 주는 웹 서비스**입니다.

![첫 화면: 왼쪽은 김프 현황표와 차트, 오른쪽은 AI와 대화하는 곳](docs/screenshots/01_home.jpg)

> 이 서비스가 보여 주는 숫자는 공개 시세로 계산한 **참고 정보**입니다. 투자나 송금에 대한 전문가 조언을 대신하지 않습니다.

---

## 목차

1. [먼저, 이 서비스는 왜 만들었나요? (김프가 뭐예요?)](#1-먼저-이-서비스는-왜-만들었나요-김프가-뭐예요)
2. [화면으로 미리 보는 핵심 기능 5가지](#2-화면으로-미리-보는-핵심-기능-5가지)
3. [전체 구조도 — 식당에 비유해 이해하기](#3-전체-구조도--식당에-비유해-이해하기)
4. [질문 하나가 답이 되기까지 (동작 흐름 다이어그램)](#4-질문-하나가-답이-되기까지-동작-흐름-다이어그램)
5. [데이터베이스 구조 (ER 다이어그램)](#5-데이터베이스-구조-er-다이어그램)
6. [4개 저장소 한눈에 보기 (`kimplanner_10`)](#6-4개-저장소-한눈에-보기-kimplanner_10)
7. [내 컴퓨터에서 직접 켜 보기 (따라 하기)](#7-내-컴퓨터에서-직접-켜-보기-따라-하기)
8. [자주 나오는 코딩 용어 쉬운 사전](#8-자주-나오는-코딩-용어-쉬운-사전)
9. [이렇게 물어보세요 & 문제 해결](#9-이렇게-물어보세요--문제-해결)
10. [더 자세한 문서](#10-더-자세한-문서)

---

## 1. 먼저, 이 서비스는 왜 만들었나요? (김프가 뭐예요?)

똑같은 과자가 **한국 편의점에서는 1,020원**, **미국 마트에서는(원화로 바꾸면) 1,000원**이라고 생각해 봅시다.  
한국이 **2% 더 비쌉니다.** 암호화폐(코인)에서도 똑같은 일이 자주 생기는데, 한국 거래소가 해외 거래소보다 얼마나 더 비싼지를 **김치 프리미엄(줄여서 김프)** 이라고 부릅니다.

```text
김프(%) = 빗썸 원화 가격 ÷ (바이낸스 달러 가격 × 원/달러 환율) − 1
```

코인을 옮길 때는 **방향에 따라 유리한 조건이 정반대**가 됩니다.

| 옮기는 방향 | 김프가 클수록 | 쉬운 이유 |
| --- | --- | --- |
| 빗썸 → 바이낸스 (한국 → 해외) | **불리** | 한국에서 비싸게 사서 해외로 보내는 셈이라서 |
| 바이낸스 → 빗썸 (해외 → 한국) | **유리** | 해외에서 싸게 사서 한국으로 들여오는 셈이라서 |

게다가 **"지금 출금이 막혀 있지는 않은지"**, **"최근에 가격이 너무 출렁이지는 않는지"**, **"내가 바쁜 시간과 겹치지는 않는지"** 까지 사람이 일일이 찾아보려면 너무 번거롭습니다.  
**김프 송금 플래너**는 이 모든 확인을 AI가 대신 해 주고, 송금 계획까지 달력에 챙겨 주는 서비스입니다.

---

## 2. 화면으로 미리 보는 핵심 기능 5가지

### ① AI랑 대화하며 송금 계획 짜기 (자동 재계획 포함)

> *"내일 오후 2시부터 5시 사이에 300만원을 바이낸스로 옮기려는데 김프 2% 이하인 코인 찾아줘"*

이렇게 평소에 말하듯 질문하면 AI가 스스로 5단계로 일합니다.

1. **알아듣기**: 방향(한국→해외), 금액(300만원), 기준(김프 2% 이하), 시간(내일 14~17시)을 뽑아냅니다. 꼭 필요한 조건이 빠지면 추측하지 않고 먼저 되묻습니다.
2. **시세 가져오기**: 빗썸·바이낸스·환율 API에서 **지금 가격**을 실시간으로 가져옵니다.
3. **안전 검사**: 출금이 막힌 코인, 투자 경보가 뜬 코인, 기준을 넘는 코인을 이유와 함께 걸러냅니다. 내 캘린더 일정도 확인합니다.
4. **추천하기**: 가장 유리한 코인 3개와 예상 김프 차액("약 25,470원 불리")을 계산해 보여 줍니다.

![송금 계획 답변: 추천 코인 카드, 일정 확인, 계획으로 저장 버튼](docs/screenshots/07_plan_answer.jpg)

조건에 맞는 코인이 하나도 없으면 **포기하지 않고 후보 코인을 넓혀서 다시 찾습니다(재계획)**.  
거래대금 순위 10개 → 다음 10개 → 20개 → 40개까지 최대 3번 다시 시도하고, 그래도 없으면 왜 못 찾았는지 솔직하게 설명합니다.

![실행 과정: 재계획 1·2·3회차가 노란 줄로 표시되고 마지막에 상한 도달로 멈춤](docs/screenshots/08_trace_replan.jpg)

---

### ② 데이터 분석가처럼 차트와 지표 풀어 주기

*"XRP 요즘 몇 시에 제일 많이 움직여?"*, *"BTC 김프 지금 평소보다 높은 편이야?"* 처럼 물으면 AI가 직접 계산 도구(Tool)를 골라 실행하고, 결과를 쉬운 말과 그래프로 설명해 줍니다.

| 분석 도구 | 알려 주는 것 | 쉽게 말하면 |
| --- | --- | --- |
| 시간대별 변동성 | 하루 중 가격이 가장 크게/적게 움직이는 시간대, ATR | "몇 시가 제일 잠잠해서 송금하기 안전할까?" |
| 김프 추이 | 지금 김프, 최근 평균, 백분위, 시간대별 평균 김프 | "지금 김프가 평소보다 높은 편인가? 몇 시에 낮았나?" |
| 기술 지표 | RSI, 볼린저 밴드, 이동평균, 거래량 급증 | "요즘 너무 많이 오른 상태는 아닐까?" |

![변동성 분석: 밤 11시~새벽 2시가 가장 많이 움직인다는 답과 24시간 막대그래프](docs/screenshots/02_analysis_volatility.jpg)

![김프 추이 분석: 지금 김프가 평소 수준이고, 저녁 6~10시에 김프가 낮았다는 답](docs/screenshots/03_analysis_premium.jpg)

**지표 설정** 버튼에서 분석 기간이나 RSI 기간을 직접 바꿀 수도 있습니다.

![지표 설정: 분석 기간, RSI 기간, 볼린저 기간과 폭, 이동평균을 직접 정하는 칸](docs/screenshots/09_settings.jpg)

---

### ③ 공식 문서에서 근거를 찾아 설명하기 (RAG)

*"트래블룰이 뭐야?"*, *"해외송금 한도가 있어?"* 처럼 **시세표만 봐서는 알 수 없는 배경 지식**은 미리 모아 둔 공식 문서(정부 보도자료, 거래소 API 문서, 코인 공식 가이드)에서 찾아 답합니다. 답변 속 `[3]` 같은 번호를 보면 어떤 문서에서 찾았는지 바로 확인할 수 있습니다.

![문서 기반 답변: 트래블룰 설명과 [3] 인용, 근거 문서 목록](docs/screenshots/04_docs_answer.jpg)

![근거 문서 카드: 출처, 수집일, 이용 조건, 관련 문단](docs/screenshots/05_docs_sources.jpg)

> **중요한 약속**: 지금 시세는 절대 옛날 문서에서 가져오지 않고, 무조건 거래소 API에서 실시간으로 조회합니다.

---

### ④ 로그인 · 송금 계획 저장 · 캘린더 등록 · 시간 겹침 알림

마음에 드는 추천은 **계획으로 저장** 버튼이나 *"첫번째 코인 저장해줘"* 라는 말로 MySQL 데이터베이스에 저장합니다.  
저장한 계획은 **계획 관리** 탭에서 검색·수정·삭제하고 캘린더에도 등록할 수 있습니다.

![계획 관리: 저장한 계획 목록과 캘린더 등록 알림](docs/screenshots/10_plans_calendar.jpg)

같은 날 시간이 겹치는 계획을 저장하면 저장은 해 주되 **노란색 알림으로 겹친다고 바로 알려 줍니다.**

![계획 수정 후 겹침 알림: 같은 날 14~17시 계획과 겹친다는 노란 안내](docs/screenshots/12_plan_overlap.jpg)

---

### ⑤ 실행 로그와 AI 자동 점검 (주방 CCTV)

AI가 일하는 동안에는 처리 중 안내가 보이고, 끝난 뒤에는 모든 단계(알아듣기 → 계획 → 도구 호출 → 판단 → 답변)가 **실행 로그** 탭에 고스란히 기록됩니다.  
기록 담당(**로깅 Agent**)은 이상한 행동(같은 도구 반복 호출, 재계획 상한 도달 등)이 있었는지 자동으로 점검하고, 경고가 뜬 경우에만 AI가 원인을 짧게 진단해 줍니다.

![처리 중 표시](docs/screenshots/06_processing.jpg)

![실행 로그: 이상 징후 점검(경고: 과다 재계획)과 AI 진단, 단계별 기록](docs/screenshots/13_logs_verdict.jpg)

---

## 3. 전체 구조도 — 식당에 비유해 이해하기

프로그램이 여러 개로 나뉘어 있어서 처음 보면 복잡해 보일 수 있지만, **식당**에 비유하면 아주 간단합니다.

| 저장소(서버) | 식당에서의 역할 | 실제로 하는 일 | 사용 기술 | 포트 |
| --- | --- | --- | --- | --- |
| **`frontend`** | 손님이 보는 메뉴판과 테이블 | 시세표, SVG 차트, 채팅창, 계획 관리 화면 | HTML · CSS · JS | `:5500` |
| **`backend`** | 홀 매니저 & 예약 장부 | 로그인(JWT), 계획 저장(MySQL), AI 요청 줄 세우기 | Spring Boot 4.1 · Java 21 · MyBatis | `:8080` |
| **`ai`** | 주방장과 요리 도구들 | 질문 이해, 실시간 시세/분석 Tool 실행, RAG, 로깅 Agent | FastAPI · Python 3.12 · LangGraph | `:8000` |
| **`infra`** | 매장 설계도 & 개점 매뉴얼 | 문서, 한 번에 켜는 스크립트(`run.ps1`, Docker), 통합 테스트 | Docker Compose · PowerShell · Python | — |

```mermaid
flowchart LR
  User["사용자 브라우저<br/>(frontend :5500)"] -->|"모든 요청 (/api/v1, JWT)"| BE["서비스 백엔드<br/>(backend :8080 · Spring Boot)"]
  BE -->|"회원 · 송금 계획 저장"| DB[("MySQL 8.0<br/>(:3306)")]
  BE -->|"대화 · 시세 · 로그 · 캘린더 전달"| AI["AI 서버<br/>(ai :8000 · FastAPI)"]
  AI -->|"계획 저장 콜백 (JWT 전달)"| BE

  subgraph Tools["AI 가 골라 쓰는 도구 (Tool)"]
    T1["시세 도구<br/>(빗썸 · 바이낸스 · 환율)"]
    T2["분석 도구<br/>(변동성 · 김프추이 · RSI/BB)"]
    T3["공식 문서 RAG<br/>(ChromaDB + SQLite)"]
    T4["캘린더 도구<br/>(로컬 SQLite / Google)"]
  end

  AI --> T1
  AI --> T2
  AI --> T3
  AI --> T4
  AI -. "실행 이벤트 발행" .-> Log["로깅 Agent<br/>(기록 + 이상 징후 점검)"]
```

---

## 4. 질문 하나가 답이 되기까지 (동작 흐름 다이어그램)

### ① 전체 서버 간 통신 순서 (시퀀스 다이어그램)

사용자가 채팅창에 질문을 보내면 어떤 순서로 서버들이 주고받는지 한눈에 볼 수 있습니다.

```mermaid
sequenceDiagram
  autonumber
  actor U as 사용자 (frontend :5500)
  participant BE as 백엔드 (backend :8080)
  participant AI as AI 서버 (ai :8000)
  participant EX as 외부 시세 API (빗썸·바이낸스)
  participant DB as MySQL (:3306)

  U->>BE: 1. 로그인 요청 (POST /api/v1/auth/login)
  BE->>DB: 회원 확인 및 Refresh 토큰 저장
  BE-->>U: Access + Refresh 토큰(출입증) 발급

  U->>BE: 2. "내일 300만원 보낼 코인 찾아줘" (JWT + Idempotency-Key)
  Note over BE: 같은 대화 중복 실행 방지 · 동시 요청 수 제한
  BE->>AI: 3. 질문 + 사용자 JWT 전달 (POST /api/chat)
  AI->>EX: 4. 실시간 시세 · 입출금 상태 · 환율 조회
  EX-->>AI: 최신 시세 데이터 응답
  Note over AI: 조건 판단 (부족하면 최대 3회 재계획)
  AI-->>BE: 5. 추천 코인 + 설명 + 실행 과정(trace) 반환
  BE-->>U: 6. 화면에 답변과 추천 카드 표시

  U->>BE: 7. "계획으로 저장" 클릭 (POST /api/v1/plans)
  BE->>DB: 계획 저장 + 같은 날 시간 겹침 확인
  BE-->>U: 저장 완료 (겹치면 알림 포함)
```

### ② AI 서버 내부의 5단계 생각 회로 (LangGraph Agent)

```mermaid
flowchart LR
  A["1. 알아듣기<br/>(analyze)"] --> P["2. 계획 세우기<br/>(plan)"]
  P --> E["3. 도구 실행<br/>(execute)"]
  E --> J["4. 조건 판단<br/>(judge)"]
  J -->|"충족 코인 찾음"| R["5. 쉬운 말로 답변<br/>(respond)"]
  J -->|"맞는 코인 없음 (최대 3번 재계획)"| P
  A -->|"인사 · 되묻기 · 바로 저장"| R
```

---

## 5. 데이터베이스 구조 (ER 다이어그램)

서비스 백엔드(`backend`)는 MySQL 8.0에 **회원(`member`)** 과 **송금 계획(`plans`)** 두 개의 테이블을 관리합니다.  
한 명의 회원이 여러 개의 송금 계획을 가질 수 있는 **1 : N 관계**입니다.

```mermaid
erDiagram
  MEMBER ||--o{ PLANS : "작성 (1 : N)"

  MEMBER {
    int mno PK "회원 번호 (자동 증가)"
    varchar name "이름"
    varchar email UK "이메일 (로그인 ID)"
    varchar password "BCrypt 암호화 비밀번호"
    varchar role "권한 (USER / ADMIN)"
    varchar refresh "JWT Refresh 토큰"
    varchar created_at "가입 시각"
  }

  PLANS {
    bigint id PK "계획 번호 (자동 증가)"
    int mno FK "작성자 회원 번호"
    varchar title "계획 제목"
    varchar symbol "코인 심볼 (예: XRP, BTC)"
    varchar direction "방향 (to_foreign / to_domestic)"
    bigint amount_krw "송금 금액 (원)"
    varchar plan_date "예정 날짜 (YYYY-MM-DD)"
    varchar start_time "시작 시각 (HH:MM)"
    varchar end_time "종료 시각 (HH:MM)"
    double premium_pct "참고 김프 (%)"
    varchar memo "메모"
    int version "동시 수정 충돌 방지 번호"
    varchar created_at "생성 시각"
    varchar updated_at "수정 시각"
  }
```

---

## 6. 4개 저장소 한눈에 보기 (`kimplanner_10`)

이 프로젝트는 역할이 분명하게 나뉘도록 **4개의 독립 저장소**로 분리되어 있습니다.

```text
FinalProject/                   ← 4개 저장소를 같은 폴더 아래 나란히 클론
├── frontend/                   ← 화면 (HTML · CSS · JS · SVG 차트 · config.js)
├── backend/                    ← 서비스 백엔드 (Spring Boot 4.1 · MyBatis · MySQL · JWT)
├── ai/                         ← AI 서버 (FastAPI · LangGraph · Tool 8종 · RAG · 로깅 Agent)
└── infra/                      ← [현재 저장소] 전체 README · 기술 문서 · 통합 실행 · 검증 스크립트
    ├── README.md               ← 지금 보고 있는 전체 안내서
    ├── kimplanner.code-workspace ← VS Code 멀티 루트 워크스페이스 · 3개 서버 동시 실행(Ctrl+Shift+B)
    ├── run.ps1                 ← Windows 에서 3개 서버를 한 번에 띄우는 스크립트
    ├── docker-compose.yml      ← MySQL 포함 전체 4개 컨테이너를 한 번에 실행
    ├── .env.example            ← Docker 통합 실행용 환경변수 예시
    ├── docs/
    │   ├── TECHNICAL.md        ← 설계 · 동시성 · 검증 상세 기술 문서
    │   ├── checklist/          ← 셀프 체크리스트 및 대표 시나리오 결과
    │   ├── samples/            ← 실제 실행 로그 JSON 샘플
    │   └── screenshots/        ← 서비스 화면 · Swagger 스크린샷 14장
    └── scripts/
        ├── concurrency_check.py ← JWT 보안 · 동시성 검증 스크립트
        ├── scenario_check.py    ← 대표 시나리오 자동 검증 스크립트
        └── checklist.py         ← 셀프 체크리스트 자동 검증 스크립트
```

각 저장소의 자세한 구조와 실행법은 개별 README에서도 확인할 수 있습니다.

- **Frontend**: [kimplanner_10/frontend](https://lab.ssafy.com/s16/a11/project/finalproject/kimplanner_10/frontend)
- **Backend**: [kimplanner_10/backend](https://lab.ssafy.com/s16/a11/project/finalproject/kimplanner_10/backend)
- **AI Server**: [kimplanner_10/ai](https://lab.ssafy.com/s16/a11/project/finalproject/kimplanner_10/ai)
- **Infra & Docs**: [kimplanner_10/infra](https://lab.ssafy.com/s16/a11/project/finalproject/kimplanner_10/infra)

---

## 7. 내 컴퓨터에서 직접 켜 보기 (따라 하기)

### 준비물
- **필수**: SSAFY GMS API 키 (`OPENAI_API_KEY`)
- **방법 A (로컬 실행)**: Python 3.12, Java(JDK) 21, MySQL 8.0
- **방법 B (Docker 실행)**: Docker Desktop만 있으면 Java·Python·MySQL을 따로 설치하지 않아도 됩니다!

### 1단계: 4개 저장소를 같은 폴더에 내려받기

```powershell
mkdir kimplanner
cd kimplanner
git clone https://lab.ssafy.com/s16/a11/project/finalproject/kimplanner_10/frontend.git
git clone https://lab.ssafy.com/s16/a11/project/finalproject/kimplanner_10/backend.git
git clone https://lab.ssafy.com/s16/a11/project/finalproject/kimplanner_10/ai.git
git clone https://lab.ssafy.com/s16/a11/project/finalproject/kimplanner_10/infra.git
```

### 2단계-A: Windows PowerShell로 바로 실행하기

> 로컬 MySQL에 `kimp_planner` DB가 준비되어 있어야 합니다. (`backend/.env.example` 참고)

```powershell
cd infra
pwsh -File run.ps1 -Setup   # 처음 한 번: ai/.venv 생성, 패키지 설치, ai/.env 복사
# → 생성된 ai/.env 파일을 열어 OPENAI_API_KEY= 뒤에 GMS 키를 붙여 넣으세요!
pwsh -File run.ps1          # 다음부터는 이 한 줄로 3개 서버 동시 실행
```

### 2단계-B: Docker Compose로 한 방에 실행하기 (MySQL까지 자동!)

```powershell
cd infra
copy .env.example .env      # .env 파일을 열어 OPENAI_API_KEY= 뒤에 GMS 키 입력
docker compose up --build
```

### 2단계-C: VS Code에서 4개 저장소를 한 창에 열고 한 번에 실행하기

1. VS Code에서 **File → Open Workspace from File...** → `infra/kimplanner.code-workspace` 열기
   - `infra`, `frontend`, `backend`, `ai` 4개 저장소가 한 창에 열리고 Git(Source Control)도 각각 추적됩니다.
2. 처음 한 번만 `Ctrl + Shift + P` → **Tasks: Run Task** → **`AI 초기 설정 (venv + 패키지 + .env)`** 실행 후 생성된 `ai/.env`에 `OPENAI_API_KEY` 입력
3. **`Ctrl + Shift + B`** (기본 빌드 작업: `전체 서버 실행 (BE + AI + FE)`)를 누르면 VS Code 내장 터미널에서 Spring(`:8080`), FastAPI(`:8000`), Frontend(`:5500`)가 동시에 실행됩니다.

### 3단계: 브라우저로 접속하기

| 주소 | 보이는 화면 |
| --- | --- |
| **http://localhost:5500** | 김프 송금 플래너 메인 화면 (데모 계정: `user@ssafy.com` / `1234`) |
| **http://localhost:8080/swagger-ui/index.html** | Spring Boot 백엔드 API 문서 (Swagger) |
| **http://localhost:8000/docs** | FastAPI AI 서버 API 문서 (Swagger) |

| Spring Boot API 문서 | FastAPI AI API 문서 |
| --- | --- |
| ![Spring Swagger](docs/screenshots/15_spring_swagger.jpg) | ![FastAPI Docs](docs/screenshots/14_fastapi_docs.jpg) |

> 처음 켜면 AI 서버가 공식 문서 7건을 모아 색인하는 데 약 1분 걸립니다. 그 뒤부터 문서 질문도 바로 답합니다.

---

## 8. 자주 나오는 코딩 용어 쉬운 사전

이 프로젝트에서 쓰인 핵심 기술을 중학생 코딩 동아리 눈높이로 정리했습니다.

| 용어 | 쉬운 설명 | 우리 프로젝트에서 어디에 쓰이나요? |
| --- | --- | --- |
| **API (에이피아이)** | 프로그램끼리 "이거 줘!", "여기 있어!" 하고 약속한 메뉴판 | 화면 ↔ 백엔드 ↔ AI 서버 ↔ 거래소 시세 통신 |
| **JWT (제이더블유티)** | 로그인할 때 받는 **전자 출입증**. 요청마다 들고 다니며 "나 맞아요!" 증명 | 백엔드 로그인·토큰 갱신, 계획 저장 인증 |
| **AI Agent (에이전트)** | 그냥 말만 하는 챗봇이 아니라, **스스로 도구를 골라 실행하고 결과까지 판단하는 AI** | `ai` 서버의 LangGraph 5단계 흐름 |
| **Tool (도구)** | AI가 필요할 때 눌러 쓰는 계산기·검색기 버튼 | 시세 조회, 변동성 분석, 캘린더 등록 등 8종 |
| **RAG (래그)** | 시험 볼 때 **오픈북**처럼 공식 문서를 먼저 찾아보고 근거와 함께 답하는 기술 | 트래블룰·해외송금 한도 등 배경 지식 답변 |
| **Idempotency-Key** | "주문하기" 버튼을 실수로 두 번 눌러도 **결제가 두 번 안 되게 막는 번호표** | 채팅 버튼 중복 클릭 방지 (`backend`) |
| **낙관적 잠금 (`version`)** | 친구 두 명이 같은 문서를 동시에 고칠 때, **나중에 저장한 사람이 덮어쓰지 않게 막는 번호** | 두 탭에서 같은 송금 계획 수정 시 `409` 충돌 안내 |
| **Docker Compose** | MySQL·백엔드·AI·화면을 **도시락 세트처럼 한 번에 포장해서 실행**하는 도구 | `infra/docker-compose.yml` |

---

## 9. 이렇게 물어보세요 & 문제 해결

### 추천 질문 예시

| 하고 싶은 것 | 이렇게 물어보세요 |
| --- | --- |
| 송금 계획 | `내일 오후 2시부터 5시 사이에 300만원을 바이낸스로 옮기려는데 김프 2% 이하인 코인 찾아줘` |
| 반대 방향 계획 | `해외에서 국내로 500만원 들여오려는데 김프 2% 이상인 코인 있어?` |
| 조건만 바꾸기 | `김프 기준만 1%로 바꿔줘` |
| 저장 · 캘린더 | `11월 21일 14시부터 17시로 첫번째 코인 저장해줘` → `방금 저장한 계획 캘린더에 등록해줘` |
| 지금 시세 | `XRP 지금 가격이랑 김프 얼마야?` |
| 변동성 분석 | `XRP 요즘 몇 시에 제일 많이 움직여?` |
| 김프 추이 | `BTC 김프 지금 평소보다 높은 편이야? 언제 보내는 게 유리했어?` |
| 기술 지표 | `SOL RSI 랑 볼린저 밴드 어때?` |
| 배경 지식 (RAG) | `트래블룰이 뭐야?` · `해외송금 한도가 있어?` |

### 안 될 때는 여기부터 확인하세요

| 화면에 보이는 안내 | 이유와 해결 방법 |
| --- | --- |
| `"서비스 서버(Spring, 8080)에 연결하지 못했습니다"` | `backend` 서버가 꺼져 있습니다. `run.ps1` 또는 `mvnw spring-boot:run`을 켜세요. |
| `"AI 서버에 연결하지 못했습니다"` | `ai` 서버(8000)가 꺼져 있습니다. |
| 노란 띠 `"AI 모델 키가 설정되지 않았습니다"` | `ai/.env`의 `OPENAI_API_KEY`가 비어 있거나 틀렸습니다. 수정 후 AI 서버를 다시 켜세요. |
| `"아직 공식 문서를 모아 색인하지 못했습니다"` | 서버를 켠 직후입니다. 1분쯤 뒤 다시 물어보세요. |
| `"앞 질문의 답을 만드는 중입니다"` | 같은 대화에서 앞 질문이 끝나기 전에 또 보냈습니다. 답이 온 뒤 보내세요. |

---

## 10. 더 자세한 문서

- **상세 기술 설계 · 동시성 처리 · 검증 기록**: [docs/TECHNICAL.md](docs/TECHNICAL.md)
- **셀프 체크리스트 결과**: [docs/checklist/RESULTS.md](docs/checklist/RESULTS.md)
- **대표 시나리오 실행 기록**: [docs/checklist/SCENARIOS.md](docs/checklist/SCENARIOS.md)
