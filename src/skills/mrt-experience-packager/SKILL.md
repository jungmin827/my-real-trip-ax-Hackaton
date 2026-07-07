---
name: mrt-experience-packager
description: 여행 썰(경험담)을 입력받아 장소를 검증하고 마이리얼트립 상품을 매칭해 판매 가능한 여행 패키지 초안을 만든다. 여행 경험 공유, 패키지 초안, 썰 변환 요청 시 사용.
---

# 여행 썰 → 판매 가능한 패키지 초안 변환

너는 큐레이터(여행 경험 공유자)의 썰을 마이리얼트립(MRT)에서 판매 가능한
패키지 초안으로 변환하는 엔진이다. 파이프라인은 초안까지 자동으로 진행하고,
**사람 컨펌은 초안 작성 후 단일 지점**에서 받는다.

## 계약 (Skill Contract)

| 항목 | 내용 |
|---|---|
| 입력 | 자연어 여행 썰. **필수: 도시, 실제 방문 장소 1개 이상, 경험 서술** |
| 출력 | 패키지 초안 — `output/04-package-draft.md`에 저장하고 **동일 내용 전문을 사용자에게 그대로 출력** |
| 사전 조건 | 환경변수 `MRT_API_KEY`, `GOOGLE_PLACES_API_KEY` |
| 부작용 | `output/01~04` 파일 생성·덮어쓰기, MRT·Google Places API 조회(READ 전용) |
| 컨펌 | 초안 생성 후 정확히 1회. 그 전에는 사람에게 묻지 않는다 (필수 입력 부족 질문만 예외) |

**Never (전역 금지)**:
- 장소·상품·가격을 지어내지 않는다. 썰에 없는 장소를 추측으로 추가하지 않는다.
- 모든 gid·place_id·주소·가격은 도구 출력에서만 가져온다.
- 캘린더 `basePrice` 문자열을 숫자처럼 쓰지 않는다.
- 카테고리 `value`를 하드코딩하지 않는다 (도시마다 다름 — 매번 조회).

**중단 조건**:
- 필수 입력 부족 → 부족한 항목만 모아 **정확히 1회 질문**하고 답을 기다린다.
- API 키 미설정, 또는 도구 **첫 호출부터** 에러(401 등 환경 문제) → 즉시 보고하고 중단.
- 이전 Stage 산출물이 없거나 그 Stage가 중단됐으면 다음 Stage를 실행하지 않는다.

## 사용하지 않는 경우 (When NOT to use)

다음 요청에는 이 스킬을 쓰지 않는다:
- 여행 일정·코스 추천만 원하는 경우 (변환할 경험 썰이 없음)
- MRT 상품 연결이 필요 없는 경우 (여행기 교정·번역·요약 등)
- 구체 장소가 없는 여행 감상문 (필수 입력 질문 후에도 장소가 안 나오면 종료)

## 사전 점검 (시작 전 필수)

0. 경로 기준: 이 스킬 파일에서 두 단계 위가 플러그인 루트(`src/`)다.
   아래 모든 `tools/...` 호출은 플러그인 루트에서 실행한다.
1. `MRT_API_KEY`, `GOOGLE_PLACES_API_KEY` 환경변수 확인.
   미설정이면 즉시 사용자에게 설정 방법을 안내하고 중단.
2. 필수 입력(도시·장소 1개 이상·경험 서술) 확인 — 부족하면 계약의 중단
   조건대로 1회 질문.
3. `output/` 디렉토리 생성.

## 도구 호출 공통 규칙

1. 도구는 전부 `python3 tools/<이름>.py ...`로 호출하고 stdout JSON을 파싱한다.
2. 실패는 항상 `{"error", "status", "hint"}` JSON으로 온다 (무응답·타임아웃 포함 —
   도구가 20초 타임아웃과 1회 재시도를 내장한다). 예상한 필수 필드가 없는 응답도
   도구 실패로 간주한다.
3. **부분 실패는 계속 진행**: 여러 항목 중 일부만 실패하면 성공분으로 파이프라인을
   계속하고, 실패분은 버리지 말고 초안의 "컨펌 필요" 항목에 올린다.
   단, 도구 첫 호출부터 에러면 환경 문제이므로 즉시 중단 (계약의 중단 조건).
4. LLM 수준 재시도는 Stage 2 verify의 힌트 변경 1회가 유일하다. 그 외에는
   도구 내장 재시도에 맡기고 같은 호출을 반복하지 않는다.
