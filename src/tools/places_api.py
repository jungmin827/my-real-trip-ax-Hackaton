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

from common import emit, fail, http_json, is_error, require_env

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
    try:
        with open(args.input, encoding="utf-8") as f:
            data = json.load(f)
    except OSError as exc:
        fail(f"입력 파일을 읽을 수 없습니다: {exc}", None, "--input 경로 확인")
    except json.JSONDecodeError as exc:
        fail(f"입력 JSON 파싱 실패: {exc}", None, "02-verified.json 형식 확인")
    verified = [p for p in data.get("places", [])
                if p.get("verified") and p.get("location")]
    clusters = []
    for place in verified:
        home = None
        for c in clusters:
            # first-fit: 반경 내 첫 클러스터에 배정 (nearest-fit 아님, 의도된 단순화)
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
