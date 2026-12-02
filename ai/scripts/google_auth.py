"""구글 캘린더 연동 준비 (심화 F3023, 한 번만)

1. Google Cloud 콘솔에서 Calendar API 를 켜고 OAuth 클라이언트(데스크톱 앱)를 만든다
2. 받은 JSON 을 저장소 루트의 credentials.json 으로 둔다 (.gitignore 에 들어 있다)
3. 실행:  .venv/Scripts/python scripts/google_auth.py   → 브라우저 로그인 → token.json 생성
4. .env 에 CALENDAR_BACKEND=google 을 넣고 AI 서버를 다시 시작한다

Tool 의 입출력은 그대로다. 바뀌는 것은 calendar_tools.calendar() 가 고르는 구현체뿐이다.
"""
from pathlib import Path

from google_auth_oauthlib.flow import InstalledAppFlow

AI = Path(__file__).resolve().parents[1]
flow = InstalledAppFlow.from_client_secrets_file(str(AI / "credentials.json"),
                                                 ["https://www.googleapis.com/auth/calendar"])
creds = flow.run_local_server(port=0)
(AI / "token.json").write_text(creds.to_json(), encoding="utf-8")
print("저장:", AI / "token.json")
