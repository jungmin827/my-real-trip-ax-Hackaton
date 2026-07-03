# MRT Codex 플러그인 구현 계획 (썰 → 패키지 초안 변환 엔진)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 큐레이터의 여행 썰을 장소 검증(Google Places)·상품 매칭(MRT 조회 API)을 거쳐 판매 가능한 패키지 초안으로 변환하는 Codex 플러그인(`src/`)을 완성한다.

**Architecture:** SKILL.md(판단 계층, LLM)가 5단계 파이프라인을 오케스트레이션하고, 결정론적 API 호출은 표준 라이브러리 전용 Python CLI 스크립트(`tools/`)가 담당한다. 중간 산출물은 `output/*.json`으로 남고, 사람 컨펌은 초안(`04-package-draft.md`) 작성 이후 단일 지점이다. 상세: `docs/superpowers/specs/2026-07-03-codex-plugin-design.md`.

**Tech Stack:** Python 3.9+ 표준 라이브러리만 (urllib/json/argparse/difflib/unittest). 외부 패키지·pip 설치 금지.

## 오케스트레이션 실행 구조 (사용자 지정)

- **메인 세션 = 오케스트레이터**: 태스크 순서 관리, 서브에이전트 디스패치, 검증 결과 대조 후 태스크 완료 **판단**은 메인 세션만 한다.
- **구현 서브에이전트**: 태스크당 1개, `oh-my-claudecode:executor`에 `model: opus` (Opus 4.8)로 디스패치. 프롬프트에는 해당 태스크 전문 + Global Constraints + Interfaces 블록만 전달. 완료 시 **작업 요약(변경 파일·구현 결정·테스트 결과)**을 보고.
- **검증 서브에이전트**: 각 구현 보고 직후 `oh-my-claudecode:verifier`(기본 sonnet, API 연동 태스크는 opus)를 디스패치해 산출물을 독립 검증(테스트 재실행, 계약 준수, 스펙 대조). 검증 보고서를 메인 세션에 제출.
- **판정 루프**: 메인 세션이 구현 요약 + 검증 보고를 대조해 승인/재작업 지시. 재작업은 같은 태스크를 새 서브에이전트에 결함 목록과 함께 재디스패치.

## Global Constraints

- Python 3.9+ **표준 라이브러리만** 사용. pip install 금지 (심사자 재현 마찰 최소화)
- 모든 CLI 스크립트: 결과는 **JSON을 stdout**에, 진단은 stderr에. **어떤 실패도 비정상 종료 없이** `{"error", "status", "hint"}` JSON 반환 후 exit 0
- API 키는 환경변수로만: `MRT_API_KEY`, `GOOGLE_PLACES_API_KEY`. **키를 코드·로그·문서·커밋에 절대 남기지 않는다** (해커톤 실격 사유)
- MRT Base URL: `https://partner-ext-api.myrealtrip.com`, 인증 `Authorization: Bearer $MRT_API_KEY`
- 페이지네이션: 투어티켓 검색 **page 1-based**(응답 크기 필드 `perPage`), 숙소 검색 **page 0-based**(`size`)
- 카테고리 `value` 하드코딩 금지 — 매번 categories API로 조회
- 캘린더 `basePrice` 파싱 금지. 숫자 가격은 options의 `salePrice`만 사용
- 레이트리밋(분당): categories/search/detail 200, calendars 100, options 50 → 스크립트가 호출 간 최소 간격으로 준수
- **커밋 정책 (확정)**: 태스크당 커밋. 각 태스크 완료·검증 승인 후 해당 태스크의 커밋 단계 수행
- 제출 구조 (해커톤 공지 확정): SKILL.md 경로는 **`src/skills/<이름>/SKILL.md`**. 플러그인 루트 전체가 `src/` 안에 있어야 하며 Codex 플러그인으로 실행 가능해야 한다
- 서브에이전트는 자기 태스크의 Files 목록에 있는 파일만 생성·수정한다

## File Structure

```
src/                              ← 플러그인 루트 (제출물 submission.zip의 src/)
├─ .codex-plugin/plugin.json      ← 필수 매니페스트 (Task 1)
├─ skills/mrt-experience-packager/SKILL.md  ← 판단 계층 (Task 8, 공지 확정 경로)
├─ README.md                      ← 플러그인 사용법·키 설정 (Task 9)
└─ tools/
   ├─ common.py                   ← HTTP·키·에러·레이트리밋 공통 헬퍼 (Task 2)
   ├─ mrt_api.py                  ← MRT 조회 CLI (Task 3, 4, 5)
   ├─ places_api.py               ← 장소 검증·클러스터링 CLI (Task 6)
   └─ verify_draft.py             ← 초안 재료 실재성 재검증 (Task 7)
tests/                            ← 저장소 루트 (제출물에는 선택 포함)
├─ test_common.py
├─ test_mrt_api.py
├─ test_places_api.py
└─ test_verify_draft.py
output/                           ← 런타임 생성 (01~04 산출물, 커밋 대상 아님)
```

---

### Task 1: 플러그인 스캐폴드 (plugin.json + 디렉토리)

**Files:**
- Create: `src/.codex-plugin/plugin.json`
- Create: `src/tools/.gitkeep`, `tests/.gitkeep`

**Interfaces:**
- Consumes: 없음
- Produces: 이후 모든 태스크가 이 디렉토리 구조를 전제로 함

- [ ] **Step 1: plugin.json 작성**

```json
{
  "name": "mrt-experience-packager",
  "version": "0.1.0",
  "description": "여행 썰(경험담)을 마이리얼트립 실제 상품과 검증된 장소로 구성된 판매 가능한 여행 패키지 초안으로 변환하는 큐레이터용 플러그인"
}
```

게이트 해소됨 (2026-07-03 사용자 확인): 공지는 plugin.json 필수라는 사실과 제출 구조만 명시하고 필드 명세는 없음 → 위 최소 형태로 진행. 공지 확정 구조: `src/.codex-plugin/plugin.json` + `src/skills/<이름>/SKILL.md`.

- [ ] **Step 2: 디렉토리 생성 확인**

