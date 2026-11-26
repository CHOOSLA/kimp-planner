# 김프 송금 플래너 — Backend (서비스 백엔드)

> **한 줄 요약**: **로그인(JWT 보안) · 송금 계획 저장(MySQL) · AI 요청 교통정리**를 맡는 Spring Boot 4.1 서버입니다.

![Spring Boot Swagger API 문서](docs/screenshots/15_spring_swagger.jpg)

---

## 1. 이 저장소는 무슨 일을 하나요?

식당으로 치면 **홀 매니저이자 예약 장부 관리자**입니다.  
손님(`frontend`)이 보내는 모든 요청을 가장 먼저 받아서 아래 3가지 일을 책임집니다.

1. **문지기 역할 (JWT 보안)**: 로그인한 회원인지 출입증(JWT)을 검사하고, 비밀번호는 BCrypt로 안전하게 암호화해 저장합니다.
2. **예약 장부 관리 (MySQL + MyBatis)**: 송금 계획을 저장·검색·수정·삭제합니다. 같은 날 시간이 겹치면 바로 알려 주고, 두 창에서 동시에 수정해도 내용이 날아가지 않게 막습니다(**낙관적 잠금**).
3. **AI 주방 교통정리 (AI 게이트웨이)**: AI 서버가 바쁠 때 요청이 한꺼번에 몰리지 않도록 최대 동시 실행 수(4건)를 조절하고, 버튼을 두 번 눌러도 같은 질문이 두 번 실행되지 않게 막습니다(**Idempotency-Key**).

![시간 겹침 알림: 같은 날 겹치는 계획을 수정/저장하면 바로 안내](docs/screenshots/12_plan_overlap.jpg)

---

## 2. 요청이 서버 안을 통과하는 구조 (아키텍처 다이어그램)

모든 `/api/**` 요청은 먼저 **보안 필터 3겹**을 통과한 뒤 담당 컨트롤러로 들어갑니다.

```mermaid
flowchart LR
  FE["화면<br/>(frontend :5500)"] --> F1["1. 예외 처리 필터<br/>(SecurityExceptionHandlingFilter)"]
  F1 --> F2["2. 출입증 검사 필터<br/>(JWTVerificationFilter)"]
  F2 --> F3["3. 로그인 처리 필터<br/>(JWTAuthenticationFilter)"]

  F3 --> C1["회원 · 인증 API<br/>(/auth, /members)"]
  F3 --> C2["송금 계획 API<br/>(/plans)"]
  F3 --> C3["AI 게이트웨이 API<br/>(/chat, /market, /logs, /calendar)"]

  C1 --> DB[("MySQL 8.0<br/>member · plans")]
  C2 --> DB
  C3 -->|"가상 스레드 · 동시 4건 제한<br/>Idempotency-Key · 세션 잠금"| AI["AI 서버<br/>(ai :8000)"]
```

### JWT 출입증 발급과 갱신 흐름 (Refresh Token Rotation)

```mermaid
sequenceDiagram
  autonumber
  actor U as 사용자 (frontend)
  participant BE as 백엔드 (Spring Security)
  participant DB as MySQL (member)

  U->>BE: POST /api/v1/auth/login (이메일, 비밀번호)
  BE->>DB: 비밀번호 확인 후 Refresh 토큰 저장
  BE-->>U: Access 토큰(30분) + Refresh 토큰(7일) 발급

  U->>BE: GET /api/v1/plans (Authorization: Bearer Access토큰)
  BE-->>U: 내 송금 계획 목록 응답

  Note over U,BE: 30분 뒤 Access 토큰이 만료되면?
  U->>BE: POST /api/v1/auth/refresh (Refresh-Token 헤더)
  BE->>DB: DB 저장값과 일치 확인 → 새 Refresh 토큰으로 교체
  BE-->>U: 새 Access + 새 Refresh 토큰 발급
```

---

## 3. 데이터베이스 테이블 구조 (ER 다이어그램)

```mermaid
erDiagram
  MEMBER ||--o{ PLANS : "1 : N"

  MEMBER {
    int mno PK "회원 번호"
    varchar name "이름"
    varchar email UK "이메일"
    varchar password "암호화 비밀번호"
    varchar role "USER / ADMIN"
    varchar refresh "Refresh 토큰"
    varchar created_at "가입 시각"
  }

  PLANS {
    bigint id PK "계획 번호"
    int mno FK "회원 번호"
    varchar title "제목"
    varchar symbol "코인 심볼"
    varchar direction "to_foreign / to_domestic"
    bigint amount_krw "금액 (원)"
    varchar plan_date "날짜 (YYYY-MM-DD)"
    varchar start_time "시작 (HH:MM)"
    varchar end_time "종료 (HH:MM)"
    double premium_pct "김프 (%)"
    varchar memo "메모"
    int version "낙관적 잠금 버전"
    varchar created_at "생성 시각"
    varchar updated_at "수정 시각"
  }
```

---

## 4. 주요 API 한눈에 보기 (`/api/v1`)

