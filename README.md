# 김프 송금 플래너 (Kimp Planner)

빗썸과 바이낸스 사이에서 코인을 옮길 때 김프와 입출금 상태, 투자 경보를 따져 송금할 코인과 시간을 계획하는 LangGraph Agent 서비스입니다.
[KimpScope](https://github.com/CHOOSLA/kimpscope)의 후속 프로젝트로, KimpScope의 공식 문서 검색(RAG)을 옮겨 왔습니다.

![첫 화면](infra/docs/screenshots/01_home.jpg)

## 폴더 구성

| 폴더 | 내용 |
|---|---|
| [`infra/`](infra/README.md) | 전체 설명서, docker-compose, 점검 스크립트(동시성, 시나리오, 체크리스트) |
| [`backend/`](backend/README.md) | Spring Boot 4, 계획 저장과 대화 입구, 동시성 제어, Spring AI 경로(`/api/v1/ai/**`) |
| [`ai/`](ai/README.md) | FastAPI + LangGraph Agent, Tool, 로깅 Agent, 공식 문서 RAG |
| [`frontend/`](frontend/README.md) | HTML, CSS, JavaScript 화면 |

처음 보신다면 [`infra/README.md`](infra/README.md)부터 읽어 주세요.

SSAFY AI 코어 프로젝트에서 만든 네 개의 저장소를 커밋 이력 그대로 한 저장소로 합쳤습니다.