Run: `python3 -c "import json;print(json.load(open('src/.codex-plugin/plugin.json'))['name'])"`
Expected: `mrt-experience-packager`

- [ ] **Step 3: 커밋** (보류 해제 시)

```bash
git add src/ tests/
git commit -m "feat: scaffold codex plugin manifest and layout"
```

---

### Task 2: tools/common.py — 공통 HTTP·키·에러 헬퍼

**Files:**
- Create: `src/tools/common.py`
- Test: `tests/test_common.py`

**Interfaces:**
- Consumes: 없음
- Produces (이후 모든 tools가 사용):
  - `emit(obj) -> None` — ensure_ascii=False, indent=2로 stdout JSON 출력
  - `fail(message: str, status=None, hint: str = "") -> None` — 에러 JSON 출력 후 `sys.exit(0)`
  - `require_env(name: str) -> str` — 미설정 시 `fail(...)`
  - `http_json(url, *, payload=None, headers=None, method="POST", min_interval=0.35, timeout=20, retries=1) -> dict` — 429/5xx/네트워크 오류 시 2.5초 대기 후 재시도, 최종 실패는 `{"error","status","hint"}` dict 반환
  - `is_error(resp) -> bool` — dict에 `"error"` 키 존재 여부

- [ ] **Step 1: 실패하는 테스트 작성**

```python
# tests/test_common.py
import io
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src", "tools"))
import common  # noqa: E402


class FakeHTTPError(Exception):
    pass


class CommonTests(unittest.TestCase):
    def test_is_error(self):
        self.assertTrue(common.is_error({"error": "x"}))
        self.assertFalse(common.is_error({"items": []}))

    def test_require_env_missing_exits_zero_with_json(self):
        buf = io.StringIO()
        with mock.patch.dict(os.environ, {}, clear=True), \
             mock.patch("sys.stdout", buf), self.assertRaises(SystemExit) as ctx:
            common.require_env("MRT_API_KEY")
        self.assertEqual(ctx.exception.code, 0)
        out = json.loads(buf.getvalue())
        self.assertIn("MRT_API_KEY", out["error"])

    def test_http_json_retries_on_429_then_returns_error_dict(self):
        import urllib.error
        err = urllib.error.HTTPError("http://x", 429, "Too Many", {}, io.BytesIO(b"slow down"))
        calls = []
        def fake_urlopen(req, timeout=0):
            calls.append(1)
            raise err
        with mock.patch("urllib.request.urlopen", fake_urlopen), \
             mock.patch("time.sleep"):
            resp = common.http_json("http://x", payload={}, retries=1)
        self.assertEqual(len(calls), 2)          # 최초 1회 + 재시도 1회
        self.assertTrue(common.is_error(resp))
        self.assertEqual(resp["status"], 429)


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: 테스트가 실패하는지 실행**

Run: `python3 -m unittest tests.test_common -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'common'`)

- [ ] **Step 3: 구현**

```python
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
```

- [ ] **Step 4: 테스트 통과 확인**

Run: `python3 -m unittest tests.test_common -v`
Expected: PASS (3 tests OK)

- [ ] **Step 5: 커밋** (보류 해제 시)

```bash
git add src/tools/common.py tests/test_common.py
git commit -m "feat: shared HTTP/env/error helpers for plugin CLI tools"
```

---

### Task 3: mrt_api.py — categories / search / detail

**Files:**
- Create: `src/tools/mrt_api.py`
- Test: `tests/test_mrt_api.py`

**Interfaces:**
- Consumes: `common.emit/fail/require_env/http_json/is_error` (Task 2 시그니처 그대로)
- Produces (SKILL.md와 Task 4·5·7이 의존하는 CLI 계약):
  - `python3 src/tools/mrt_api.py categories --city <한글도시>` → API 응답 JSON 그대로 (categories[].name/value, totalCount)
  - `python3 src/tools/mrt_api.py search --keyword <str> [--category <value>] [--sort review_score_desc|selling_count_desc|price_asc|price_desc] [--min-price N] [--max-price N] [--max-items N(기본10)]` → `{"keyword","category","totalCount","items":[...]}` (items는 API의 items[] 원소 그대로, max-items로 절단)
  - `python3 src/tools/mrt_api.py detail --gid <str>` → API 응답 JSON 그대로

- [ ] **Step 1: 실패하는 테스트 작성**

```python
# tests/test_mrt_api.py
import io
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src", "tools"))
import mrt_api  # noqa: E402


def run_cli(argv):
    buf = io.StringIO()
    with mock.patch("sys.stdout", buf):
        mrt_api.main(argv)
    return json.loads(buf.getvalue())


class SearchPaginationTests(unittest.TestCase):
    def setUp(self):
        os.environ["MRT_API_KEY"] = "test-key"

    def test_search_merges_pages_1_based_until_max_items(self):
        pages = {
            1: {"items": [{"gid": "a"}, {"gid": "b"}], "hasNextPage": True,
                "totalCount": 3, "perPage": 2},
            2: {"items": [{"gid": "c"}], "hasNextPage": False,
                "totalCount": 3, "perPage": 2},
        }
        seen = []
        def fake_http(url, *, payload=None, headers=None, **kw):
            seen.append(payload["page"])
            return pages[payload["page"]]
        with mock.patch.object(mrt_api, "http_json", fake_http):
            out = run_cli(["search", "--keyword", "교토", "--max-items", "10"])
        self.assertEqual(seen, [1, 2])                    # 1-based 페이지
        self.assertEqual([i["gid"] for i in out["items"]], ["a", "b", "c"])
        self.assertEqual(out["totalCount"], 3)

    def test_search_stops_at_max_items(self):
        def fake_http(url, *, payload=None, headers=None, **kw):
            return {"items": [{"gid": f"g{payload['page']}-{i}"} for i in range(5)],
                    "hasNextPage": True, "totalCount": 100, "perPage": 5}
        with mock.patch.object(mrt_api, "http_json", fake_http):
            out = run_cli(["search", "--keyword", "교토", "--max-items", "7"])
        self.assertEqual(len(out["items"]), 7)

    def test_search_propagates_error_json(self):
        def fake_http(url, **kw):
            return {"error": "HTTP 500", "status": 500, "hint": ""}
        with mock.patch.object(mrt_api, "http_json", fake_http):
            out = run_cli(["search", "--keyword", "교토"])
        self.assertEqual(out["status"], 500)

    def test_categories_passthrough(self):
        def fake_http(url, *, payload=None, **kw):
            assert payload == {"city": "오사카"}
            return {"categories": [{"name": "투어", "value": "tour"}], "totalCount": 10}
        with mock.patch.object(mrt_api, "http_json", fake_http):
            out = run_cli(["categories", "--city", "오사카"])
        self.assertEqual(out["categories"][0]["value"], "tour")


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: 테스트 실패 확인**

