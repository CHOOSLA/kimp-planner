# 김프 송금 플래너 — Backend

Spring Boot 4.1 · Java 21 · MyBatis · MySQL 8.0 · Spring Security(JWT) 기반 서비스 백엔드 저장소입니다.  
회원/인증, 송금 계획 CRUD(겹침 판단 · 낙관적 잠금), AI 서버 게이트웨이(세션 단일 실행 · Idempotency-Key · 동시성 제어)를 담당합니다.

## 로컬 실행

1. MySQL 8.0에 `kimp_planner` 데이터베이스를 준비합니다.
2. 필요 시 [.env.example](.env.example)을 참고해 환경변수(`DB_URL`, `DB_USER`, `DB_PASSWORD`, `JWT_SECRET`, `AI_SERVER_URL`)를 지정합니다.
3. 서버를 실행합니다.

```bash
# Windows
.\mvnw.cmd spring-boot:run

# macOS / Linux
./mvnw spring-boot:run
```

- Swagger UI: `http://localhost:8080/swagger-ui/index.html`

## 테스트

```bash
# Windows
.\mvnw.cmd test

# macOS / Linux
./mvnw test
```

## 관련 저장소 (`kimplanner_10`)

- `frontend` — 화면
- `backend` — Spring Boot API · 인증 · 계획 저장소 · AI 게이트웨이 (현재 저장소)
- `ai` — FastAPI · LangGraph Agent · RAG · 로깅 Agent
- `infra` — 전체 문서 · 로컬 통합 실행(`run.ps1`) · `docker-compose.yml` · E2E 검증
