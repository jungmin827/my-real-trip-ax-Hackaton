# MRT Codex 플러그인 설계 문서 — 여행 썰 → 판매 가능한 패키지 초안 변환 엔진

- 작성일: 2026-07-03
- 상태: 설계 승인 완료 (사용자 승인), 구현 착수 전
- 상위 컨텍스트: 저장소 루트 `README.md` (기획 단일 진실 소스), `CLAUDE.md`

---

## 1. 핵심 개념 — 여행 계획의 역발상

여행 준비는 항상 개인의 기획(루트 설계 → 상품 검색 → 리뷰 판단 → 예약)에서 시작하며, 이는 선택과 리서치의 노동이다. 반면 사람들은 유튜브·블로그 등 **타인의 경험**에서 여행 동기를 얻는다.

이 플러그인은 출발점을 뒤집는다: **큐레이터(경험 공유자)의 실제 여행 썰**에서 시작해, 그 경험에 녹아 있는 장소·동선을 인식하고, 어울리는 예약·티켓·교통 상품을 큐레이션한 **판매 가능한 패키지 초안**을 만든다. 예비 여행자(소비자)는 계획 부담 없이 검증된 경험을 그대로 따라갈 수 있다.

- 생태계 구조: 큐레이터 — 예비 여행자 — 플랫폼(MRT)의 상생. 플러그인은 이 생태계의 **입력 도구(초안 변환 엔진)**.
- 상품 등록·검수·수익 배분은 MRT 영역 (플러그인 범위 밖, 비전으로만 서술 — 과장 금지).
- **최종 컨펌은 사람**: 파이프라인은 초안 작성까지 자동으로 진행하고, 완성된 초안을 큐레이터가 검토·수정 지시·확정한다. 컨펌 지점은 초안 이후 단일 지점.

## 2. 확정 결정 사항

| 항목 | 결정 | 근거 |
|---|---|---|
| 1차 사용자 | 큐레이터 중심 (썰 입력 → 초안 산출) | 파이프라인 단일화, 데모 명확성, README §6 정합 |
| 외부 지도 API | Google Places API (New) | 해외 POI 커버리지·한글 질의→현지 장소 매칭 최강 |
| 플러그인 구조 | SKILL.md + CLI 스크립트 (MCP 서버 없음) | 단순성·디버깅 용이·해커톤 기간 내 완성도 최상 |
| 데모 썰 | 제작자 본인의 실제 로컬 여행 니치 경험 | "지어낸 사적 경험" 리스크 없음, 근거 정합성 최강 |

## 3. 아키텍처

```
[큐레이터의 썰 (자연어)]
        │
        ▼
┌─ SKILL.md (판단 계층 — LLM) ──────────────────────────┐
│  Stage 1  추출: 썰 → 장소·경험·테마·도시 구조화        │
│  Stage 3  매핑: 테마 → MRT 카테고리 판단               │
│  Stage 5  구성: 검증된 재료 → 패키지 초안 서술          │
└──────────────┬────────────────────────────────────────┘
               │ 셸 호출 (JSON in/out)
┌─ tools/ (결정론 계층 — Python, 표준 라이브러리만) ─────┐
│  places_api.py  Stage 2: 장소 실존·좌표·영업상태 검증   │
│  mrt_api.py     Stage 4: categories→search→detail 등   │
│                 (페이지네이션·레이트리밋·정렬 내장)      │
└──────────────┬────────────────────────────────────────┘
               ▼
output/ 중간 산출물 (검증 근거·추적용 — 자동 진행, 컨펌 지점 아님)
  01-extracted.json → 02-verified.json → 03-matched.json
               ▼
[04-package-draft.md — 판매 가능한 패키지 초안 + 검증 리포트]
               ▼
[사람 컨펌: 큐레이터가 초안 검토 → 수정 지시(해당 단계 재실행) → 확정]
```

역할 분담 원칙 (README §6): 결정론적 처리(API 호출·페이지네이션·정렬·레이트리밋)는 코드, 판단(의미 추출·카테고리 매핑·서술 구성)은 LLM. "코드로 좁히고 → LLM으로 깊게."

## 4. "위치기반"의 정확한 스코프 (과장 방지)