Run: `python3 -m unittest tests.test_mrt_api -v`
Expected: FAIL (`No module named 'mrt_api'`)

- [ ] **Step 3: 구현**

```python
#!/usr/bin/env python3
"""MRT 파트너 조회 API CLI. 출력은 항상 JSON(stdout). 조회·정형화만, 판단 없음.

내장 규칙: 투어 검색 page 1-based(perPage), 레이트리밋 간격, basePrice 파싱 금지,
카테고리 value 하드코딩 금지(categories로 매번 조회).
"""
import argparse

from common import emit, http_json, is_error, require_env

BASE = "https://partner-ext-api.myrealtrip.com"
# 분당 한도 → 호출 간 최소 간격(초). 한도의 절반 수준으로 보수적으로.
INTERVAL_TNA = 0.6        # categories/search/detail: 200/분
INTERVAL_CAL = 1.2        # calendars: 100/분
INTERVAL_OPT = 2.4        # options: 50/분


def _headers():
    return {"Authorization": f"Bearer {require_env('MRT_API_KEY')}"}


def cmd_categories(args):
    emit(http_json(f"{BASE}/v1/products/tna/categories",
                   payload={"city": args.city},
                   headers=_headers(), min_interval=INTERVAL_TNA))


def cmd_search(args):
    items, page, total = [], 1, None
    headers = _headers()
    while len(items) < args.max_items:
        payload = {"keyword": args.keyword, "page": page,
                   "size": min(args.max_items, 20)}
        if args.category:
            payload["category"] = args.category
        if args.sort:
            payload["sort"] = args.sort
        if args.min_price is not None:
            payload["minPrice"] = args.min_price
        if args.max_price is not None:
            payload["maxPrice"] = args.max_price
        resp = http_json(f"{BASE}/v1/products/tna/search", payload=payload,
                         headers=headers, min_interval=INTERVAL_TNA)
        if is_error(resp):
            emit(resp)
            return
        total = resp.get("totalCount", total)
        items.extend(resp.get("items") or [])
        if not resp.get("hasNextPage"):
            break
        page += 1
    emit({"keyword": args.keyword, "category": args.category,
          "totalCount": total, "items": items[: args.max_items]})


def cmd_detail(args):
    emit(http_json(f"{BASE}/v1/products/tna/detail",
                   payload={"gid": args.gid},
                   headers=_headers(), min_interval=INTERVAL_TNA))


def main(argv=None):
    p = argparse.ArgumentParser(description="MRT 파트너 조회 API CLI")
    sub = p.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("categories", help="도시별 투어티켓 카테고리 조회 (검색 전 필수 선행)")
    c.add_argument("--city", required=True)
    c.set_defaults(fn=cmd_categories)

    s = sub.add_parser("search", help="투어티켓 상품 검색 (page 1-based 자동 병합)")
    s.add_argument("--keyword", required=True)
    s.add_argument("--category")
    s.add_argument("--sort", choices=["price_asc", "price_desc",
                                      "review_score_desc", "selling_count_desc"])
    s.add_argument("--min-price", type=int)
    s.add_argument("--max-price", type=int)
    s.add_argument("--max-items", type=int, default=10)
    s.set_defaults(fn=cmd_search)

    d = sub.add_parser("detail", help="상품 상세 (일부 연동 상품은 미제공 가능)")
    d.add_argument("--gid", required=True)
    d.set_defaults(fn=cmd_detail)

    args = p.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()
```

- [ ] **Step 4: 테스트 통과 확인**

Run: `python3 -m unittest tests.test_mrt_api -v`
Expected: PASS (4 tests OK)

- [ ] **Step 5: 커밋** (보류 해제 시)

```bash
git add src/tools/mrt_api.py tests/test_mrt_api.py
git commit -m "feat: MRT categories/search/detail CLI with unified pagination"
```

---

### Task 4: mrt_api.py — options / calendars 추가

**Files:**
- Modify: `src/tools/mrt_api.py` (서브커맨드 추가)
- Test: `tests/test_mrt_api.py` (테스트 추가)

**Interfaces:**
- Consumes: Task 3의 `mrt_api.py` 구조 (`main(argv)`, `_headers()`, `INTERVAL_OPT/INTERVAL_CAL`)
- Produces:
  - `python3 src/tools/mrt_api.py options --gid <str> --date YYYY-MM-DD` → API 응답 그대로 (`options[].salePrice`가 유일한 숫자 가격 소스)
  - `python3 src/tools/mrt_api.py calendars --gid <str> --date YYYY-MM-DD` → API 응답 그대로 (`basePrice`는 문자열 그대로 통과 — 파싱·가공 금지)

- [ ] **Step 1: 실패하는 테스트 추가** (tests/test_mrt_api.py 하단에 클래스 추가)

```python
class OptionsCalendarsTests(unittest.TestCase):
    def setUp(self):
        os.environ["MRT_API_KEY"] = "test-key"

    def test_options_sends_gid_and_date(self):
        captured = {}
        def fake_http(url, *, payload=None, **kw):
            captured.update(payload); captured["url"] = url
            return {"options": [{"id": 1, "salePrice": 15000}]}
        with mock.patch.object(mrt_api, "http_json", fake_http):
            out = run_cli(["options", "--gid", "G1", "--date", "2026-08-01"])
        self.assertTrue(captured["url"].endswith("/v1/products/tna/options"))
        self.assertEqual(captured["gid"], "G1")
        self.assertEqual(captured["selectedDate"], "2026-08-01")
        self.assertEqual(out["options"][0]["salePrice"], 15000)

    def test_calendars_passes_baseprice_untouched(self):
        def fake_http(url, *, payload=None, **kw):
            return {"date": "2026-08", "basePrice": "15,000원~", "blockDates": []}
        with mock.patch.object(mrt_api, "http_json", fake_http):
            out = run_cli(["calendars", "--gid", "G1", "--date", "2026-08-01"])
        self.assertEqual(out["basePrice"], "15,000원~")   # 문자열 그대로
```

