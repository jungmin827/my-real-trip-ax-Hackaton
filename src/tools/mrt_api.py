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
