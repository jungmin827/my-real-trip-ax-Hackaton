# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 프로젝트 개요

조코딩 AX 인재전쟁 해커톤(예선) 제출용 **Codex 플러그인** 프로젝트. 대상 기업은 마이리얼트립(MRT).

**컨셉**: 여행자의 실제 여행 경험(썰)을 자연어로 입력받아 → LLM으로 장소/경험/테마 추출 → 외부 지도 API로 장소 실존 검증 → MRT 조회 API로 지역·테마·카테고리 수준 상품 매칭 → **판매 가능한 여행 패키지 초안**을 산출하는 변환 엔진. 상품 등록·검수·수익 배분은 MRT 영역이며 플러그인 범위 밖(비전으로만 서술, 과장 금지).

README.md가 기획의 단일 진실 소스(source of truth)다. 확정된 사실/결정, 폐기된 대안(§7), 미확인 사항(§8)이 구분되어 기록돼 있으므로 **작업 전 반드시 README를 먼저 읽을 것**. 폐기된 대안(맛집 추천, 커뮤니티 크롤링, 하루 코스 생성 등)으로 되돌아가지 말 것.

## 현재 저장소 상태

아직 플러그인 구현 코드는 없다. 존재하는 것:

- `README.md` — 기획 컨텍스트 문서 (확정 사실·API 스펙·파이프라인·폐기 대안·미확인 사항)
- `log-hooks/` — 제출용 대화 로그 자동 저장 훅
  - `tools/save_log.py` — Stop/SessionEnd 훅이 호출. 대화 트랜스크립트에서 대화 라인만 추려 `logs/<tool>/<session_id>.jsonl`로 저장 (tool = claude-code | codex). 실패해도 항상 exit 0 (세션 차단 금지). stdout에 출력 금지 (Codex가 Stop-hook stdout을 decision으로 파싱).
  - `.claude/settings.json`, `.codex/hooks.json` — 각 도구용 훅 설정

## 제출물 요구사항 (구조 결정 시 준수)

- `submission.zip` = `src/`(플러그인 루트) + `README.md` + `logs/`
- `src/.codex-plugin/plugin.json` 필수
- 스킬 경로는 `src/skills/<이름>/SKILL.md` (공지 확정 구조)
- 동작 구성요소 1개 이상: SKILL.md(판단 로직 — 추출·매핑·초안 구성) + 필요 시 `.mcp.json`/실행 코드(결정론적 부분 — API 호출·페이지네이션·정렬)
- `logs/`의 대화 로그는 편집·발췌 없이 원본 제출 (편집 시 실격)
- API 키·토큰 등 비밀정보를 로그/코드/문서에 절대 남기지 말 것

## MRT API 핵심 주의사항 (실수 유발 지점)

Base URL: `https://partner-ext-api.myrealtrip.com`, 인증: `Authorization: Bearer` (조회/READ 계열만 존재, WRITE 없음)

- **좌표(위경도)는 전 API에 걸쳐 없음** → 지도/거리 계산은 외부 지도 API 의존
- 페이지네이션이 API마다 다름: 숙소 검색은 **page 0-based + `size`**, 투어티켓 검색은 **page 1-based + `perPage`**
- 카테고리 `value`는 도시마다 다름 → **하드코딩 금지**, 매번 `POST /v1/products/tna/categories`로 조회
- 캘린더 `basePrice`는 표시용 문자열 → **파싱 금지**. 숫자 가격은 options의 `salePrice` 사용
- 레이트리밋: categories/search/detail 200/분, calendars 100/분, options 50/분
- 개별 가게(음식점 등) 단위 매칭 시도 금지 — MRT 상품이 아님. 지역·테마·카테고리 수준에서만 매칭

## 설계 원칙

- **결정론적 처리는 코드로**: API 호출, 페이지네이션, 가격·정렬, 레이트리밋
- **판단은 LLM으로**: 썰 의미 추출, 테마→카테고리 매핑, 초안 서술 구성
- "코드로 좁히고 → LLM으로 깊게" (후보를 코드로 줄인 뒤 LLM에 전달)
- 입력 썰이 예시여도 출력 재료(상품 gid·장소)는 실재·검증 가능해야 함

## 확정된 아키텍처 (설계 승인 완료)

핵심 개념은 **여행 계획의 역발상**: 계획 노동을 개인이 아닌 큐레이터의 경험에서 출발시킨다. 큐레이터(경험 공유자)·예비 여행자(소비자)·플랫폼(MRT)이 상생하는 구조에서, 플러그인은 경험 속 장소를 인식하고 위치기반으로 예약 가능 상품을 큐레이션하는 핵심 도구다. **최종 컨펌은 사람.**

확정 결정:
- **1차 사용자**: 큐레이터 중심 (썰 입력 → 패키지 초안 산출). 소비자는 초안의 수혜자로 서술
- **외부 지도 API**: Google Places API (좌표·실존·영업상태 검증, 한글 질의→현지 장소 매칭)
- **구조**: A안 — SKILL.md(판단) + CLI 스크립트(결정론), MCP 서버 없음
- **데모 썰**: 제작자 본인의 실제 로컬 여행 니치 경험 사용

### 파이프라인 (5단계 자동 진행, 사람 컨펌은 초안 작성 후 단일 지점)

```
썰 입력 → [S1 추출(LLM)] → 01-extracted.json
       → [S2 장소 검증(places_api.py)] → 02-verified.json
       → [S3 카테고리 매핑(LLM) + S4 상품 조회(mrt_api.py)] → 03-matched.json
       → [S5 초안 구성(LLM)] → 04-package-draft.md
       → [사람 컨펌: 큐레이터가 초안 검토 → 수정 지시(해당 단계 재실행) → 확정]
```

- 검증 실패 장소는 제외하지 않고 `verified: false`로 표기 → 초안의 "컨펌 필요" 항목으로 표시, 초안 검토 단계에서 사람이 결정
- 중간 산출물은 `output/`에 JSON으로 남김 (검증 근거·추적용 — 컨펌 지점 아님)

### "위치기반"의 정확한 스코프 (과장 금지)

- 썰 속 장소: **완전 위치기반** — Google Places 좌표로 실존 검증 + 동선 클러스터링(일차별/구역별)
- MRT 상품 매칭: **지역·테마 수준** — 좌표 매칭 불가(MRT API에 좌표 없음). 동선 클러스터의 지역명·테마를 키워드로 간접 반영

### tools/ 스크립트 계약

- `mrt_api.py` 서브커맨드: `categories`(도시별 카테고리·필수 선행 호출), `search`, `detail`, `options`, `calendars`, `lodging`. 모든 출력 JSON(stdout)
- 페이지네이션 차이(숙소 0-based/`size` vs 투어 1-based/`perPage`)·레이트리밋·`basePrice` 파싱 금지 규칙은 스크립트 내부에 내장 — LLM에 맡기지 않음
- `places_api.py`: 장소 실존·좌표·영업상태 검증
- API 키는 환경변수(`MRT_API_KEY`, `GOOGLE_PLACES_API_KEY`)로만 주입
- search `keyword` 선택은 LLM 판단 + 폴백 전략(구체 키워드 → 지역명 → 도시+카테고리 순 확대)