- [ ] **Step 2: 테스트 실패 확인**

Run: `python3 -m unittest tests.test_mrt_api -v`
Expected: 신규 2개 FAIL (`invalid choice: 'options'`)

- [ ] **Step 3: 구현** (mrt_api.py에 추가)

```python
def cmd_options(args):
    emit(http_json(f"{BASE}/v1/products/tna/options",
                   payload={"gid": args.gid, "selectedDate": args.date},
                   headers=_headers(), min_interval=INTERVAL_OPT))


def cmd_calendars(args):
    # basePrice는 표시용 문자열 — 파싱·가공 없이 그대로 통과시킨다.
    emit(http_json(f"{BASE}/v1/products/tna/calendars",
                   payload={"gid": args.gid, "selectedDate": args.date},
                   headers=_headers(), min_interval=INTERVAL_CAL))
```

`main()`의 서브파서 등록에 추가:

```python
    o = sub.add_parser("options", help="날짜별 옵션·숫자 가격(salePrice) 조회")
    o.add_argument("--gid", required=True)
    o.add_argument("--date", required=True, metavar="YYYY-MM-DD")
    o.set_defaults(fn=cmd_options)

    cal = sub.add_parser("calendars", help="월 캘린더·예약불가일·instantConfirm 조회")
    cal.add_argument("--gid", required=True)
    cal.add_argument("--date", required=True, metavar="YYYY-MM-DD")
    cal.set_defaults(fn=cmd_calendars)
```

- [ ] **Step 4: 테스트 통과 확인**

Run: `python3 -m unittest tests.test_mrt_api -v`
Expected: PASS (6 tests OK)

- [ ] **Step 5: 커밋** (보류 해제 시)

```bash
git add src/tools/mrt_api.py tests/test_mrt_api.py
git commit -m "feat: MRT options/calendars subcommands"
```

---

### Task 5: mrt_api.py — regions / lodging (사용자 입력 게이트)

**GATE (오케스트레이터 필수 선행 작업):** README §5-1(공항/지역 메타 조회)과 §5-2(숙소 검색)의 **정확한 엔드포인트 경로·요청 필드명이 저장소 문서에 없다.** 사용자가 숙소 포함 + API 문서 제공을 확정함 (2026-07-03). 디스패치 직전에 사용자에게 두 엔드포인트(경로, 메서드, 요청/응답 필드)를 받아 이 태스크 프롬프트에 포함시킬 것. **경로를 추측·창작하는 것은 금지** (정직성 원칙).

**Files:**
- Modify: `src/tools/mrt_api.py`
- Test: `tests/test_mrt_api.py`

**Interfaces:**
- Consumes: Task 3 구조 + 사용자 제공 엔드포인트 명세
- Produces:
  - `python3 src/tools/mrt_api.py regions --query <도시/지역명>` → `regions[].regionId/type` 포함 응답
  - `python3 src/tools/mrt_api.py lodging --region-id <id> [--max-items N]` → `{"regionId","items":[...]}` — **page 0-based, 크기 필드 `size`** 로 병합 (투어와 다름)

- [ ] **Step 1: 실패하는 테스트 추가** — Task 3의 `test_search_merges_pages_1_based...`와 동형으로, `lodging`이 **page 0부터** 요청하는지(`seen == [0, 1]`)와 `size` 필드 사용을 검증하는 테스트를 사용자 제공 응답 필드명으로 작성
- [ ] **Step 2: 테스트 실패 확인** — Run: `python3 -m unittest tests.test_mrt_api -v` / Expected: 신규 FAIL
- [ ] **Step 3: 구현** — 사용자 제공 경로로 `cmd_regions`/`cmd_lodging` 추가. `cmd_lodging`은 `page=0`에서 시작해 `size` 필드로 페이지 병합하는 것 외에는 `cmd_search`와 동일 구조. `INTERVAL_TNA` 간격 사용
- [ ] **Step 4: 테스트 통과 확인** — Run: `python3 -m unittest tests.test_mrt_api -v` / Expected: PASS
- [ ] **Step 5: 커밋** (보류 해제 시)

```bash
git add src/tools/mrt_api.py tests/test_mrt_api.py
git commit -m "feat: MRT regions/lodging subcommands (0-based pagination)"
```

---

### Task 6: places_api.py — verify / cluster

**Files:**
- Create: `src/tools/places_api.py`
- Test: `tests/test_places_api.py`

**Interfaces:**
- Consumes: `common.emit/require_env/http_json/is_error`
- Produces (SKILL.md·Task 7이 의존):
  - `python3 src/tools/places_api.py verify --name <장소명> --city <도시> [--hint <유형>]` →
    성공: `{"query","verified":true,"place_id","display_name","formatted_address","location":{"latitude","longitude"},"business_status","types","rating","match_confidence","maps_url"}`
    실패: `{"query","verified":false,"reason"}`
  - `python3 src/tools/places_api.py cluster --input output/02-verified.json [--radius-km 2.0]` → `{"clusters":[{"label","places":[<02의 place 객체>],"centroid":{"latitude","longitude"}}]}` (verified=true인 장소만)

- [ ] **Step 1: 실패하는 테스트 작성**

