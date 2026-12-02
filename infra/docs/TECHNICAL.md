# 기술 문서

README 가 "무엇을 하는지"라면, 이 문서는 "어떻게 만들었고 어떻게 확인했는지"입니다.

## 1. 구성

```
화면 (frontend, :5500) ── 모든 요청은 Spring 으로
   ▼
서비스 백엔드 (api-server, Spring Boot 4.1 :8080)
   ├─ 계획 저장소 (SQLite 원본, MyBatis)        겹침 판단 · 낙관적 잠금
   ├─ 대화 게이트웨이 → AI 서버                  세션 단일 실행 · Idempotency-Key · 동시 실행 수 제한
   └─ 시세 · 캘린더 · 실행 로그 조회 → AI 서버
   ▼
AI 서버 (ai-server, FastAPI :8000)
   ├─ 메인 Agent (LangGraph)  analyze → plan → execute → judge ─(재계획 ≤3)→ plan … → respond
   ├─ Tool 8종 (아래 표)
   ├─ EventBus ── 로깅 Agent (수집 · 저장은 LLM 없이, 판정은 규칙, 경고 실행만 LLM 진단)
   ├─ 공식 문서 RAG (SQLite 원문 보관 + Chroma 색인, 기동 뒤 백그라운드)
   └─ /api/plans → Spring 계획 API 를 같은 형식으로 호출 (FastAPI 문서에서 대화 · 계획 · 로그를 한곳에서 확인)
```

![FastAPI 문서](screenshots/14_fastapi_docs.jpg)
![Spring Swagger](screenshots/15_spring_swagger.jpg)

## 2. Tool

| 이름 | 종류 | 언제 부르나 | 실패 코드 |
| --- | --- | --- | --- |
| `get_premium_candidates` | 외부 API | 후보 코인과 김프 (빗썸 원화 · 바이낸스 USDT(실패 시 OKX) · 기준환율) | BAD_ARGUMENT · NOT_LISTED · NO_DATA · NO_FX · UPSTREAM_ERROR |
| `get_transfer_status` | 외부 API | 빗썸 네트워크별 입출금 가능 여부 · 투자 경보 | BAD_ARGUMENT · NO_STATUS · UPSTREAM_ERROR |
| `search_exchange_notices` | 외부 API | 빗썸 최근 공지에서 코인 · 키워드 | BAD_ARGUMENT · NO_RESULT · UPSTREAM_ERROR |
| `analyze_volatility` | 외부 API(캔들) + 계산 | 시간대별 변동폭, 가장 출렁/잠잠한 연속 시간대, 하루 변동성, ATR | BAD_ARGUMENT · NOT_LISTED · NO_DATA |
| `analyze_premium_trend` | 외부 API(캔들) + 계산 | 캔들로 다시 계산한 김프의 평균 · 표준편차 · z · 백분위 · 시간대별 평균 | 위와 같음 |
| `technical_indicators` | 외부 API(캔들) + 계산 | RSI · 볼린저 · 이동평균 교차 · 거래량 급증 | 위와 같음 |
| `search_official_docs` | 로컬 서버 | 배경 지식 · 규정 (공식 문서 색인 검색) | BAD_ARGUMENT · NO_INDEX · NO_RESULT · UPSTREAM_ERROR |
| `get_free_busy` · `create_calendar_event` | 로컬 서버 | 그 날 일정 조회 · 계획을 캘린더에 등록(plan_id 만 받음) | BAD_ARGUMENT · NOT_FOUND · UPSTREAM_ERROR |

- 모든 Tool 은 `{"ok": true, "data": …}` 또는 `{"ok": false, "error": {code, message}}` 로만 답하고 예외를 밖으로 던지지 않습니다 (`tool_base.py`).
- 등록: `tools.TOOLS` 에 `Tool(name, kind, description, parameters, func)` 를 넣으면 Agent 의 `catalog()` 에 나타납니다. 설명에는 기능이 아니라 "언제 부르는지"를 씁니다.
- 분석 Tool 의 설정값(기간 · RSI · 볼린저 · 이동평균)은 화면의 지표 설정에서 오고, Agent 는 고정 인자로 넘깁니다 (`agent.analyst_args`).

## 3. 메인 Agent

