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
INTERVAL_AUTOCOMPLETE = 0.1   # region-autocomplete: 1,000/분
INTERVAL_LODGING = 2.4        # accommodation search: 50/분 — 보수적


def _headers():
    return {"Authorization": f"Bearer {require_env('MRT_API_KEY')}"}


def cmd_categories(args):
    emit(_unwrap(http_json(f"{BASE}/v1/products/tna/categories",
                           payload={"city": args.city},
                           headers=_headers(), min_interval=INTERVAL_TNA)))


def cmd_search(args):
    items, page, total = [], 1, None
    headers = _headers()
    while len(items) < args.max_items:
        payload = {"keyword": args.keyword, "page": page,
                   "perPage": min(args.max_items, 20)}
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
        data = _unwrap(resp)
        total = data.get("totalCount", total)
        items.extend(data.get("items") or [])
        if not data.get("hasNextPage"):
            break
        page += 1
    emit({"keyword": args.keyword, "category": args.category,
          "totalCount": total, "items": items[: args.max_items]})


def cmd_detail(args):
    emit(_unwrap(http_json(f"{BASE}/v1/products/tna/detail",
                           payload={"gid": args.gid},
                           headers=_headers(), min_interval=INTERVAL_TNA)))


def cmd_options(args):
    emit(_unwrap(http_json(f"{BASE}/v1/products/tna/options",
                           payload={"gid": args.gid, "selectedDate": args.date},
                           headers=_headers(), min_interval=INTERVAL_OPT)))


def cmd_calendars(args):
    # basePrice는 표시용 문자열 — 파싱·가공 없이 그대로 통과시킨다.
    emit(_unwrap(http_json(f"{BASE}/v1/products/tna/calendars",
                           payload={"gid": args.gid, "selectedDate": args.date},
                           headers=_headers(), min_interval=INTERVAL_CAL)))


def _unwrap(resp):
    # 전 MRT API 공통 응답 봉투 {data, meta, result} → data만 반환 (없으면 그대로)
    if isinstance(resp, dict) and isinstance(resp.get("data"), (dict, list)):
        return resp["data"]
    return resp


def cmd_regions(args):
    resp = http_json(f"{BASE}/v1/products/accommodation/region-autocomplete",
                     payload={"keyword": args.query, "isDomestic": args.domestic},
                     headers=_headers(), min_interval=INTERVAL_AUTOCOMPLETE)
    if is_error(resp):
        emit(resp)
        return
    emit(_unwrap(resp))


def cmd_lodging(args):
    items, page, total = [], 0, None
    headers = _headers()
    size = min(args.max_items, 20)
    while len(items) < args.max_items:
        payload = {"regionId": args.region_id, "checkIn": args.check_in,
                   "checkOut": args.check_out, "adultCount": args.adults,
                   "page": page, "size": size}
        if args.children:
            payload["childCount"] = args.children
        if args.star_rating:
            payload["starRating"] = args.star_rating
        resp = http_json(f"{BASE}/v1/products/accommodation/search",
                         payload=payload, headers=headers,
                         min_interval=INTERVAL_LODGING)
        if is_error(resp):
            emit(resp)
            return
        data = _unwrap(resp)
        total = data.get("totalCount", total)
        batch = data.get("items") or []
        items.extend(batch)
        # 숙소 응답엔 hasNextPage가 없음 → 빈 배치·totalCount 도달 시 종료
        if not batch or (total is not None and len(items) >= total):
            break
        page += 1
    emit({"regionId": args.region_id, "totalCount": total,
          "items": items[: args.max_items]})


def cmd_airports(args):
    resp = http_json(f"{BASE}/v1/products/flight/airport-autocomplete",
                     payload={"keyword": args.keyword, "size": args.size},
                     headers=_headers(), min_interval=INTERVAL_AUTOCOMPLETE)
    if is_error(resp):
        emit(resp)
        return
    emit(_unwrap(resp))


def _flight_price_key(item):
    # totalPrice가 없거나 None이면 정렬 뒤로(inf). None을 sorted 키로 넘기면 TypeError.
    price = item.get("totalPrice")
    return price if isinstance(price, (int, float)) else float("inf")


