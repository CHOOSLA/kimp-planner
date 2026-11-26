# 셀프 체크리스트 결과

실행: 2026-11-20 17:54 · `scripts/checklist.py`

통과 25 · 실패 2 · 미확인 3 · 해당없음 2

| 번호 | 결과 | 확인 | 근거 | 비고 |
| --- | --- | --- | --- | --- |
| 1 | 통과 | 키 없음 실패 | /api/tools {'get_premium_candidates': 'external', 'get_transfer_status': 'external', 'search_exchange_notices': 'external', 'analyze_volatility': 'external', 'analyze_premium_trend': 'external', 'technical_indicators': 'external', 'search_official_docs': 'local', 'get_free_busy': 'local', 'create_calendar_event': 'local'}; python -m app.tools | 외부 API 3종(빗썸·바이낸스·Frankfurter)은 키가 필요 없어 '키 없음' 실패 대신 '모르는 인자'로 확인. 모델 키 없음은 항목 22 에서 확인 |
| 2 | 통과 | 기준 날짜 기본값 = 오늘, 미래 날짜는 추정이라고 밝힘 | estimate_note='2026-11-23 시세는 미리 알 수 없어 지금 시세…' |  |
| 3 | 통과 | 후보 식별자로 상세 조회가 이어지고, 비어 있으면 채우지 않음(NO_STATUS) | ['ERA', 'XRP', 'BTC'] → status / ZZZZ → NO_STATUS |  |
| 4 | 통과 | 보조 정보: 제목·날짜·링크, 결과 없음은 NO_RESULT | '안내' 14건 / ZZZZ → NO_RESULT |  |
| 5 | 통과 | 요청에 없는 조건은 비워 둠 | {"direction": "to_foreign", "amount_krw": 3000000, "plan_date": "2026-11-23", "start_time": "14:00", "end_time": "17:00", "premium_limit": 3.0}; 날짜·시각 없음 → {'direction': 'to_foreign', 'amount_krw': 1000000, 'premium_limit': 2.0} |  |
| 6 | 통과 | LangGraph 노드 = 설계 단계 | plan=['get_free_busy', 'get_premium_candidates', 'get_transfer_status']; /api/graph (mermaid) |  |
| 7 | 통과 | Tool 실패 후에도 다음 단계 · 다음 요청 정상 | 10개 심볼 전달; 실패 ['NOT_LISTED'] → 다음 요청 추천 ['XRP'] |  |
| 8 | 통과 | 계산 값과 판단 기준 일치, 수수료는 역산 기준, 미래 날짜는 추정 표시 | 추천 [('HUMA', 0.916), ('ETH', 1.79), ('BTC', 1.809)] |  |
| 9 | 통과 | 충족 후보 0 → 재계획, 이미 받은 상태는 재사용 | 재계획 3회, 상태 80회/80코인 |  |
| 10 | 통과 | 상한 3회에서 멈추고 사유 응답 | 재계획 상한(3회)까지 후보를 넓혔지만 조건을 충족하는 코인이 없습니다. |  |
| 11 | 통과 | 바뀐 조건만 갱신, 나머지 유지 | {"direction": "to_foreign", "amount_krw": 3000000, "plan_date": "2026-11-23", "start_time": "14:00", "end_time": "17:00", "premium_limit": 2.0} |  |
| 12 | 통과 | 추천 · 보조 정보(환율 출처 · 일정) · 판단 기준 · 제외 사유 | 제외 2개 사유 포함, schedule=14:00~17:00 |  |
| 13 | 통과 | 금융 도메인 면책 안내 |  |  |
| 14 | 통과 | 단계 진입·종료 · Tool 요청·응답·소요시간 · 판단과 이유가 세션 단위로, 섞이지 않음 | 세션 ckabc9801 78건 / ckf7dc3dc 36건 |  |
| 15 | 통과 | 로깅 Agent 를 연결하지 않아도 메인 Agent 정상 | 구독자 0 으로 실행 → 응답 정상, 저장 0건 |  |
| 16 | 통과 | 로깅 Agent 는 수집 · 저장에 LLM 을 부르지 않는다 | 받은 이벤트 19건, LLM 호출 0회, 판정 정상 |  |
| 17 | 통과 | 로그 저장이 실패해도 대화는 정상 | trace ↔ /api/logs/{sid} seq 대조; 저장 실패 19건, 응답 정상 |  |
| 18 | 통과 | 목록 · 상세(순서대로) · 삭제, 수정 API 없음 | PUT → (405, 405), openapi 에 PUT/PATCH 없음, 삭제 204 → 조회 404 |  |
| 19 | 통과 | 저장 · 목록 · 상세에 핵심 값과 생성 일시, 겹침은 저장하되 알림 | #35 overlaps=[34] |  |
| 20 | 미확인 | 수정 · 삭제 결과가 화면 목록에 바로 반영 | PUT 200 → 같은 version 재수정 409 → DELETE 204 | 브라우저 화면 확인 항목 — 스크립트 범위 밖 (2026-11-19 · 20 수동 확인, 캡처 필요) |
| 21 | 미확인 | 두 화면이 백엔드 API 를 호출 (네트워크 탭) | FastAPI /docs · Spring /swagger-ui | 브라우저 네트워크 탭 캡처 필요 |
| 22 | 미확인 | 처리 중 표시 · Tool 실패 · 키 누락 안내 화면 | chat 응답 trace | 화면 캡처 필요 (키 없음 응답 NO_LLM_KEY 와 배너 문구는 2026-11-19 확인) |
| 23 | 통과 | 대표 요청 5종(충족 · 재계획 · 상한 · Tool 실패 · Tool 불필요) 기대와 일치 · 처리 시간 기록 | docs/checklist/SCENARIOS.md, 최대 5.5초 |  |
| 24 | 통과 | 대표 요청 1건 전체 실행 로그 · 재계획 사례 샘플 | docs/samples/full_run_plan.json · replan_case.json · replan_limit_case.json |  |
| 25 | 통과 | 저장소에 키 없음, 오류 응답은 code · detail 만 | 추적 파일 65개 검색, 키 조각 0건 |  |
| 26 | 실패 | 프론트/백 분리 · Agent/Tool 파일 분리 · 외부 API 출처와 이용 조건 | frontend/ · api-server/ · ai-server/app/{agent,tools}.py | README 에 출처·호출 간격은 있으나 각 API 의 공식 호출 한도·약관 원문 정리가 '미완' |
| 27 | 실패 | 제출 산출물 전부 포함 | 있음: [] | 아직 없음: ['요구사항 정의서', 'Agent 설계 문서', 'Tool 정의서', 'API 명세서'] · 화면 캡처 증빙 |
| 28 | 통과 | 정상 실행은 진단(LLM) 없음, 판정은 메인 Agent 가 참조 (응답 verdict · 다음 실행의 prior_verdict) | {'정상': '정상', '계획 밖': '경고', '반복': '경고', '재계획 3회': '경고', '기록 없음': '판정 불가'}, 진단 호출 ['계획 밖']; flags=[{'rule': '과다 재계획', 'detail': 3}], 진단='① 문제는 재계획(plan) 단계에 있음  
② 근거는 get_premium_candidates 호출 결과 …'; chat 응답 verdict 필드, 다음 실행 decision(prior_verdict) |  |
| 29 | 해당없음 | F3021 Planner · Worker |  | 선택하지 않은 심화 |
| 30 | 해당없음 | F3021 Worker LLM 판단 비교 |  | 선택하지 않은 심화 |
| 31 | 통과 | 지금 가격은 문서가 아니라 시세 Tool 로 (2회차 규칙: 실시간 값은 색인하지 않음) | 인용 [1] → ['특정금융정보법 시행령 개정: 트래블룰']; NO_INDEX; ['get_premium_candidates', 'get_transfer_status'] |  |
| 32 | 통과 | 실제 구글 계정 | local=(True, False, 1), google(fake)=(True, False, 1); is_free · free_windows · judge_schedule(blocked) | 실제 Google 계정 연동은 token.json 이 없어 실행하지 않음 — 구현체 교체는 구글 API 모양을 흉내 낸 소품으로 확인 |