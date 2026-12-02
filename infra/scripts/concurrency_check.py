"""게이트웨이(Spring) 보안 · MySQL 동시성 장치 확인 — 서버를 띄운 뒤 실행한다.

    .venv/Scripts/python scripts/concurrency_check.py            (전체: JWT + DB + LLM)
    .venv/Scripts/python scripts/concurrency_check.py --db-only  (JWT + MySQL 동시성만, LLM 불필요)
"""
import argparse
import sys
import threading
import time
import uuid

import requests

API = "http://localhost:8080/api/v1"
results = []


def check(name, cond, detail=""):
    results.append(cond)
    print(f"[{'PASS' if cond else 'FAIL'}] {name} {detail}")


def parallel(*calls, gap=0.3):
    out = [None] * len(calls)

    def run(i, fn):
        out[i] = fn()

    threads = []
    for i, fn in enumerate(calls):
        t = threading.Thread(target=run, args=(i, fn))
        t.start()
        threads.append(t)
        time.sleep(gap)
    for t in threads:
        t.join()
    return out


def login(email="user@ssafy.com", password="1234"):
    r = requests.post(f"{API}/auth/login", data={"email": email, "password": password}, timeout=10)
    r.raise_for_status()
    return r.json()


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("--db-only", action="store_true", help="LLM 호출 없이 JWT 인증과 MySQL 동시성만 검증")
    args = parser.parse_args()

    # 1. 비인증 요청 차단 확인
    unauth = requests.get(f"{API}/plans", timeout=10)
    check("비인증 /api/v1/plans → 401 차단", unauth.status_code == 401, f"status={unauth.status_code}")

    # 2. 로그인 및 JWT 발급
    tokens = login()
    access = tokens["accessToken"]
    refresh = tokens["refreshToken"]
    headers = {"Authorization": f"Bearer {access}"}
    check("로그인 JWT 발급 성공", bool(access and refresh), f"user={tokens.get('member', {}).get('email')}")

    # 3. MySQL 행 잠금(FOR UPDATE) 기반 동시 겹침 감지
    day = "2030-01-0" + str(uuid.uuid4().int % 9 + 1)
    body = lambda t, s, e: {"title": t, "symbol": "XRP", "direction": "to_foreign", "plan_date": day,
                            "start_time": s, "end_time": e}
    a, b = parallel(
        lambda: requests.post(f"{API}/plans", json=body("동시A", "10:00", "12:00"), headers=headers, timeout=10),
        lambda: requests.post(f"{API}/plans", json=body("동시B", "11:00", "13:00"), headers=headers, timeout=10),
        gap=0,
    )
    pa, pb = a.json(), b.json()
    later = pa if pa["plan"]["id"] > pb["plan"]["id"] else pb
    earlier = pb if later is pa else pa
    check("겹치는 계획 동시 저장 → 나중 것이 앞 것을 겹침으로 봄",
          [o["id"] for o in later["overlaps"]] == [earlier["plan"]["id"]],
          f"later #{later['plan']['id']} overlaps={[o['id'] for o in later['overlaps']]}")

    # 4. 낙관적 잠금 version 충돌
    pid = earlier["plan"]["id"]
    edit = {**body("수정", "09:00", "10:00"), "version": earlier["plan"]["version"]}
    first = requests.put(f"{API}/plans/{pid}", json=edit, headers=headers, timeout=10)
    second = requests.put(f"{API}/plans/{pid}", json=edit, headers=headers, timeout=10)
    check("같은 version 으로 두 번 수정 → 200 다음 409",
          first.status_code == 200 and second.status_code == 409 and second.json().get("code") == "PLAN_CONFLICT",
          f"{first.status_code}, {second.status_code}")

    for p in (pa, pb):
        requests.delete(f"{API}/plans/{p['plan']['id']}", headers=headers, timeout=10)

    # 5. Refresh Token Rotation 및 이전 토큰 거부
    rot = requests.post(f"{API}/auth/refresh", headers={"Refresh-Token": refresh}, timeout=10)
    old_retry = requests.post(f"{API}/auth/refresh", headers={"Refresh-Token": refresh}, timeout=10)
    check("Refresh Token Rotation → 갱신 성공 & 이전 토큰 재사용 401 차단",
          rot.status_code == 200 and old_retry.status_code == 401,
          f"rot={rot.status_code}, old={old_retry.status_code}")

    new_refresh = rot.json()["refreshToken"]
    out = requests.post(f"{API}/auth/logout", headers={"Refresh-Token": new_refresh}, timeout=10)
    after_logout = requests.post(f"{API}/auth/refresh", headers={"Refresh-Token": new_refresh}, timeout=10)
    check("로그아웃 후 Refresh Token 폐기 → 재갱신 401",
          out.status_code == 200 and after_logout.status_code == 401,
          f"logout={out.status_code}, retry={after_logout.status_code}")

    if not args.db_only:
        tokens = login()
        headers = {"Authorization": f"Bearer {tokens['accessToken']}"}

        def chat(message, sid, key=None):
            h = {**headers, **({"Idempotency-Key": key} if key else {})}
            return requests.post(f"{API}/chat", json={"message": message, "session_id": sid}, headers=h, timeout=180)

        sid = "race" + uuid.uuid4().hex[:6]
        a, b = parallel(lambda: chat("안녕! 뭐 할 수 있어?", sid), lambda: chat("XRP 김프 얼마야?", sid))
        codes = sorted([a.status_code, b.status_code])
        busy = a if a.status_code == 409 else b
        check("같은 세션 동시 전송 → 200 + 409", codes == [200, 409],
              f"{codes} {busy.json().get('code') if busy.status_code == 409 else ''}")

        sid, key = "idem" + uuid.uuid4().hex[:6], uuid.uuid4().hex
        a, b = parallel(lambda: chat("XRP 지금 김프 얼마야?", sid, key), lambda: chat("XRP 지금 김프 얼마야?", sid, key))
        replays = sorted([a.headers.get("Idempotent-Replay"), b.headers.get("Idempotent-Replay")])
        runs = requests.get(f"{API}/logs", headers=headers, timeout=10).json()
        run_count = next((s["runs"] for s in runs if s["session_id"] == sid), None)
        check("같은 Idempotency-Key 두 번 → 실행 1회 · 같은 응답",
              a.status_code == b.status_code == 200 and a.text == b.text and replays == ["false", "true"] and run_count == 1,
              f"codes={a.status_code},{b.status_code} replay={replays} runs={run_count}")

    print(f"\n{sum(results)}/{len(results)} 통과")
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    main()