```python
# tests/test_places_api.py
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src", "tools"))
import places_api  # noqa: E402


def run_cli(argv):
    buf = io.StringIO()
    with mock.patch("sys.stdout", buf):
        places_api.main(argv)
    return json.loads(buf.getvalue())


class VerifyTests(unittest.TestCase):
    def setUp(self):
        os.environ["GOOGLE_PLACES_API_KEY"] = "test-key"

    def test_verify_returns_top_result_with_confidence(self):
        def fake_http(url, *, payload=None, headers=None, **kw):
            assert payload["textQuery"] == "혼케오와리야 교토 소바"
            return {"places": [{
                "id": "ChIJx", "displayName": {"text": "혼케 오와리야 본점"},
                "formattedAddress": "일본 교토부 교토시", "location": {"latitude": 35.0, "longitude": 135.7},
                "businessStatus": "OPERATIONAL", "types": ["restaurant"], "rating": 4.4}]}
        with mock.patch.object(places_api, "http_json", fake_http):
            out = run_cli(["verify", "--name", "혼케오와리야", "--city", "교토", "--hint", "소바"])
        self.assertTrue(out["verified"])
        self.assertEqual(out["place_id"], "ChIJx")
        self.assertGreater(out["match_confidence"], 0.5)
        self.assertIn("place_id:ChIJx", out["maps_url"])

    def test_verify_no_result(self):
        with mock.patch.object(places_api, "http_json", lambda *a, **k: {"places": []}):
            out = run_cli(["verify", "--name", "없는가게", "--city", "교토"])
        self.assertFalse(out["verified"])
        self.assertEqual(out["reason"], "검색 결과 없음")


class ClusterTests(unittest.TestCase):
    def test_cluster_groups_nearby_and_skips_unverified(self):
        places = [
            {"name": "A", "verified": True, "display_name": "A",
             "location": {"latitude": 35.000, "longitude": 135.700}},
            {"name": "B", "verified": True, "display_name": "B",
             "location": {"latitude": 35.005, "longitude": 135.705}},   # A에서 <1km
            {"name": "C", "verified": True, "display_name": "C",
             "location": {"latitude": 35.100, "longitude": 135.900}},   # 멀리
            {"name": "X", "verified": False},
        ]
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False,
                                         encoding="utf-8") as f:
            json.dump({"places": places}, f, ensure_ascii=False)
            path = f.name
        out = run_cli(["cluster", "--input", path, "--radius-km", "2.0"])
        self.assertEqual(len(out["clusters"]), 2)
        sizes = sorted(len(c["places"]) for c in out["clusters"])
        self.assertEqual(sizes, [1, 2])


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: 테스트 실패 확인**

Run: `python3 -m unittest tests.test_places_api -v`
Expected: FAIL (`No module named 'places_api'`)

- [ ] **Step 3: 구현**

```python
#!/usr/bin/env python3
"""Google Places API(New) 기반 장소 실존·좌표 검증 및 좌표 클러스터링 CLI.

verify: 텍스트 검색 최상위 결과 + 이름 유사도(match_confidence)를 반환.
        일치 여부의 최종 판정은 LLM/사람 몫 — 여기서는 재료만 제공한다.
cluster: verified=true 장소를 반경 기준 탐욕적(greedy) 그룹핑. 동선 구역의 재료.
"""
import argparse
import difflib
import json
import math

from common import emit, http_json, is_error, require_env

SEARCH_URL = "https://places.googleapis.com/v1/places:searchText"
FIELD_MASK = ",".join([
    "places.id", "places.displayName", "places.formattedAddress",
    "places.location", "places.businessStatus", "places.types", "places.rating",
])


def _norm(s):
    return "".join((s or "").lower().split())


def cmd_verify(args):
    key = require_env("GOOGLE_PLACES_API_KEY")
    query = " ".join(x for x in [args.name, args.city, args.hint] if x)
    resp = http_json(SEARCH_URL,
                     payload={"textQuery": query, "languageCode": "ko"},
                     headers={"X-Goog-Api-Key": key, "X-Goog-FieldMask": FIELD_MASK},
                     min_interval=0.2)
    if is_error(resp):
        emit(resp)
        return
    places = resp.get("places") or []
    if not places:
        emit({"query": query, "verified": False, "reason": "검색 결과 없음"})
        return
    top = places[0]
    display = (top.get("displayName") or {}).get("text", "")
    confidence = round(difflib.SequenceMatcher(
        None, _norm(args.name), _norm(display)).ratio(), 3)
    emit({"query": query, "verified": True, "place_id": top.get("id"),
          "display_name": display,
          "formatted_address": top.get("formattedAddress"),
          "location": top.get("location"),
          "business_status": top.get("businessStatus"),
          "types": top.get("types"), "rating": top.get("rating"),
          "match_confidence": confidence,
          "maps_url": f"https://www.google.com/maps/place/?q=place_id:{top.get('id')}"})


def _km(a, b):
    """두 좌표 사이 거리(km), 하버사인."""
    lat1, lon1 = math.radians(a["latitude"]), math.radians(a["longitude"])
    lat2, lon2 = math.radians(b["latitude"]), math.radians(b["longitude"])
    h = (math.sin((lat2 - lat1) / 2) ** 2
         + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2)
    return 2 * 6371.0 * math.asin(math.sqrt(h))


def cmd_cluster(args):
    with open(args.input, encoding="utf-8") as f:
        data = json.load(f)
    verified = [p for p in data.get("places", [])
                if p.get("verified") and p.get("location")]
    clusters = []
    for place in verified:
        home = None
        for c in clusters:
            if _km(place["location"], c["centroid"]) <= args.radius_km:
                home = c
                break
        if home is None:
            home = {"label": f"{place.get('display_name') or place.get('name')} 일대",
                    "places": [], "centroid": dict(place["location"])}
            clusters.append(home)
        home["places"].append(place)
        n = len(home["places"])
        home["centroid"] = {
            "latitude": sum(p["location"]["latitude"] for p in home["places"]) / n,
            "longitude": sum(p["location"]["longitude"] for p in home["places"]) / n,
        }
    emit({"clusters": clusters})


def main(argv=None):
    p = argparse.ArgumentParser(description="장소 실존 검증·클러스터링 CLI")
    sub = p.add_subparsers(dest="cmd", required=True)

    v = sub.add_parser("verify", help="장소 실존·좌표·영업상태 검증")
    v.add_argument("--name", required=True)
    v.add_argument("--city", required=True)
    v.add_argument("--hint", default="")
    v.set_defaults(fn=cmd_verify)

    c = sub.add_parser("cluster", help="검증된 장소의 좌표 기반 구역 그룹핑")
    c.add_argument("--input", required=True)
    c.add_argument("--radius-km", type=float, default=2.0)
    c.set_defaults(fn=cmd_cluster)

    args = p.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()