MRT API에는 좌표(위경도)가 전 API에 걸쳐 없다. 따라서 "위치기반"은 두 계층으로 분리한다.

| 계층 | 위치기반 가능 여부 | 방법 |
|---|---|---|
| 썰 속 장소 (음식점·상점·명소) | 완전 위치기반 | Google Places로 좌표·실존·영업상태 검증, 좌표 기반 동선 클러스터링(일차별/구역별 그룹핑) |
| MRT 상품 매칭 | 지역·테마 수준 | 도시 + 카테고리 + 키워드 검색. 동선 클러스터의 지역명·테마를 키워드로 사용해 근접성을 간접 반영 |

개별 가게(음식점 등) 단위의 MRT 상품 매칭은 시도하지 않는다 (MRT 상품이 아님). 이 한계와 우회 방식을 제출물에 명시한다.

## 5. 파이프라인 데이터 계약

1. **입력**: 큐레이터가 썰을 자유 서술 (파일 또는 대화).
2. **`output/01-extracted.json`** (S1, LLM):
   `{city, theme[], places[{name, type(음식점/명소/체험 등), context(썰 속 서술), day_hint}]}`
3. **`output/02-verified.json`** (S2, places_api.py): 각 place에
   `{place_id, location{lat,lng}, display_name, formatted_address, business_status, match_confidence, verified: true|false, 실패사유?}` 부가.
   검증 실패 장소는 **제외하지 않고 `verified: false`로 표기** → 초안에 "컨펌 필요" 항목으로 표시되어 초안 검토 단계에서 사람이 결정.
4. **`output/03-matched.json`** (S3 LLM 매핑 + S4 mrt_api.py): 동선 클러스터별
   `{cluster, mrt_products[{gid, itemName, salePrice, reviewScore, reviewCount, productUrl, deepLink, 매칭근거}]}`
5. **`output/04-package-draft.md`** (S5, LLM): 원작자 경험 서술 + 일차별 동선(검증된 장소) + 구간별 MRT 상품 카드(마이링크용 productUrl 포함) + "MRT 검수 전 초안" 명시 + 검증 리포트(§8) + **컨펌 필요 항목 목록**(검증 실패 장소, 매칭 공백 구간).
6. **사람 컨펌 (초안 이후 단일 지점)**: 큐레이터가 초안을 검토하고 수정을 지시하면 스킬이 해당 단계만 재실행해 초안을 갱신, 큐레이터가 확정하면 종료.

## 6. 스크립트 인터페이스 계약

공통: 표준 라이브러리만 사용(pip install 불필요), 출력 JSON(stdout), 진단 stderr, 비정상 종료 없음. API 키는 환경변수로만 주입 (`MRT_API_KEY`, `GOOGLE_PLACES_API_KEY`) — 코드·로그·문서에 절대 미기재.

### 6-1. `tools/places_api.py` (Google Places API New, Text Search)

```
verify --name <장소명> --city <도시> [--hint <유형힌트>]
→ {query, verified, place_id, display_name, formatted_address,
   location{lat,lng}, business_status, types[], rating?, match_confidence}

cluster --input output/02-verified.json
→ {clusters: [{label(구역명), places[], centroid}]}   # verified=true만, 단순 거리 기반
```

- `verify`는 `이름 + 도시` 텍스트 질의 → 이름 유사성 신뢰도는 `match_confidence`로 반환, 판정은 LLM/사람 몫.

### 6-2. `tools/mrt_api.py`

Base URL `https://partner-ext-api.myrealtrip.com`, `Authorization: Bearer $MRT_API_KEY`.

| 서브커맨드 | API | 비고 |
|---|---|---|
| `categories --city <한글도시>` | `POST /v1/products/tna/categories` | **매 실행 필수 선행 호출** — 카테고리 value는 도시마다 다름, 하드코딩 금지 |
| `search --keyword ... [--category] [--sort]` | `POST /v1/products/tna/search` | 정렬: `review_score_desc` / `selling_count_desc` |
| `detail --gid ...` | `POST /v1/products/tna/detail` | 일부 연동 상품은 상세 미제공 가능 |
| `options --gid ... --date YYYY-MM-DD` | `POST /v1/products/tna/options` | 숫자 가격은 여기 `salePrice`만 사용 |
| `calendars --gid ... --date ...` | `POST /v1/products/tna/calendars` | `basePrice`는 표시용 문자열 — **파싱 금지** |
| `regions --query <도시/지역명>` | 공항/지역/카테고리 메타 조회 | `regions[].regionId` 획득 (README §5-1) — `lodging`의 선행 호출 |
| `lodging --region-id ...` | 숙소 검색 | README §5-2, regionId는 `regions`로 조회 |