| 단계 | 하는 일 | LLM |
| --- | --- | --- |
| analyze | 의도(plan · fact · analysis · docs · save · calendar · chat)와 조건 추출, Tool 선택. 방향 없는 계획 · 계획 없는 저장은 되묻기 | 사용 (구조화 출력) |
| plan | Tool · 순서 · 인자 결정. 재계획이면 이미 본 코인을 빼고 거래대금 순위로 넓힘(10→10→20→40). 날짜 · 시간대가 있으면 일정 조회를 더함 | 없음 |
| execute | 앞 Tool 의 심볼을 다음 Tool 입력으로. 이미 받은 상태 · 일정은 다시 부르지 않음. 한 코인 실패는 사유만 남기고 계속 | 없음 |
| judge | 방향별 김프 기준 · 입출금 · 경보 · 일정 겹침으로 판단. ±10% 넘는 김프는 이름만 같은 다른 코인일 수 있어 보류. 충족 0 이면 재계획(키 오류 · 외부 장애 · 시간대 막힘은 재계획하지 않음) | 없음 |
| respond | 판단 결과만 근거로 답함. 수수료는 "이 금액보다 작아야 이득"으로 역산. 문서 근거는 [n] 인용 검사. 실패하면 규칙 문장으로 대신 | 사용 |

대화 맥락(`memory.py`): 확정 조건 · 직전 추천 · 마지막 저장 계획 번호 · 최근 3턴 요약만 보관. 사실 조회 · 분석에서 지목한 코인은 다음 계획의 후보를 좁히지 않도록 조건에 남기지 않습니다. Tool 원본 응답은 보관하지 않습니다.

## 4. 로깅 Agent 와 이상 징후 판정 (F3012 ~ F3014, F3020)

- 이벤트: `session.start/end`, `step.enter/exit`, `plan`, `tool.call/result(소요 ms)`, `decision(intent · judge · replan · stop · clarify · save · prior_verdict · error, 이유 포함)`. payload 는 dict 하나로 넘깁니다.
- 로깅 Agent 는 받는 즉시 SQLite(WAL)에 그대로 덧붙입니다. 수정 API 는 없습니다 (FastAPI · Spring 모두 PUT → 405).
- `session.end` 를 받으면 그 실행의 기록으로 규칙 4개(계획 불일치 · 반복 호출 · 과다 재계획 · Tool 실패 연속)를 셉니다. 기록이 없으면 '판정 불가'. 경고가 난 실행에만 별도 스레드에서 LLM 진단을 붙이고 판정과 다른 칸에 저장합니다. 메인 Agent 는 응답의 `verdict` 와 다음 실행의 `prior_verdict` 이벤트로 참조합니다.

## 5. 공식 문서 RAG (F3022) — 2회차 KimpScope 규칙을 그대로

- 허용 목록 7건(+ 서비스 자체 설명 1건)만 받습니다. 재귀 수집 없음, 요청 사이 1초, 백오프. 보도자료의 담당자 연락처는 지우고 저장합니다.
- 800자 조각으로 나눠 `text-embedding-3-small` 로 Chroma 에 넣습니다. 본문 지문이 같으면 다시 넣지 않습니다.
- 검색 점수 = 의미 유사도 + 0.2 × 핵심어 일치율. 긴 보도자료는 "트래블룰이 뭐야" 같은 짧은 질문과 의미 벡터만으로는 0.20 (잡음 바닥과 같음)이라, 핵심어 가산으로 0.33 이 되어 1위로 올라옵니다. 기준 0.28 미만은 NO_RESULT. 문서마다 가장 가까운 조각 하나만 근거로 씁니다.
- **지금 값은 색인하지 않습니다.** 색인하는 순간 지난 값이 되기 때문입니다. 지금 가격 질문은 시세 Tool 로만 답하고, 문서 속 숫자는 작성 시점 값이라고 밝힙니다. 답의 [n] 이 근거 범위를 벗어나면 그 답은 내보내지 않습니다.

## 6. 동시성