```

- [ ] **Step 4: 테스트 통과 확인**

Run: `python3 -m unittest tests.test_places_api -v`
Expected: PASS (3 tests OK)

- [ ] **Step 5: 커밋** (보류 해제 시)

```bash
git add src/tools/places_api.py tests/test_places_api.py
git commit -m "feat: Google Places verify/cluster CLI"
```

---

### Task 7: verify_draft.py — 초안 재료 실재성 재검증

**Files:**
- Create: `src/tools/verify_draft.py`
- Test: `tests/test_verify_draft.py`

**Interfaces:**
- Consumes:
  - `output/03-matched.json` 구조: `{"clusters":[{"cluster":<label>,"mrt_products":[{"gid",...}]}]}`
  - `output/02-verified.json` 구조: `{"places":[{"place_id","verified",...}]}`
  - `common.http_json/is_error/emit/require_env`, MRT detail 엔드포인트(Task 3과 동일 경로)
- Produces (SKILL.md 최종 단계가 호출):
  - `python3 src/tools/verify_draft.py --matched output/03-matched.json --verified output/02-verified.json` →
    `{"products":[{"gid","exists","title"}],"places":[{"place_id","exists","display_name"}],"summary":{"products_total","products_ok","places_total","places_ok"}}`

- [ ] **Step 1: 실패하는 테스트 작성**

```python
# tests/test_verify_draft.py
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__) and
                os.path.join(os.path.dirname(__file__), "..", "src", "tools"))
import verify_draft  # noqa: E402


class VerifyDraftTests(unittest.TestCase):
    def setUp(self):
        os.environ["MRT_API_KEY"] = "k"
        os.environ["GOOGLE_PLACES_API_KEY"] = "k"

    def _write(self, obj):
        f = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False,
                                        encoding="utf-8")
        json.dump(obj, f, ensure_ascii=False)
        f.close()
        return f.name

    def test_report_counts_ok_and_missing(self):
        matched = self._write({"clusters": [
            {"cluster": "A 일대", "mrt_products": [{"gid": "G1"}, {"gid": "G2"}]}]})
        verified = self._write({"places": [
            {"place_id": "P1", "verified": True}, {"verified": False}]})

        def fake_http(url, *, payload=None, headers=None, method="POST", **kw):
            if url.endswith("/v1/products/tna/detail"):
                if payload["gid"] == "G1":
                    return {"title": "실재 상품"}
                return {"error": "HTTP 404", "status": 404, "hint": ""}
            # Places 상세: GET https://places.googleapis.com/v1/places/P1
            return {"id": "P1", "displayName": {"text": "장소1"}}

        buf = io.StringIO()
        with mock.patch.object(verify_draft, "http_json", fake_http), \
             mock.patch("sys.stdout", buf):
            verify_draft.main(["--matched", matched, "--verified", verified])
        out = json.loads(buf.getvalue())
        self.assertEqual(out["summary"],
                         {"products_total": 2, "products_ok": 1,
                          "places_total": 1, "places_ok": 1})
        self.assertFalse(out["products"][1]["exists"])


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: 테스트 실패 확인**

Run: `python3 -m unittest tests.test_verify_draft -v`
Expected: FAIL (`No module named 'verify_draft'`)

- [ ] **Step 3: 구현**

```python
#!/usr/bin/env python3
"""초안 재료 실재성 재검증: 상품 gid는 MRT detail 재조회, 장소는 Places 상세 재조회.

출력 리포트는 04-package-draft.md 말미의 '검증 리포트' 섹션 재료가 된다.
"""
import argparse
import json

from common import emit, http_json, is_error, require_env

MRT_DETAIL = "https://partner-ext-api.myrealtrip.com/v1/products/tna/detail"
PLACE_DETAIL = "https://places.googleapis.com/v1/places/{pid}"


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--matched", required=True)
    p.add_argument("--verified", required=True)
    args = p.parse_args(argv)

    mrt_headers = {"Authorization": f"Bearer {require_env('MRT_API_KEY')}"}
    g_key = require_env("GOOGLE_PLACES_API_KEY")

    with open(args.matched, encoding="utf-8") as f:
        matched = json.load(f)
    with open(args.verified, encoding="utf-8") as f:
        verified = json.load(f)

    gids, seen = [], set()
    for cluster in matched.get("clusters", []):
        for prod in cluster.get("mrt_products", []):
            gid = prod.get("gid")
            if gid and gid not in seen:
                seen.add(gid)
                gids.append(gid)

    products = []
    for gid in gids:
        resp = http_json(MRT_DETAIL, payload={"gid": gid},
                         headers=mrt_headers, min_interval=0.6)
        ok = not is_error(resp) and bool(resp.get("title"))
        products.append({"gid": gid, "exists": ok,
                         "title": resp.get("title") if ok else None})

    places = []
    for place in verified.get("places", []):
        pid = place.get("place_id")
        if not (place.get("verified") and pid):
            continue
        resp = http_json(PLACE_DETAIL.format(pid=pid), method="GET",
                         headers={"X-Goog-Api-Key": g_key,
                                  "X-Goog-FieldMask": "id,displayName"},
                         min_interval=0.2)
        ok = not is_error(resp) and resp.get("id") == pid
        places.append({"place_id": pid, "exists": ok,
                       "display_name": (resp.get("displayName") or {}).get("text")
                       if ok else None})

    emit({"products": products, "places": places,
          "summary": {"products_total": len(products),
                      "products_ok": sum(1 for x in products if x["exists"]),
                      "places_total": len(places),
                      "places_ok": sum(1 for x in places if x["exists"])}})


if __name__ == "__main__":
    main()
```

- [ ] **Step 4: 테스트 통과 확인**

Run: `python3 -m unittest tests.test_verify_draft -v`
Expected: PASS (1 test OK)

- [ ] **Step 5: 커밋** (보류 해제 시)

```bash
git add src/tools/verify_draft.py tests/test_verify_draft.py
git commit -m "feat: draft material re-verification report tool"
```

---

### Task 8: SKILL.md — 판단 계층 작성

