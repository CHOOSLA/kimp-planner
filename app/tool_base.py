"""모든 Tool 이 지키는 약속 — 01_FastAPI/tools_start.py 의 ① ② 를 따로 뺀 것

외부 API 툴(tools.py)과 로컬 서버 API 툴(calendar_tools.py)이 함께 쓴다.

    ok / fail   성공도 실패도 같은 모양 {"ok": True, "data": …} · {"ok": False, "error": {code, message}}
    Tool        이름 · 종류 · 설명(언제 쓰는지) · 입력 규격 · 함수. run() 은 예외를 밖으로 던지지 않는다
"""
from dataclasses import dataclass
from typing import Callable


def ok(data):
    return {"ok": True, "data": data}


def fail(code, message):
    return {"ok": False, "error": {"code": code, "message": message}}


# 실패 코드
#   BAD_ARGUMENT    입력이 규격과 다르다 (빈 값 · 형식 틀림 · 모르는 인자)
#   NOT_FOUND       찾는 대상이 없다 (없는 계획 번호 등)
#   NOT_LISTED      빗썸 원화 마켓과 바이낸스 USDT 마켓에 함께 있는 코인이 아니다
#   NO_DATA         조회는 됐지만 더 볼 후보가 없다
#   NO_STATUS       입출금 상태를 확인할 수 없다 (판단하지 않고 제외)
#   NO_RESULT       검색 결과가 없다
#   NO_FX           원/달러 환율을 확보하지 못했다 (김프 계산 불가)
#   UPSTREAM_ERROR  외부 API · 달력 · 계획 저장소가 응답하지 않았다
# 다시 불러도 결과가 같을 실패 — 재계획하지 않고 바로 안내한다
FATAL_CODES = {"NO_FX", "UPSTREAM_ERROR"}


@dataclass
class Tool:
    name: str
    kind: str             # "external"(외부 API 툴) · "local"(로컬 서버 API 툴)
    description: str      # 언제 쓰는지 (모델이 읽는다)
    parameters: dict      # 입력 규격 (JSON Schema)
    func: Callable

    def run(self, **kwargs):
        try:
            return self.func(**kwargs)
        except TypeError:
            return fail("BAD_ARGUMENT", "입력값이 규약과 다릅니다.")
        except Exception:
            return fail("UPSTREAM_ERROR", "Tool 실행 중 오류가 발생했습니다.")