스크립트 내장 규칙 (LLM에 맡기지 않음):
- 페이지네이션 차이 흡수: 숙소 **0-based/`size`** vs 투어 **1-based/`perPage`** → 통일 인터페이스로 래핑
- 레이트리밋: categories/search/detail 200/분, calendars 100/분, options 50/분 — 호출 간 최소 간격 제어
- 공통 옵션 `--max-items N` (기본 10): 상위 정렬 결과만 반환해 토큰 관리

## 7. 에러 처리

| 상황 | 처리 |
|---|---|
| 장소 검증 실패 | 파이프라인 중단 없이 `verified: false` + 사유 기록 → 초안의 "컨펌 필요" 항목으로 표시, 초안 검토 단계에서 사람이 결정 |
| MRT 검색 0건 | 키워드 폴백: 구체 장소·테마 키워드 → 구역(클러스터) 지역명 → 도시명+카테고리 순 확대. 최종 0건이면 해당 구간은 **"매칭 상품 없음"으로 정직하게 표기** (억지 매칭 금지) |
| API 4xx/5xx·타임아웃 | 스크립트가 `{error, status, hint}` JSON 반환 → 스킬이 1회 재시도 또는 사용자 보고. 429는 대기 후 재시도 |
| 키 미설정 | 명확한 안내 메시지, 스킬이 파이프라인 시작 전 사전 점검 |
| detail 미제공 상품 | search 응답 필드만으로 상품 카드 구성 |

## 8. 검증 전략 (제출 5문항 "어떻게 검증했나"의 근거)

1. **재료 실재성 검증 (핵심)**: 초안의 모든 상품 gid를 `detail` 재조회로, 모든 장소 place_id를 Google Maps URL로 실재 확인. 이 검증을 스크립트/스킬 최종 단계로 자동화하여 **검증 리포트를 초안 말미에 자동 첨부**.
2. **단위 검증**: 각 스크립트를 실 API로 스모크 테스트 (categories→search→detail 체인, 페이지네이션 경계, 레이트리밋 준수).
3. **E2E 데모**: 본인 실제 여행 썰 1건으로 전체 파이프라인 실행. `output/` 산출물 전부와 대화 로그(log-hooks 자동 저장)를 제출물에 포함.

원칙: 입력 썰이 본인 경험이더라도, **출력 재료(상품 gid·장소)는 전부 실재·검증 가능**해야 한다.

## 9. 제출물 구조 매핑

```
submission.zip
├─ src/
│  ├─ .codex-plugin/plugin.json   ← 필수 매니페스트
│  ├─ skills/mrt-experience-packager/SKILL.md  ← 판단 계층 (공지 확정 경로)
│  │     (카테고리 매핑 지침, 키워드 폴백, 초안 후 컨펌 절차, 과장 금지 서술 규칙)
│  ├─ tools/mrt_api.py
│  ├─ tools/places_api.py
│  ├─ tools/verify_draft.py
│  └─ README.md                   ← 플러그인 사용법 + 키 설정 안내
├─ README.md                      ← 기획·5문항 답변
└─ logs/                          ← log-hooks 원본 대화 로그 (편집·발췌 금지)
```

## 10. 범위 밖 (하지 않는 것)

- MRT 상품 등록·검수·수익 배분 (WRITE API 없음 — 비전으로만 서술)
- 개별 가게 단위 MRT 상품 매칭
- 소비자용 열람/커스터마이즈 워크플로우 (큐레이터 중심으로 범위 한정)
- MCP 서버 (CLI 스크립트로 대체)
- "도보 N분" 류 정밀 동선 로직 (좌표 기반 단순 클러스터링까지만)