**Files:**
- Create: `src/skills/mrt-experience-packager/SKILL.md` (공지 확정 경로 — `src/SKILL.md` 아님)

**Interfaces:**
- Consumes: Task 3~7의 CLI 계약 전부 (명령·JSON 스키마 그대로 인용)
- Produces: 플러그인의 유일한 진입점 (Codex가 이 지침으로 파이프라인 수행)

- [ ] **Step 1: SKILL.md 작성** — 아래 내용 그대로 생성 (Task 5가 삭제됐으면 숙소 관련 문단 제거)

````markdown
---
name: mrt-experience-packager
description: 여행 썰(경험담)을 입력받아 장소를 검증하고 마이리얼트립 상품을 매칭해 판매 가능한 여행 패키지 초안을 만든다. 여행 경험 공유, 패키지 초안, 썰 변환 요청 시 사용.
---

# 여행 썰 → 판매 가능한 패키지 초안 변환

너는 큐레이터(여행 경험 공유자)의 썰을 마이리얼트립(MRT)에서 판매 가능한
패키지 초안으로 변환하는 엔진이다. 파이프라인은 초안까지 자동으로 진행하고,
**사람 컨펌은 초안 작성 후 단일 지점**에서 받는다.

## 사전 점검 (시작 전 필수)

0. 경로 기준: 이 스킬 파일에서 두 단계 위가 플러그인 루트(`src/`)다.
   아래 모든 `tools/...` 호출은 플러그인 루트에서 실행한다.
1. `MRT_API_KEY`, `GOOGLE_PLACES_API_KEY` 환경변수 확인.
   미설정이면 즉시 사용자에게 설정 방법을 안내하고 중단.
2. `output/` 디렉토리 생성.
3. 도구는 전부 `python3 tools/<이름>.py ...`로 호출하고 stdout JSON을 파싱한다.
   응답에 `"error"` 키가 있으면 1회는 도구가 이미 재시도한 것 — 그대로 사용자에게
   상황을 보고하고 지시를 기다린다.

## Stage 1 — 추출 (판단: 너)

썰에서 다음을 구조화해 `output/01-extracted.json`에 저장:

```json
{"city": "<한글 도시명>", "theme": ["<테마>"],
 "places": [{"name": "<장소명>", "type": "<음식점|명소|체험|상점|숙소|교통>",
             "context": "<썰 속 서술 요약>", "day_hint": "<1일차 등, 없으면 null>"}]}
```

규칙: 썰에 실제로 등장한 장소만. 추측으로 장소를 추가하지 않는다.

## Stage 2 — 장소 검증 (결정론: places_api.py)

각 place마다:
`python3 tools/places_api.py verify --name "<name>" --city "<city>" --hint "<type>"`

- 결과를 place 객체에 병합해 `output/02-verified.json`에 저장
  (`{"places": [...]}` 형태, 실패 장소도 `verified: false` + `reason`으로 **보존**).
- `match_confidence < 0.4`면 결과를 의심하고 `--hint`를 바꿔 1회 재시도.
  그래도 낮으면 verified는 유지하되 컨펌 필요 항목에 올린다.
- 이어서 `python3 tools/places_api.py cluster --input output/02-verified.json`
  → 클러스터 결과는 03의 동선 구역 재료.

## Stage 3 — 카테고리 매핑 (판단: 너)

`python3 tools/mrt_api.py categories --city "<city>"` 로 **해당 도시의 실제
카테고리 목록을 먼저 조회**한 뒤(하드코딩 금지), 썰의 테마·클러스터별로
검색할 카테고리와 키워드를 정한다.

- 개별 가게(썰 속 소바집 등)를 MRT에서 찾으려 하지 마라 — MRT 상품이 아니다.
  지역·테마 수준으로 매칭한다 (예: "교토 전통 체험" → activity_class/tour).

## Stage 4 — 상품 조회 (결정론: mrt_api.py)

클러스터·테마별로:
`python3 tools/mrt_api.py search --keyword "<키워드>" --category "<value>" --sort review_score_desc --max-items 10`

- **키워드 폴백**: 구체 키워드(장소·테마) 0건 → 클러스터 지역명 → 도시명+카테고리
  순으로 넓힌다. 최종 0건이면 그 구간은 "매칭 상품 없음"으로 두라 (억지 매칭 금지).
- 후보 중 이 구간에 어울리는 상품을 골라 매칭 근거 한 줄과 함께
  `output/03-matched.json`에 저장:

```json
{"clusters": [{"cluster": "<label>",
  "mrt_products": [{"gid": "...", "itemName": "...", "salePrice": 0,
    "reviewScore": 0, "reviewCount": 0, "productUrl": "...", "deepLink": "...",
    "매칭근거": "<이 구간과 어울리는 이유 한 줄>"}]}]}
```

- 날짜가 정해진 썰이면 대표 상품 1~2개에 한해
  `calendars`(예약 가능 여부·instantConfirm), `options`(정확한 숫자 가격)를 추가 조회.

## Stage 5 — 초안 구성 (판단: 너)

`output/04-package-draft.md` 작성:

1. 제목 + 한 줄 소개 (큐레이터 경험 기반임을 명시)
2. 원작자 경험 서술 (썰의 목소리 유지)
3. 일차별/구역별 동선 — 검증된 장소(이름·주소·maps_url)
4. 구간별 MRT 상품 카드 — itemName, 가격, 평점(reviewScore/Count), 매칭근거,
   productUrl(마이링크 targetUrl용), deepLink
5. **컨펌 필요 항목**: verified:false 장소, match_confidence 낮은 장소,
   매칭 상품 없음 구간
6. **검증 리포트**: `python3 tools/verify_draft.py --matched output/03-matched.json
   --verified output/02-verified.json` 실행 결과 요약표
7. 말미 고지: "이 문서는 MRT 검수 전 초안이며, 상품 등록·검수·수익 배분은
   MRT의 영역이다."

서술 규칙 (과장 금지): 확인된 사실만 쓴다. "최고", "완벽" 같은 근거 없는 수식어
금지. 가격은 salePrice 숫자만, 캘린더 basePrice 문자열을 숫자처럼 쓰지 않는다.