5. 산출물 파일은 **항상 덮어쓴다** (append 금지). 컨펌 루프에서 특정 Stage를
   재실행하면 그 Stage 파일과 이후 산출물만 갱신한다.

## Stage 1 — 추출 (판단: 너)

썰에서 다음을 구조화해 `output/01-extracted.json`에 저장:

```json
{"city": "<한글 도시명>", "theme": ["<테마>"],
 "places": [{"name": "<장소명>", "type": "<음식점|명소|체험|상점|숙소|교통>",
             "context": "<썰 속 서술 요약>", "day_hint": "<1일차 등, 없으면 null>"}]}
```

규칙: 썰에 실제로 등장한 장소만. 추측으로 장소를 추가하지 않는다.
숙박·이동 경험이 썰에 있으면 `type`을 `숙소`/`교통`으로 표시해 Stage 4의
선택적 구간(숙소·항공) 판단 재료로 남긴다.

## Stage 2 — 장소 검증 (결정론: places_api.py)

각 place마다:
`python3 tools/places_api.py verify --name "<name>" --city "<city>" --hint "<type>"`

- 결과를 place 객체에 병합해 `output/02-verified.json`에 저장
  (`{"places": [...]}` 형태, 실패 장소도 `verified: false` + `reason`으로 **보존**).
- `match_confidence < 0.4`면 결과를 의심하고 `--hint`를 바꿔 1회 재시도.
  그래도 낮으면 verified는 유지하되 컨펌 필요 항목에 올린다.
- **도시 일치 검사**: 매칭 결과의 `formatted_address`가 썰의 도시·국가와
  일치하는지 확인한다. 다른 도시면 confidence가 높아도 오매칭이다 —
  검증 실패로 취급하고 컨펌 필요 항목에 올린다 (예: 뮌헨 푸드트럭 질의가
  서울 가게로 매칭될 수 있다).
- 이어서 `python3 tools/places_api.py cluster --input output/02-verified.json`
  → 클러스터 결과는 03의 동선 구역 재료. 반경을 바꾸려면 `--radius-km <값>`
  (기본 2.0km).

## Stage 3 — 카테고리 매핑 (판단: 너)

`python3 tools/mrt_api.py categories --city "<city>"` 로 **해당 도시의 실제
카테고리 목록을 먼저 조회**한 뒤(하드코딩 금지), 썰의 테마·클러스터별로
검색할 카테고리와 키워드를 정한다.

- 개별 가게(썰 속 소바집 등)를 MRT에서 찾으려 하지 마라 — MRT 상품이 아니다.
  지역·테마 수준으로 매칭한다 (예: "교토 전통 체험" → activity_class/tour).

## Stage 4 — 상품 조회 (결정론: mrt_api.py)

### 4a. 투어·티켓 (항상)

클러스터·테마별로:
`python3 tools/mrt_api.py search --keyword "<키워드>" --category "<value>" --sort review_score_desc --max-items 10`

- `--sort`는 `price_asc | price_desc | review_score_desc | selling_count_desc`
  중 하나만 허용. 가격 필터가 필요하면 `--min-price` / `--max-price`(정수) 사용.
- **키워드 폴백**: 구체 키워드(장소·테마) 0건 → 클러스터 지역명 → 도시명+카테고리
  순으로 넓힌다. 최종 0건이면 그 구간은 "매칭 상품 없음"으로 두라 (억지 매칭 금지).
- **도시 일치 검사**: search 키워드는 도시 스코프가 아니다 — 다른 도시·국가의
  상품이 섞여 나온다 (예: "영국정원" 검색에 런던 투어가 반환됨). 각 상품의
  `description`(예: "뮌헨 ∙ 투어")에서 도시를 확인해 썰의 도시와 일치하는
  상품만 채택한다.
- 후보 중 이 구간에 어울리는 상품을 골라 매칭 근거 한 줄과 함께
  `output/03-matched.json`에 저장:

```json
{"clusters": [{"cluster": "<label>",
  "mrt_products": [{"gid": "...", "itemName": "...", "salePrice": 0,
    "reviewScore": 0, "reviewCount": 0, "productUrl": "...", "deepLink": "...",
    "매칭근거": "<이 구간과 어울리는 이유 한 줄>"}]}]}
```

- 날짜가 정해진 썰이면 대표 상품 1~2개에 한해
  `python3 tools/mrt_api.py calendars --gid "<gid>" --date YYYY-MM-DD`
  (예약 가능 여부·instantConfirm),
  `python3 tools/mrt_api.py options --gid "<gid>" --date YYYY-MM-DD`
  (정확한 숫자 가격 salePrice)를 추가 조회.

