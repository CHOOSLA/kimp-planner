# 김프 송금 플래너 — AI Server

FastAPI · LangGraph · ChromaDB 기반 AI Agent 서버 저장소입니다.  
송금 계획 수립(재계획 포함), 시세·변동성·김프 추이·기술 지표 분석 Tool, 공식 문서 RAG, 캘린더 연동, 로깅 Agent 및 이상 징후 판정을 담당합니다.

## 로컬 실행

```powershell
# 1. 가상환경 생성 및 패키지 설치
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt

# 2. 환경변수 파일 생성 후 OPENAI_API_KEY 입력
copy .env.example .env

# 3. 서버 실행
.\.venv\Scripts\python -m uvicorn app.main:app --port 8000 --reload
```

- FastAPI Swagger UI: `http://localhost:8000/docs`

## 구글 캘린더 연동 (선택)

1. Google Cloud 콘솔에서 발급한 OAuth 클라이언트 JSON을 저장소 루트의 `credentials.json`으로 저장합니다.
2. `.\.venv\Scripts\python scripts/google_auth.py`를 실행해 `token.json`을 생성합니다.
3. `.env`에 `CALENDAR_BACKEND=google`을 설정하고 서버를 재시작합니다.

## 관련 저장소 (`kimplanner_10`)

- `frontend` — 화면
- `backend` — Spring Boot API · 인증 · 계획 저장소 · AI 게이트웨이
- `ai` — FastAPI · LangGraph Agent · RAG · 로깅 Agent (현재 저장소)
- `infra` — 전체 문서 · 로컬 통합 실행(`run.ps1`) · `docker-compose.yml` · E2E 검증
