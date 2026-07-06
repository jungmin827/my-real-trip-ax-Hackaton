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
            # 투어티켓 검색은 page 1-based + perPage 필드(숙소만 size). 계약 잠금.
            assert "perPage" in payload and "size" not in payload, payload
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


class RegionsLodgingTests(unittest.TestCase):
    def setUp(self):
        os.environ["MRT_API_KEY"] = "test-key"

    def test_regions_unwraps_data_envelope(self):
        def fake_http(url, *, payload=None, **kw):
            assert url.endswith("/v1/products/accommodation/region-autocomplete")
            assert payload == {"keyword": "서울", "isDomestic": True}
            return {"data": {"regions": [{"regionId": 178308, "name": "서울",
                                          "type": "CITY"}]},
                    "meta": {}, "result": {"status": 200, "code": "success"}}
        with mock.patch.object(mrt_api, "http_json", fake_http):
            out = run_cli(["regions", "--query", "서울", "--domestic"])
        self.assertEqual(out["regions"][0]["regionId"], 178308)

    def test_lodging_merges_pages_0_based_with_size(self):
        pages = {
            0: {"data": {"items": [{"itemId": 1}, {"itemId": 2}],
                         "totalCount": 3, "page": 0, "size": 2}},
            1: {"data": {"items": [{"itemId": 3}],
                         "totalCount": 3, "page": 1, "size": 2}},
        }
        seen = []
        def fake_http(url, *, payload=None, **kw):
            assert url.endswith("/v1/products/accommodation/search")
            assert "size" in payload and "perPage" not in payload
            assert payload["checkIn"] == "2026-08-01"
            assert payload["adultCount"] == 2
            seen.append(payload["page"])
            return pages[payload["page"]]
        with mock.patch.object(mrt_api, "http_json", fake_http):
            out = run_cli(["lodging", "--region-id", "178308",
                           "--check-in", "2026-08-01", "--check-out", "2026-08-03",
                           "--max-items", "10"])
        self.assertEqual(seen, [0, 1])                    # 0-based 페이지
        self.assertEqual([i["itemId"] for i in out["items"]], [1, 2, 3])
        self.assertEqual(out["totalCount"], 3)

    def test_lodging_propagates_error_json(self):
        def fake_http(url, **kw):
            return {"error": "HTTP 429", "status": 429, "hint": ""}
        with mock.patch.object(mrt_api, "http_json", fake_http):
            out = run_cli(["lodging", "--region-id", "1",
                           "--check-in", "2026-08-01", "--check-out", "2026-08-02"])
        self.assertEqual(out["status"], 429)


if __name__ == "__main__":
    unittest.main()