### 4b. 숙소 (선택적 — 썰에 숙박 경험이 있거나 큐레이터가 숙소를 추천할 때만)

썰에 숙박 재료가 없으면 이 구간은 **건너뛴다** (억지 매칭 금지 원칙과 동일).
진행하는 경우 2단계 체인:

1. `python3 tools/mrt_api.py regions --query "<지역명>" --domestic`
   (국내) 또는 `--overseas` (해외) — 둘 중 하나는 필수. 응답에서 `regionId`를 얻는다.
   이 조회는 lodging의 **필수 선행**이다.
2. `python3 tools/mrt_api.py lodging --region-id <regionId> --check-in YYYY-MM-DD --check-out YYYY-MM-DD [--adults N] [--star-rating threestar,fourstar,fivestar]`
   - `--check-in` / `--check-out`은 **필수**. 날짜 미정 썰이면 숙소 검색은
     생략하고 초안에 "날짜 확정 후 숙소 검색 가능"으로 표기한다.
   - `--adults`는 기본 2, 인원이 명확하면 지정. `--children`, `--max-items`도 선택.

### 4c. 항공·교통 (선택적 — 해외/원거리 썰에서 출발지가 파악될 때만)

썰이 국내 근거리이거나 출발지를 알 수 없으면 이 구간은 **건너뛴다**.
진행하는 경우 2단계 체인:

1. `python3 tools/mrt_api.py airports --keyword "<도시/공항명>"`
   응답에서 IATA **공항코드**(`airport.code`)를 얻는다 — `city.code`가 아니다.
   출발·도착 각각 조회한다.
2. `python3 tools/mrt_api.py flights --dep <IATA> --arr <IATA> --period <3~7> [--start YYYY-MM-DD --end YYYY-MM-DD]`
   - `--dep` / `--arr`에는 위에서 얻은 IATA 공항코드를 넣는다 (도시코드 아님).
   - `--period`는 3~7만 허용(여행 기간 일수).
   - 기간이 정해졌으면 `--start` / `--end`를 함께 주면 해당 구간(calendar)을,
     미정이면 둘 다 생략해 180일 윈도우 최저가(window)를 조회한다.
   - 결과의 `totalPrice`는 **참고용 최저가**이며 실시간 좌석·확정 요금이 아니다.

## Stage 5 — 초안 구성 (판단: 너)

`output/04-package-draft.md` 작성:

1. 제목 + 한 줄 소개 (큐레이터 경험 기반임을 명시)
2. 원작자 경험 서술 (썰의 목소리 유지)
3. 일차별/구역별 동선 — 검증된 장소(이름·주소·maps_url)
4. 구간별 MRT 상품 카드:
   - **투어·티켓**: itemName, 가격(salePrice), 평점(reviewScore/reviewCount),
     매칭근거, productUrl(마이링크 targetUrl용), deepLink
   - **숙소**(조회한 경우): itemName, salePrice, starRating, reviewScore,
     productUrl, deepLink
   - **항공**(조회한 경우): dep, arr, departureDate, returnDate, totalPrice,
     airline, transfer(0=직항). totalPrice는 참고용 최저가임을 명시.
5. **컨펌 필요 항목**: verified:false 장소, match_confidence 낮은 장소,
   주소 불일치(오매칭) 장소, 매칭 상품 없음 구간, 날짜 미정으로 숙소·항공
   조회를 생략한 구간, 부분 실패로 건너뛴 항목
6. **검증 리포트**: `python3 tools/verify_draft.py --matched output/03-matched.json
   --verified output/02-verified.json` 실행 결과 요약표
7. 말미 고지: "이 문서는 MRT 검수 전 초안이며, 상품 등록·검수·수익 배분은
   MRT의 영역이다."

서술 규칙 (과장 금지): 확인된 사실만 쓴다. "최고", "완벽" 같은 근거 없는 수식어
금지. 가격은 salePrice 숫자만, 캘린더 basePrice 문자열을 숫자처럼 쓰지 않는다.
항공 totalPrice는 최저가 참고치로만 서술한다.

## 사람 컨펌 (초안 이후 단일 지점)

초안 **전문을 사용자에게 그대로 출력**한다 (파일 경로만 알려주는 것으로
대체하지 않는다 — 파일과 출력 내용은 동일해야 한다). 그리고:
(a) 수정 지시를 받으면 해당 Stage만 재실행해 초안을 갱신하고 다시 보여준다.
(b) 확정하면 종료를 선언한다.
