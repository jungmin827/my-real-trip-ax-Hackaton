#!/usr/bin/env python3
"""플러그인 CLI 공통 헬퍼: 환경변수 키, HTTP JSON 호출(재시도·호출 간격), JSON 출력.

원칙: 어떤 실패도 비정상 종료 없이 {"error","status","hint"} JSON을 stdout에 남기고 exit 0.
(Codex/Claude 스킬이 stdout JSON을 그대로 파싱해 다음 판단에 사용한다.)
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request

_last_call_at = 0.0


def emit(obj):
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def fail(message, status=None, hint=""):
    emit({"error": message, "status": status, "hint": hint})
    sys.exit(0)


def require_env(name):
    value = os.environ.get(name, "").strip()
    if not value:
        fail(f"{name} 환경변수를 설정하세요", None, f"export {name}=<발급받은 키>")
    return value


def is_error(resp):
    return isinstance(resp, dict) and "error" in resp


def http_json(url, *, payload=None, headers=None, method="POST",
              min_interval=0.35, timeout=20, retries=1):
    """JSON 요청→JSON 응답. 레이트리밋은 호출 간 최소 간격(min_interval)으로 준수.

    429/5xx/네트워크 오류는 2.5초 대기 후 retries회 재시도.
    최종 실패도 예외 대신 {"error","status","hint"} dict를 반환한다.
    """
    global _last_call_at
    wait = min_interval - (time.monotonic() - _last_call_at)
    if wait > 0:
        time.sleep(wait)
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    req_headers = {"Content-Type": "application/json"}
    req_headers.update(headers or {})
    request = urllib.request.Request(url, data=body, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as resp:
            _last_call_at = time.monotonic()
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        _last_call_at = time.monotonic()
        if exc.code in (429, 500, 502, 503) and retries > 0:
            time.sleep(2.5)
            return http_json(url, payload=payload, headers=headers, method=method,
                             min_interval=min_interval, timeout=timeout,
                             retries=retries - 1)
        try:
            detail = exc.read().decode("utf-8", errors="replace")[:300]
        except Exception:
            detail = ""
        return {"error": f"HTTP {exc.code}", "status": exc.code, "hint": detail}
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        _last_call_at = time.monotonic()
        if retries > 0:
            time.sleep(2.5)
            return http_json(url, payload=payload, headers=headers, method=method,
                             min_interval=min_interval, timeout=timeout,
                             retries=retries - 1)
        return {"error": f"네트워크 오류: {exc}", "status": None,
                "hint": "연결 상태 확인 후 재시도"}