| 문제 | 처리 | 위치 |
| --- | --- | --- |
| 한 대화에서 앞 질문이 끝나기 전 다음 질문 → 조건 덮어쓰기 | 세션별 단일 실행, 409 SESSION_BUSY (AI 서버에도 세션 잠금) | `AiGatewayService`, `memory.lock_for` |
| 두 번 클릭 · 재전송으로 같은 질문 두 번 실행 | Idempotency-Key: 처리 중이면 앞 실행을 기다리고, 끝났으면 저장된 응답 반환 | `IdempotencyCache` |
| 요청 폭주로 LLM · 외부 API 한도 초과 | AI 서버로 동시 4건, 자리 없으면 3초 뒤 503 + Retry-After | `AiGatewayService` |
| LLM 대기 중 스레드 고갈 | 가상 스레드, 연결 2초 · 응답 120초 | `application.properties` |
| 같은 시세 · 캔들을 여러 요청이 동시에 조회 | 키마다 잠금(single-flight) 캐시 | `tools._cached` |
| 겹치는 계획 동시 저장 → 둘 다 '겹침 없음' | SQLite IMMEDIATE 트랜잭션 안에서 삽입 → 겹침 조회 | `PlanService.create` |
| 두 탭에서 같은 계획 수정 (lost update) | version 낙관적 잠금, 409 PLAN_CONFLICT + 최신값 | `PlanDao.xml` |
| 같은 계획을 캘린더에 두 번 · 동시에 등록 | 로컬 plan_id UNIQUE, 구글은 plan_id 로 만든 고정 이벤트 id | `calendar_tools` |
| 로그 저장 실패가 대화를 막음 | EventBus 가 구독자 예외를 삼킴, WAL | `events.py`, `store.py` |

## 7. 검증

세 서버를 띄운 뒤 실행합니다. 대화가 들어가는 항목은 GMS 사용량이 조금 듭니다.

| 스크립트 | 내용 | 마지막 정상 실행 결과 |
| --- | --- | --- |
| `cd ai-server; python -m app.tools` | Tool 정상 · 실패 응답 | 정의한 형식 |
| `scripts/concurrency_check.py` | 위 표의 세션 단일 실행 · 중복 전송 · 겹침 동시 저장 · 낙관적 잠금 | 4/4 (11-20 17:5x) |
| `scripts/scenario_check.py` | 대표 요청 5종 + 되묻기 · 후속 변경 · 저장 · 분석 · 로그 · 문서 경로 | 32/33 (11-20 17:55). 실패 1건은 '상한 도달' 시나리오에서 빗썸 AI(Gensyn)와 바이낸스 AI(Sleepless AI)가 같은 심볼이라 김프 15% 로 '충족'된 것 → ±10% 보류 규칙을 넣어 고침. 재실행은 GMS 키 갱신 뒤 |
| `scripts/checklist.py` | 셀프 체크리스트 32항목을 통과 · 실패 · 미확인 · 해당없음으로 | 통과 25 · 실패 2 · 미확인 3 · 해당없음 2 (11-20 17:54) → [RESULTS.md](checklist/RESULTS.md) |

체크리스트에서 남은 것

- 실패 26: 각 API 의 공식 호출 한도 · 약관 원문 정리 (출처와 호출 간격은 README 에 있음)
- 실패 27: 제출 산출물 문서 (요구사항 정의서 · Agent 설계 문서 · Tool 정의서 · API 명세서). 이 문서가 설계 · Tool · API 의 바탕이 됨
- 미확인 20 · 22: 스크립트가 화면을 볼 수 없어 미확인으로 남김. 화면 근거는 README 의 스크린샷 (계획 수정 · 겹침: `12_plan_overlap.jpg`, 처리 중: `06_processing.jpg`, 재계획 표시: `08_trace_replan.jpg`)
- 미확인 21: 브라우저 네트워크 탭 캡처
- 해당없음 29 · 30: F3021 (Planner · Worker 분리) 은 선택하지 않음

## 8. 알려진 한계

- 수수료 · 전송 시간 · 바이낸스 입출금 상태는 공개 API 로 알 수 없어 판단에 넣지 않고 밝힙니다.
- 같은 심볼이 거래소마다 다른 코인일 수 있습니다. 확실히 가를 정보가 없어 ±10% 이상 김프는 보류합니다(정상 코인이 입출금 중단으로 크게 벌어진 경우도 함께 보류됨).
- 빗썸 4시간 · 일 캔들은 한국 시각, 바이낸스는 UTC 기준이라 김프 재계산에는 1분 · 30분 · 1시간 캔들만 씁니다(최대 약 8일).
- Windows 에서 `uvicorn --reload` 서버를 포트 기준으로 강제 종료하면 자식 프로세스가 포트를 쥔 채 남을 수 있습니다. 서버 창을 닫거나 Ctrl+C 로 끄세요.