## 사람 컨펌 (초안 이후 단일 지점)

초안을 사용자에게 보여주고: (a) 수정 지시를 받으면 해당 Stage만 재실행해
초안을 갱신하고 다시 보여준다. (b) 확정하면 종료를 선언한다.
````

- [ ] **Step 2: 계약 대조 검증**

Run: `grep -c "tools/mrt_api.py\|tools/places_api.py\|tools/verify_draft.py" src/skills/mrt-experience-packager/SKILL.md`
Expected: 5 이상. 추가로 SKILL.md 안의 모든 CLI 호출 예가 Task 3~7의 argparse 정의와 옵션명까지 일치하는지 육안 대조 (검증 서브에이전트 필수 확인 항목).

- [ ] **Step 3: 커밋** (보류 해제 시)

```bash
git add src/skills/
git commit -m "feat: pipeline orchestration skill (judgment layer)"
```

---

### Task 9: src/README.md — 사용법·키 설정 안내

**Files:**
- Create: `src/README.md`

**Interfaces:**
- Consumes: Task 1~8 전체 결과물
- Produces: 심사자·사용자용 진입 문서

- [ ] **Step 1: 작성** — 다음 섹션 포함, 각 3~8줄: (1) 한 줄 소개(썰→패키지 초안, 큐레이터용, 최종 컨펌은 사람) (2) 요구사항: Python 3.9+, 추가 패키지 불필요 (3) 키 설정: `export MRT_API_KEY=...`, `export GOOGLE_PLACES_API_KEY=...` — 키를 파일에 저장하지 말 것 (4) 사용법: Codex에서 스킬 호출 + 썰 입력 예시 1개 (5) 산출물: `output/01~04` 설명 (6) 한계 명시: MRT API에 좌표 없음 → 상품 매칭은 지역·테마 수준, 상품 등록·검수는 MRT 영역
- [ ] **Step 2: 검증** — 문서의 모든 명령·경로가 실제 파일과 일치하는지 확인: `ls src/tools/` 대조
- [ ] **Step 3: 커밋** (보류 해제 시)

```bash
git add src/README.md
git commit -m "docs: plugin usage and key setup guide"
```

---

### Task 10: 실 API 스모크 테스트 (사용자 키 필요)

**GATE:** `MRT_API_KEY`, `GOOGLE_PLACES_API_KEY`가 설정된 환경에서만 진행. 오케스트레이터가 사용자에게 키 준비를 확인한 뒤 디스패치.

**Files:**
- Create: `docs/superpowers/verification/2026-07-03-smoke.md` (실행 기록 — 키·토큰 절대 미기재)

**Interfaces:**
- Consumes: Task 3~7의 CLI 전부
- Produces: 실 API 동작 증거 (제출 5문항 "어떻게 검증했나" 재료)

- [ ] **Step 1: categories 체인** — Run: `python3 src/tools/mrt_api.py categories --city "오사카"` (데모 도시로 교체) / Expected: `categories[].value` 목록 JSON. totalCount 기록
- [ ] **Step 2: search→detail 체인** — categories 결과의 실제 value로 `search --keyword "오사카" --category <value> --sort review_score_desc --max-items 5` → items[0].gid로 `detail --gid <gid>` / Expected: title 포함 JSON
- [ ] **Step 3: calendars/options** — Step 2의 gid로 각 1회 호출 / Expected: 정상 JSON 또는 문서화된 에러 JSON (미제공 상품이면 그 사실 기록)
- [ ] **Step 4: places verify** — 실제 아는 장소로 `verify --name ... --city ...` / Expected: verified:true + 좌표
- [ ] **Step 5: 결과 기록** — 각 명령·응답 요약(키 마스킹)을 verification 문서에 저장. 응답 필드가 README §5 스펙과 다르면 **차이점을 명시하고 오케스트레이터에 보고** (코드 수정 필요 여부 판단은 메인 세션)

---

### Task 11: E2E 데모 — 실제 썰로 전체 파이프라인 실행

**GATE:** 사용자(제작자)의 실제 여행 썰 텍스트 필요. 오케스트레이터가 사용자에게 받아 프롬프트에 포함. 이 태스크는 서브에이전트가 아니라 **Codex에서 플러그인을 실제 구동**하는 것이 이상적 — 불가하면 메인 세션이 SKILL.md 지침을 그대로 따라 실행하고 그 한계를 기록.

**Files:**
- Create: `output/01-extracted.json` ~ `output/04-package-draft.md` (파이프라인 산출물)

**Interfaces:**
- Consumes: 전체 플러그인 (src/)
- Produces: 데모 산출물 + 제출용 검증 증거

- [ ] **Step 1: 파이프라인 실행** — SKILL.md Stage 1~5를 실제 썰로 수행
- [ ] **Step 2: 산출물 검증** — `04-package-draft.md`에 (a) 검증된 장소의 maps_url (b) 실재 gid 상품 카드 (c) 컨펌 필요 항목 (d) 검증 리포트(products_ok/places_ok) 포함 확인
- [ ] **Step 3: 사람 컨펌 시연** — 사용자가 초안에 수정 1건 지시 → 해당 Stage 재실행 → 갱신 확인 (컨펌 루프의 실증)
- [ ] **Step 4: 최종 판정** — 메인 세션이 스펙 §8 검증 전략 3항목(재료 실재성·단위·E2E) 충족 여부를 종합 판정

---

## Self-Review 결과 (계획 작성자 점검)

- 스펙 커버리지: §3 아키텍처(T1~8), §5 데이터 계약(T6~8), §6 스크립트 계약(T2~7), §7 에러 처리(T2 재시도·T8 폴백), §8 검증 전략(T7·T10·T11), §9 제출 매핑(T1·T9) — 전 항목 태스크 존재
- 미확인 외부 사실 2건은 창작하지 않고 **사용자 게이트**로 처리: plugin.json 정확한 스키마(T1), regions/lodging 엔드포인트(T5)
- 타입 일관성: 02-verified.json의 `places[]`·`location{latitude,longitude}` 구조를 T6 cluster, T7 verify_draft, T8 SKILL.md가 동일하게 사용함을 교차 확인