| 구분 | 메서드 & 경로 | 인증 필요 | 하는 일 |
| --- | --- | :---: | --- |
| **인증** | `POST /api/v1/auth/login` | 공개 | 이메일·비밀번호 로그인 및 JWT 발급 |
| | `POST /api/v1/auth/refresh` | 공개 | Refresh 토큰으로 새 Access/Refresh 발급 |
| | `POST /api/v1/auth/logout` | 공개 | DB의 Refresh 토큰 폐기 |
| **회원** | `POST /api/v1/public/members` | 공개 | 회원 가입 (BCrypt 암호화) |
| | `GET /api/v1/public/members/check-email` | 공개 | 이메일 중복 확인 |
| | `GET /api/v1/members/me` | JWT | 내 정보 조회 / `GET /api/v1/members` (관리자 전용) |
| **시세** | `GET /api/v1/market`, `/{symbol}/chart` | 공개 | 실시간 김프 현황표 및 코인 차트 조회 |
| **대화** | `POST /api/v1/chat` | JWT | AI Agent 대화 요청 (중복 방지 · 동시성 제어) |
| **계획** | `GET/POST /api/v1/plans`, `GET /search`, `PUT/DELETE /{id}` | JWT | 송금 계획 저장·동적 검색·페이징·수정(낙관적 잠금)·삭제 |
| **캘린더** | `GET /api/v1/calendar/busy`, `POST /events` | JWT | 일정 조회 및 계획을 캘린더에 등록 |
| **로그** | `GET/DELETE /api/v1/logs/{sessionId}`, `GET /verdicts` | JWT | AI 실행 로그 및 이상 징후 판정 조회·삭제 (수정 불가) |
| **상태** | `GET /api/v1/health` | 공개 | 백엔드 및 AI 서버 연결 상태 확인 |

---

## 5. 폴더 및 코드 구조

```text
backend/
├── pom.xml                           # Maven 라이브러리 설정 (Spring Boot 4.1, Java 21, MyBatis, JWT)
├── mvnw / mvnw.cmd                   # Maven 을 따로 설치하지 않아도 실행해 주는 래퍼
├── Dockerfile                        # 컨테이너 빌드 및 실행 설정
├── .env.example                      # 환경변수 예시 (DB, JWT, AI 서버 주소, CORS)
└── src/
    ├── main/
    │   ├── java/com/ssafy/kimpplanner/
    │   │   ├── controller/           # REST API 입구 (Chat, Plan, Market, Log, Calendar, Member)
    │   │   ├── gateway/              # AI 서버 연결, 동시성 제어(세마포어·세션 잠금·Idempotency)
    │   │   ├── jwt/                  # JWT 토큰 생성 및 검증 도구 (JWTUtil)
    │   │   ├── security/             # Spring Security 설정, 필터 3종, 로그인/갱신 컨트롤러
    │   │   ├── model/
    │   │   │   ├── dao/              # MyBatis DB 인터페이스 (MemberDao, PlanDao)
    │   │   │   ├── dto/              # 데이터를 주고받는 상자 객체 (Plan, Member, Page 등)
    │   │   │   └── service/          # 비즈니스 로직 (겹침 검사, 낙관적 잠금, 회원가입)
    │   │   ├── config/               # Swagger, 기본 데모 계정 초기화(DataInitializer)
    │   │   └── exception/            # 공통 에러 응답 처리 (GlobalRestExceptionHandler)
    │   └── resources/
    │       ├── application.properties # 포트, DB, JWT, AI 주소, CORS 설정
    │       ├── schema.sql             # 시작 시 자동으로 테이블을 만들어 주는 SQL
    │       └── mappers/               # MyBatis SQL 쿼리 XML (MemberDao.xml, PlanDao.xml)
    └── test/                          # JWT 단위 테스트 · MyBatis DAO · 보안 통합 테스트
```

---

## 6. 직접 실행하고 테스트해 보기

### 1단계: MySQL 준비
MySQL 8.0에 `kimp_planner` 데이터베이스를 만들어 둡니다. (기본 계정 설정: `ssafy` / `ssafy`, [.env.example](.env.example) 참고)  
서버가 켜지면 `schema.sql`과 `DataInitializer`가 테이블과 데모 계정(`user@ssafy.com` / `1234`, `admin@ssafy.com` / `1234`)을 자동으로 채워 줍니다.

### 2단계: 서버 실행

```powershell
# Windows
.\mvnw.cmd spring-boot:run

# macOS / Linux
./mvnw spring-boot:run
```

켜진 뒤 **http://localhost:8080/swagger-ui/index.html** 에서 모든 API를 직접 눌러 볼 수 있습니다.

### 3단계: 테스트 실행

```powershell
# JWT 단위 테스트만 빠르게 실행 (MySQL 없이도 가능)
.\mvnw.cmd -Dtest=JWTUtilTest test

# 전체 테스트 실행 (MySQL 필요)
.\mvnw.cmd test
```

---

## 7. 함께 동작하는 다른 저장소 (`kimplanner_10`)

- **Frontend**: [kimplanner_10/frontend](https://lab.ssafy.com/s16/a11/project/finalproject/kimplanner_10/frontend)
- **Backend** (현재 저장소): [kimplanner_10/backend](https://lab.ssafy.com/s16/a11/project/finalproject/kimplanner_10/backend)
- **AI Server**: [kimplanner_10/ai](https://lab.ssafy.com/s16/a11/project/finalproject/kimplanner_10/ai)
- **Infra & Docs**: [kimplanner_10/infra](https://lab.ssafy.com/s16/a11/project/finalproject/kimplanner_10/infra)
