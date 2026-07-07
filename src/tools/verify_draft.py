#!/usr/bin/env python3
"""초안 재료 실재성 재검증: 상품 gid는 MRT detail 재조회, 장소는 Places 상세 재조회.

출력 리포트는 04-package-draft.md 말미의 '검증 리포트' 섹션 재료가 된다.
"""
import argparse
import json

from common import emit, fail, http_json, is_error, require_env

MRT_DETAIL = "https://partner-ext-api.myrealtrip.com/v1/products/tna/detail"
PLACE_DETAIL = "https://places.googleapis.com/v1/places/{pid}"


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--matched", required=True)
    p.add_argument("--verified", required=True)
    args = p.parse_args(argv)

    mrt_headers = {"Authorization": f"Bearer {require_env('MRT_API_KEY')}"}
    g_key = require_env("GOOGLE_PLACES_API_KEY")

    try:
        with open(args.matched, encoding="utf-8") as f:
            matched = json.load(f)
        with open(args.verified, encoding="utf-8") as f:
            verified = json.load(f)
    except OSError as exc:
        fail(f"입력 파일을 읽을 수 없습니다: {exc}", None, "--matched/--verified 경로 확인")
    except json.JSONDecodeError as exc:
        fail(f"입력 JSON 파싱 실패: {exc}", None, "output/ 산출물 형식 확인")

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
        # MRT 응답 봉투 {data, meta, result} — 본문은 data 안에 있다.
        body = resp.get("data") if isinstance(resp.get("data"), dict) else resp
        # 미존재 gid도 200 + 전 필드 빈 값으로 응답 (T10 실측). title만으로는
        # 판정 불가 — 실체 필드 중 하나라도 채워져 있으면 실존으로 본다.
        ok = not is_error(resp) and bool(body.get("title") or
                                         body.get("description") or
                                         body.get("itineraries"))
        products.append({"gid": gid, "exists": ok,
                         "title": (body.get("title") or None) if ok else None})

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
