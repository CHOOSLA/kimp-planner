# 김프 송금 플래너 (Kimp Planner)

**빗썸과 바이낸스 사이에서 코인을 옮길 때, 어떤 코인으로 언제 보내야 덜 손해 보는지 AI Agent가 실시간 시세로 계산해 계획까지 세워 주는 웹 서비스입니다.**

![Java](https://img.shields.io/badge/Java_21-007396?style=flat-square&logo=openjdk&logoColor=white)
![Spring Boot](https://img.shields.io/badge/Spring_Boot_4.1-6DB33F?style=flat-square&logo=springboot&logoColor=white)
![Spring AI](https://img.shields.io/badge/Spring_AI_2.0-6DB33F?style=flat-square&logo=spring&logoColor=white)
![MySQL](https://img.shields.io/badge/MySQL_8.0-4479A1?style=flat-square&logo=mysql&logoColor=white)
![Python](https://img.shields.io/badge/Python_3.12-3776AB?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-1C3C3C?style=flat-square&logo=langchain&logoColor=white)
![Docker](https://img.shields.io/badge/Docker_Compose-2496ED?style=flat-square&logo=docker&logoColor=white)

![첫 화면: 왼쪽은 김프 현황표와 차트, 오른쪽은 AI와 대화하는 곳](infra/docs/screenshots/01_home.jpg)

> 이 서비스가 보여 주는 숫자는 공개 시세로 계산한 참고 정보입니다. 투자나 송금에 대한 조언을 대신하지 않습니다.

<br/>

## 한눈에 보기

**무엇을 하나요**  
"내일 오후 2시부터 5시 사이에 300만원을 바이낸스로 옮기려는데 김프 2% 이하인 코인 찾아줘"라고 물으면, 실시간 김프와 입출금 상태, 투자 경보를 확인해 후보 코인과 예상 차액을 알려 주고 계획으로 저장합니다.

**어떻게 동작하나요**  
화면은 Spring Boot 백엔드만 부릅니다. 백엔드가 로그인, 계획 저장, 동시성 제어를 맡고, AI 대화는 LangGraph Agent가 Tool을 골라 실행해 답합니다.

**무엇을 신경 썼나요**  
오래 걸리는 AI 호출이 짧은 요청을 막지 않게 하는 것, 같은 질문이나 같은 계획 수정이 겹쳐도 결과가 꼬이지 않게 하는 것, AI가 사용자 권한을 직접 다루지 않게 하는 것입니다.

**어디서 이어졌나요**  
김프 원인을 공식 문서로 설명하던 RAG 서비스 [KimpScope](https://github.com/CHOOSLA/kimpscope)의 후속입니다. KimpScope의 문서 검색과 "실시간 값은 색인하지 않는다"는 원칙을 그대로 옮겨 왔습니다.

<br/>

## 핵심 기능

### 1. 말로 하는 송금 계획

방향, 금액, 김프 기준, 시간대를 알아듣고, 빠진 조건은 추측하지 않고 되묻습니다. 출금이 막힌 코인이나 투자 경보가 뜬 코인은 이유와 함께 빼고, 유리한 코인 3개와 예상 차액을 보여 줍니다. 조건에 맞는 코인이 없으면 후보를 넓혀 최대 3번 다시 찾습니다.

| 송금 계획 답변 | 재계획 과정 기록 |
| --- | --- |
| ![추천 코인 카드와 계획으로 저장 버튼](infra/docs/screenshots/07_plan_answer.jpg) | ![재계획 1, 2, 3회차와 상한 도달](infra/docs/screenshots/08_trace_replan.jpg) |

### 2. 분석가처럼 차트와 지표 풀어 주기

"XRP 요즘 몇 시에 제일 많이 움직여?", "BTC 김프 지금 평소보다 높은 편이야?"처럼 물으면 시간대별 변동성, 김프 추이, RSI와 볼린저 밴드 같은 기술 지표 Tool을 골라 계산하고 쉬운 말과 그래프로 답합니다.

| 시간대별 변동성 | 김프 추이 |
| --- | --- |
| ![변동성 분석 답변과 24시간 막대그래프](infra/docs/screenshots/02_analysis_volatility.jpg) | ![김프 추이 분석 답변](infra/docs/screenshots/03_analysis_premium.jpg) |

### 3. 공식 문서를 근거로 답하기 (RAG)

트래블룰이나 해외송금 한도처럼 시세표만으로는 알 수 없는 내용은 정부 보도자료와 거래소 문서에서 찾아 `[3]` 같은 근거 번호와 함께 답합니다. 지금 시세는 문서에서 가져오지 않고 항상 거래소 API에서 조회합니다.

| 문서 기반 답변 | 근거 문서 카드 |
| --- | --- |
| ![트래블룰 설명과 인용 번호](infra/docs/screenshots/04_docs_answer.jpg) | ![출처, 수집일, 관련 문단](infra/docs/screenshots/05_docs_sources.jpg) |

### 그 밖의 기능

- **계획 관리**: 추천을 계획으로 저장하고 검색, 수정, 삭제, 캘린더 등록을 합니다. 같은 날 시간이 겹치는 계획은 저장하면서 바로 알려 줍니다.
- **실행 로그**: AI가 거친 단계와 호출한 Tool이 모두 기록되고, 로깅 Agent가 같은 Tool 반복 호출이나 재계획 상한 도달 같은 이상 징후를 점검합니다.

<br/>

## 구조

```mermaid
flowchart TB
  FE["frontend :5500<br/>HTML · CSS · JS"]
  subgraph backend["backend :8080 · Spring Boot"]
    direction LR
    GW["대화 입구<br/>중복 키 · 동시 4건 제한"]
    SAI["Spring AI Agent<br/>/api/v1/ai"]
    PLAN["PlanService<br/>계획 저장 · version 비교"]
  end
  AI["ai :8000 · FastAPI<br/>LangGraph Agent · Tool · RAG"]
  DB[("MySQL 8.0<br/>계획 · 대화 기록")]
  EX["빗썸 · 바이낸스 · 환율 API"]
  FE -->|"모든 요청 (JWT)"| GW
  GW -->|"기존 경로 /api/v1/chat"| AI
  GW -->|"새 경로"| SAI
  SAI -->|"ToolContext로 검증한 권한만"| PLAN
  PLAN --> DB
  SAI --> DB
  AI --> EX
  SAI --> EX
```

| 폴더 | 역할 | 기술 |
| --- | --- | --- |
| [`frontend/`](frontend/README.md) | 시세표, 차트, 채팅창, 계획 관리 화면 | HTML, CSS, JavaScript |
| [`backend/`](backend/README.md) | 로그인, 계획 저장, AI 요청 입구와 동시성 제어, Spring AI 경로 | Java 21, Spring Boot 4.1, Spring AI 2.0, MyBatis, MySQL |
| [`ai/`](ai/README.md) | 질문 이해, Tool 실행, 재계획, 로깅 Agent, 공식 문서 RAG | Python 3.12, FastAPI, LangGraph |
| [`infra/`](infra/README.md) | 전체 설명서, Docker Compose, 동시성과 시나리오 점검 스크립트 | Docker Compose, PowerShell, Python |

<br/>

## 설계하며 고민한 것

### 1. 오래 걸리는 AI 호출과 짧은 요청을 나누고, 겹치는 요청은 입구에서 막기

AI 응답은 수 초에서 수십 초가 걸립니다. 그동안 같은 질문을 다시 보내거나 두 탭에서 같은 계획을 고치는 일이 생길 수 있어서, Agent는 FastAPI에 두고 화면 요청과 계획 저장은 Spring Boot가 먼저 받게 했습니다. 동시성 제어는 이 입구 한곳에 모았습니다.

| 겹치는 상황 | 막는 방법 | 응답 |
| --- | --- | --- |
| 같은 질문을 두 번 전송 | 질문마다 `Idempotency-Key`를 붙여 같은 키는 LLM을 한 번만 실행 | 저장된 결과를 돌려줌 |
| 같은 세션에서 앞 질문이 진행 중 | 세션 단위 단일 실행 | `409` |
| 두 탭에서 같은 계획 수정 | 계획마다 `version`을 두는 낙관적 잠금 | 먼저 온 수정 `200`, 나중 수정 `409` |
| 질문이 한꺼번에 몰림 | AI 호출 동시 4건 제한, 3초 대기 | `503` + `Retry-After` |

### 2. 나눴던 AI 서버를 Spring 백엔드 안으로 옮기기

서버를 둘로 나눈 채 운영 관점으로 다시 보니 두 가지 문제가 남았습니다. Spring Boot가 넘긴 JWT를 Python 서버가 받아 계획 저장을 위해 다시 Spring Boot를 부르는 왕복이 있었고, 대화 기록이 Python 메모리에만 있어 재기동하면 사라졌습니다. Java 21 가상 스레드와 기존 동시 호출 제한을 함께 쓰면 한 서버 안에서도 AI 호출의 자원 점유를 제어할 수 있다고 보고, 기존 경로는 그대로 둔 채 Spring AI 경로를 함께 만들었습니다.

| | 이전 (`/api/v1/chat`) | 이후 (`/api/v1/ai/**`) |
| --- | --- | --- |
| 계획&nbsp;저장 | FastAPI가 JWT를 들고 Spring 저장 API를 다시 호출 | Spring AI Tool이 `PlanService`를 직접 호출 |
| 사용자&nbsp;권한 | 요청과 함께 AI 서버로 전달 | 서버가 검증한 권한만 `ToolContext`로 전달해, AI가 사용자 번호를 직접 다루지 않음 |
| 대화&nbsp;기록 | Python 메모리 | MySQL에 사용자별로 저장, 재기동 뒤에도 유지 |
| 보호&nbsp;장치 | 입구의 중복 키, 동시 호출 제한 | 같은 장치를 새 경로에도 그대로 적용 |

1차 구현 뒤 점검에서 시세 캐시가 `synchronized` 블록 안에서 외부 HTTP를 호출해 가상 스레드가 묶일(Pinning) 위험을 확인하고 `ReentrantLock`으로 바꿨습니다.

<br/>

## 검증

| 점검 | 내용 | 결과 |
| --- | --- | --- |
| `infra/scripts/concurrency_check.py` | 동시 전송, 같은 키 중복, 겹치는 계획 동시 저장, 같은 version 두 번 수정 | 4/4 통과 (2026-11-20) |
| `infra/scripts/scenario_check.py` | 대표 요청, 되묻기, 후속 변경, 저장, 분석, 로그, 문서 경로 | 32/33 통과, 실패 1건은 규칙 보완 (2026-11-20) |
| Spring AI 단위 테스트 | `SpringAiMigrationTest` 6건, `JWTUtilTest` 3건 | 9/9 통과, 빌드 성공 (2026-12-01) |
| 장애 응답 | AI 서버를 끈 상태에서 대화 요청 | Spring이 `503`과 안내 문장만 반환 |

모두 로컬 PC에서 실행한 결과입니다. 자세한 기록은 [`infra/docs/TECHNICAL.md`](infra/docs/TECHNICAL.md)에 있습니다.

<br/>

## 실행하기

OpenAI 호환 API 키가 필요합니다. 개발할 때는 SSAFY GMS 프록시를 썼습니다.

```bash
git clone https://github.com/CHOOSLA/kimp-planner.git
cd kimp-planner/infra
cp .env.example .env      # OPENAI_API_KEY, OPENAI_BASE_URL 입력
docker compose up --build
```

| 주소 | 화면 |
| --- | --- |
| http://localhost:5500 | 서비스 화면 (데모 계정 `user@ssafy.com` / `1234`) |
| http://localhost:8080/swagger-ui/index.html | Spring Boot API 문서 |
| http://localhost:8000/docs | FastAPI AI 서버 API 문서 |

Docker 없이 PowerShell이나 VS Code로 실행하는 방법은 [`infra/README.md`](infra/README.md#7-내-컴퓨터에서-직접-켜-보기-따라-하기)에 있습니다. 처음 켜면 공식 문서를 색인하는 데 1분쯤 걸립니다.

<br/>

## 만든 사람

추창우 ([@CHOOSLA](https://github.com/CHOOSLA)) 개인 프로젝트입니다. SSAFY AI 코어 프로젝트로 시작해 Spring AI 이식까지 이어 갔습니다. 서버 구조와 보호 장치의 채택, 검증은 직접 정했고 구현 코드는 AI 코딩 도구로 작성했습니다.
