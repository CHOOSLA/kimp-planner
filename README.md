# 김프 송금 플래너 — Frontend

김프 현황표 · SVG 차트 · AI 대화 · 송금 계획 관리 · 실행 로그 화면을 담당하는 프론트엔드 저장소입니다.  
모든 API 요청은 `backend` (Spring Boot `/api/v1`) 게이트웨이로 전달합니다.

## 로컬 실행

```bash
python -m http.server 5500
# http://localhost:5500
```

## API 주소 설정

[config.js](config.js)의 `window.KIMP_CONFIG.API_BASE_URL` 값을 수정해 백엔드 주소를 변경할 수 있습니다 (기본값: `http://localhost:8080/api/v1`).

## 관련 저장소 (`kimplanner_10`)

- `frontend` — 화면 (현재 저장소)
- `backend` — Spring Boot API · 인증 · 계획 저장소 · AI 게이트웨이
- `ai` — FastAPI · LangGraph Agent · RAG · 로깅 Agent
- `infra` — 전체 문서 · 로컬 통합 실행(`run.ps1`) · `docker-compose.yml` · E2E 검증