def cmd_flights(args):
    # start/end는 짝으로만 유효 — 한쪽만 지정 시 조용한 window 폴백 대신 명시적 거부.
    if bool(args.start) != bool(args.end):
        emit({"error": "--start와 --end는 함께 지정하거나 둘 다 생략하세요",
              "status": None, "hint": "--start/--end는 함께 지정하세요"})
        return
    # depCityCd/arrCityCd는 이름과 달리 IATA 공항코드(airport.code)를 받는다.
    payload = {"depCityCd": args.dep, "arrCityCd": args.arr, "period": args.period}
    if args.start and args.end:
        payload["startDate"] = args.start
        payload["endDate"] = args.end
        url = f"{BASE}/v1/products/flight/calendar"
        source = "calendar"
    else:
        url = f"{BASE}/v1/products/flight/calendar/window"
        source = "window"
    resp = http_json(url, payload=payload, headers=_headers(),
                     min_interval=INTERVAL_AUTOCOMPLETE)
    if is_error(resp):
        emit(resp)
        return
    data = _unwrap(resp)
    if is_error(data):
        emit(data)
        return
    # data는 캘린더 원소 리스트(숙소와 달리 dict 아님). totalPrice 오름차순 정렬.
    items = sorted(data or [], key=_flight_price_key)
    emit({"dep": args.dep, "arr": args.arr, "period": args.period,
          "source": source, "items": items[: args.max_items]})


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

    o = sub.add_parser("options", help="날짜별 옵션·숫자 가격(salePrice) 조회")
    o.add_argument("--gid", required=True)
    o.add_argument("--date", required=True, metavar="YYYY-MM-DD")
    o.set_defaults(fn=cmd_options)

    cal = sub.add_parser("calendars", help="월 캘린더·예약불가일·instantConfirm 조회")
    cal.add_argument("--gid", required=True)
    cal.add_argument("--date", required=True, metavar="YYYY-MM-DD")
    cal.set_defaults(fn=cmd_calendars)

    r = sub.add_parser("regions", help="숙소 지역 자동완성 (regionId 획득 — lodging 선행)")
    r.add_argument("--query", required=True)
    dom = r.add_mutually_exclusive_group(required=True)
    dom.add_argument("--domestic", dest="domestic", action="store_true",
                     help="국내 지역")
    dom.add_argument("--overseas", dest="domestic", action="store_false",
                     help="해외 지역")
    r.set_defaults(fn=cmd_regions)

    l = sub.add_parser("lodging", help="숙소 검색 (page 0-based/size — 투어와 다름)")
    l.add_argument("--region-id", required=True, type=int)
    l.add_argument("--check-in", required=True, metavar="YYYY-MM-DD")
    l.add_argument("--check-out", required=True, metavar="YYYY-MM-DD")
    l.add_argument("--adults", type=int, default=2)
    l.add_argument("--children", type=int, default=0)
    l.add_argument("--star-rating", help="threestar,fourstar,fivestar 콤마 구분")
    l.add_argument("--max-items", type=int, default=10)
    l.set_defaults(fn=cmd_lodging)

    ap = sub.add_parser("airports", help="공항 자동완성 (IATA airport.code 획득 — flights 선행)")
    ap.add_argument("--keyword", required=True)
    ap.add_argument("--size", type=int, default=5)
    ap.set_defaults(fn=cmd_airports)

    fl = sub.add_parser(
        "flights",
        help="항공 캘린더 최저가 (start/end 지정 시 calendar, 미지정 시 window 180일)")
    # --dep/--arr는 도시코드가 아닌 IATA 공항코드(airports의 airport.code) — API 함정
    fl.add_argument("--dep", required=True, metavar="IATA",
                    help="출발 공항 IATA 코드(예 ICN) — 도시코드 아님")
    fl.add_argument("--arr", required=True, metavar="IATA",
                    help="도착 공항 IATA 코드(예 KIX) — 도시코드 아님")
    fl.add_argument("--period", type=int, required=True, choices=range(3, 8),
                    metavar="3~7", help="여행 기간 일수(3~7)")
    fl.add_argument("--start", metavar="YYYY-MM-DD",
                    help="지정 시 --end와 함께 calendar 엔드포인트 사용")
    fl.add_argument("--end", metavar="YYYY-MM-DD")
    fl.add_argument("--max-items", type=int, default=10)
    fl.set_defaults(fn=cmd_flights)

    args = p.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()
