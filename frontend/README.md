# 김프 송금 플래너 — Frontend (화면)

> **한 줄 요약**: 사용자가 눈으로 보고 버튼을 누르는 **웹 화면** 저장소입니다.  
> 복잡한 외부 라이브러리 없이 **순수 HTML · CSS · JavaScript**와 직접 그린 **SVG 차트**로 만들었습니다.

![메인 화면: 김프 현황표, SVG 차트, AI 대화창](docs/screenshots/01_home.jpg)

---

## 1. 이 저장소는 무슨 일을 하나요?

식당으로 치면 **손님이 앉는 테이블과 메뉴판**입니다.  
사용자가 보는 화면을 3개의 탭으로 나누어 보여 주고, 버튼을 누르면 모든 요청을 **`backend` (Spring Boot :8080)** 로 보냅니다.

| 탭 이름 | 화면에서 할 수 있는 일 |
| --- | --- |
| **시세 · 대화** | 왼쪽에서 실시간 김프 현황표와 가격·김프·RSI 차트를 보고, 오른쪽에서 AI와 대화하며 송금 계획을 추천받습니다. |
| **계획 관리** | 저장한 송금 계획을 코인/방향/키워드로 검색하고, 추가·수정·삭제하거나 캘린더에 등록합니다. |
| **실행 로그** | AI가 어떤 도구를 몇 초 동안 불렀는지, 로깅 Agent가 이상 징후를 찾았는지 투명하게 확인합니다. |

| AI 송금 계획 추천 카드 | 계획 관리 & 캘린더 등록 |
| --- | --- |
| ![송금 계획 추천](docs/screenshots/07_plan_answer.jpg) | ![계획 관리](docs/screenshots/10_plans_calendar.jpg) |

---

## 2. 화면 배치 구조도

```text
+-------------------------------------------------------------------------+
| [김프 송금 플래너]   [시세·대화] [계획 관리] [실행 로그]    [로그인/가입] |
+------------------------------------+------------------------------------+
|  왼쪽 패널 (실시간 시세 & 차트)     |  오른쪽 패널 (AI 대화창)            |
|  ┌──────────────────────────────┐  |  세션 ID: ...           [새 대화]  |
|  │ 김프 현황표 (코인 클릭 가능)   │  |  ┌──────────────────────────────┐  |
|  │ XRP | BTC | ETH | SOL ...    │  |  │ AI 답변 + 추천 코인 카드     │  |
|  └──────────────────────────────┘  |  │   [계획으로 저장] 버튼        │  |
|  ┌──────────────────────────────┐  |  │   ▶ 실행 과정 (접기/펼치기)  │  |
|  │ SVG 차트 (1시간 / 24시간 / 7일)│  |  └──────────────────────────────┘  |
|  │ 1) 가격 + 볼린저 밴드         │  |  ┌───────────────────────┬──────┐  |
|  │ 2) 김프(%) 추이               │  |  │ 질문을 입력하세요...   │보내기│  |
|  │ 3) RSI 지표                   │  |  └───────────────────────┴──────┘  |
|  └──────────────────────────────┘  |                                    |
+------------------------------------+------------------------------------+
```

---

## 3. 버튼 하나 누르면 어떻게 움직이나요? (동작 흐름)

화면은 **절대 AI 서버나 데이터베이스에 직접 접속하지 않고**, 오직 `backend` 게이트웨이만 부릅니다.  
또한 로그인 후 받은 출입증(**Access Token**)이 만료되어 `401` 에러가 나면, 화면이 알아서 **Refresh Token**으로 새 출입증을 받아 다시 요청합니다.

```mermaid
flowchart LR
  Click["사용자 클릭 / 질문 입력<br/>(index.html)"] --> App["화면 로직<br/>(app.js)"]
  Cfg["서버 주소 설정<br/>(config.js)"] -. "API 주소 읽기" .-> App
  App -->|"fetch + Authorization: Bearer JWT"| BE["백엔드 서버<br/>(backend :8080/api/v1)"]
  BE -->|"JSON 응답"| App
  BE -->|"401 토큰 만료"| Refresh["자동 토큰 갱신<br/>(POST /auth/refresh)"]
  Refresh -->|"새 JWT 발급 후 재시도"| BE
  App -->|"시세/캔들 데이터 전달"| Chart["SVG 차트 그리기<br/>(charts.js)"]
  Chart --> DOM["브라우저 화면 갱신"]
```

---

## 4. 폴더 및 파일 구조

파일이 딱 핵심 5개라서 처음 코드를 열어 봐도 금방 파악할 수 있습니다.

```text
frontend/
├── index.html          # 전체 웹페이지 뼈대 (3개 탭 + 로그인/회원가입 모달)
├── style.css           # 화면 디자인, 카드, 표, 반응형 레이아웃
├── config.js           # 백엔드 API 주소 설정 파일 (배포 시 여기만 수정)
├── charts.js           # 가격·볼린저밴드·김프·RSI·변동성 막대그래프를 그리는 SVG 엔진
├── app.js              # 로그인(JWT 자동 갱신), 채팅, 계획 CRUD, 로그 조회 등 모든 동작
├── Dockerfile          # Nginx 로 정적 화면을 띄우는 컨테이너 설정
└── docs/screenshots/   # README 용 대표 화면 캡처
```

---

## 5. 직접 실행해 보기

> 화면만 켜면 시세/대화가 동작하지 않습니다. 먼저 `backend`(:8080)와 `ai`(:8000) 서버를 켜 두세요!

### 방법 1: 파이썬 기본 웹서버로 10초 만에 켜기

```bash
python -m http.server 5500
```

브라우저에서 **http://localhost:5500** 으로 접속합니다.  
데모 계정은 로그인 팝업의 **일반 사용자(`user@ssafy.com` / `1234`)** 버튼을 누르면 바로 채워집니다.

### 방법 2: 백엔드 주소 바꾸기

백엔드가 다른 주소(예: 배포 서버)에 있다면 [config.js](config.js) 한 줄만 바꾸면 됩니다.

```javascript
window.KIMP_CONFIG = {
  API_BASE_URL: "http://localhost:8080/api/v1",
};
```

### 방법 3: Docker로 실행하기

```bash
docker build -t kimplanner-frontend .
docker run -p 5500:80 kimplanner-frontend
```

---

## 6. 함께 동작하는 다른 저장소 (`kimplanner_10`)

- **Frontend** (현재 저장소): [kimplanner_10/frontend](https://lab.ssafy.com/s16/a11/project/finalproject/kimplanner_10/frontend)
- **Backend** (Spring Boot API · DB · JWT): [kimplanner_10/backend](https://lab.ssafy.com/s16/a11/project/finalproject/kimplanner_10/backend)
- **AI Server** (FastAPI · LangGraph): [kimplanner_10/ai](https://lab.ssafy.com/s16/a11/project/finalproject/kimplanner_10/ai)
- **Infra & Docs** (전체 문서 · 통합 실행): [kimplanner_10/infra](https://lab.ssafy.com/s16/a11/project/finalproject/kimplanner_10/infra)
