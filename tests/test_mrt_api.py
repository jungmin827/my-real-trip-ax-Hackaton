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
        # 실제 wire-format: tna 응답도 {data, meta, result} 봉투 (T10 스모크로 확인)
        pages = {
            1: {"data": {"items": [{"gid": "a"}, {"gid": "b"}],
                         "hasNextPage": True, "totalCount": 3, "perPage": 2},
                "meta": {}, "result": {"status": 200, "code": "success"}},
            2: {"data": {"items": [{"gid": "c"}],
                         "hasNextPage": False, "totalCount": 3, "perPage": 2},
                "meta": {}, "result": {"status": 200, "code": "success"}},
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
            return {"data": {"items": [{"gid": f"g{payload['page']}-{i}"}
                             for i in range(5)],
                             "hasNextPage": True, "totalCount": 100, "perPage": 5},
                    "meta": {}, "result": {"status": 200, "code": "success"}}
        with mock.patch.object(mrt_api, "http_json", fake_http):
            out = run_cli(["search", "--keyword", "교토", "--max-items", "7"])
        self.assertEqual(len(out["items"]), 7)

    def test_search_propagates_error_json(self):
        def fake_http(url, **kw):
            return {"error": "HTTP 500", "status": 500, "hint": ""}
        with mock.patch.object(mrt_api, "http_json", fake_http):
            out = run_cli(["search", "--keyword", "교토"])
        self.assertEqual(out["status"], 500)

    def test_categories_unwraps_envelope(self):
        def fake_http(url, *, payload=None, **kw):
            assert payload == {"city": "오사카"}
            return {"data": {"categories": [{"name": "투어", "value": "tour"}],
                             "totalCount": 10},
                    "meta": {}, "result": {"status": 200, "code": "success"}}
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
            return {"data": {"options": [{"id": 1, "salePrice": 15000}]},
                    "meta": {}, "result": {"status": 200, "code": "success"}}
        with mock.patch.object(mrt_api, "http_json", fake_http):
            out = run_cli(["options", "--gid", "G1", "--date", "2026-08-01"])
        self.assertTrue(captured["url"].endswith("/v1/products/tna/options"))
        self.assertEqual(captured["gid"], "G1")
        self.assertEqual(captured["selectedDate"], "2026-08-01")
        self.assertEqual(out["options"][0]["salePrice"], 15000)

    def test_calendars_passes_baseprice_untouched(self):
        def fake_http(url, *, payload=None, **kw):
            return {"data": {"date": "2026-08", "basePrice": "15,000원~",
                             "blockDates": []},
                    "meta": {}, "result": {"status": 200, "code": "success"}}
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


class FlightAirportsTests(unittest.TestCase):
    def setUp(self):
        os.environ["MRT_API_KEY"] = "test-key"

    def test_airports_sends_keyword_size_and_unwraps_data(self):
        captured = {}
        def fake_http(url, *, payload=None, **kw):
            captured.update(payload); captured["url"] = url
            return {"data": {"airports": [{"airport": {"code": "ICN"},
                                           "city": {"code": "SEL"}}]},
                    "meta": {}, "result": {"status": 200, "code": "success"}}
        with mock.patch.object(mrt_api, "http_json", fake_http):
            out = run_cli(["airports", "--keyword", "인천"])
        self.assertTrue(captured["url"].endswith(
            "/v1/products/flight/airport-autocomplete"))
        self.assertEqual(captured["keyword"], "인천")
        self.assertEqual(captured["size"], 5)               # 기본값
        self.assertEqual(out["airports"][0]["airport"]["code"], "ICN")

    def test_airports_propagates_error_json(self):
        def fake_http(url, **kw):
            return {"error": "HTTP 401", "status": 401, "hint": ""}
        with mock.patch.object(mrt_api, "http_json", fake_http):
            out = run_cli(["airports", "--keyword", "인천"])
        self.assertEqual(out["status"], 401)


class FlightCalendarTests(unittest.TestCase):
    def setUp(self):
        os.environ["MRT_API_KEY"] = "test-key"

    def test_flights_with_dates_uses_calendar_endpoint(self):
        captured = {}
        def fake_http(url, *, payload=None, **kw):
            captured.update(payload); captured["url"] = url
            return {"data": [{"totalPrice": 300000}],
                    "meta": {}, "result": {"status": 200, "code": "success"}}
        with mock.patch.object(mrt_api, "http_json", fake_http):
            out = run_cli(["flights", "--dep", "ICN", "--arr", "KIX",
                           "--period", "5", "--start", "2026-08-01",
                           "--end", "2026-08-31"])
        self.assertTrue(captured["url"].endswith("/v1/products/flight/calendar"))
        # depCityCd/arrCityCd 이름이지만 값은 IATA 공항코드
        self.assertEqual(captured["depCityCd"], "ICN")
        self.assertEqual(captured["arrCityCd"], "KIX")
        self.assertEqual(captured["period"], 5)
        self.assertEqual(captured["startDate"], "2026-08-01")
        self.assertEqual(captured["endDate"], "2026-08-31")
        self.assertEqual(out["source"], "calendar")

    def test_flights_without_dates_uses_window_endpoint(self):
        captured = {}
        def fake_http(url, *, payload=None, **kw):
            captured.update(payload); captured["url"] = url
            return {"data": [{"totalPrice": 300000}],
                    "meta": {}, "result": {"status": 200, "code": "success"}}
        with mock.patch.object(mrt_api, "http_json", fake_http):
            out = run_cli(["flights", "--dep", "ICN", "--arr", "KIX",
                           "--period", "5"])
        self.assertTrue(captured["url"].endswith(
            "/v1/products/flight/calendar/window"))
        self.assertNotIn("startDate", captured)
        self.assertEqual(out["source"], "window")

    def test_flights_sorts_by_total_price_and_truncates(self):
        def fake_http(url, *, payload=None, **kw):
            return {"data": [{"totalPrice": 500000}, {"totalPrice": 100000},
                             {"totalPrice": 300000}],
                    "meta": {}, "result": {"status": 200, "code": "success"}}
        with mock.patch.object(mrt_api, "http_json", fake_http):
            out = run_cli(["flights", "--dep", "ICN", "--arr", "KIX",
                           "--period", "4", "--max-items", "2"])
        self.assertEqual([i["totalPrice"] for i in out["items"]],
                         [100000, 300000])                  # 오름차순·절단
        self.assertEqual(out["dep"], "ICN")
        self.assertEqual(out["arr"], "KIX")
        self.assertEqual(out["period"], 4)

    def test_flights_propagates_error_json(self):
        def fake_http(url, **kw):
            return {"data": {"error": "bad"}} if False else {
                "error": "HTTP 400", "status": 400, "hint": ""}
        with mock.patch.object(mrt_api, "http_json", fake_http):
            out = run_cli(["flights", "--dep", "ICN", "--arr", "KIX",
                           "--period", "3"])
        self.assertEqual(out["status"], 400)

    def test_flights_rejects_period_out_of_range(self):
        with self.assertRaises(SystemExit):
            run_cli(["flights", "--dep", "ICN", "--arr", "KIX", "--period", "8"])

    def test_flights_none_total_price_sorts_last_without_crash(self):
        def fake_http(url, *, payload=None, **kw):
            return {"data": [{"totalPrice": 200000}, {"totalPrice": None},
                             {"totalPrice": 100000}],
                    "meta": {}, "result": {"status": 200, "code": "success"}}
        with mock.patch.object(mrt_api, "http_json", fake_http):
            out = run_cli(["flights", "--dep", "ICN", "--arr", "KIX",
                           "--period", "4"])
        prices = [i["totalPrice"] for i in out["items"]]
        self.assertEqual(prices, [100000, 200000, None])    # None은 뒤로
        self.assertEqual(len(out["items"]), 3)

    def test_flights_rejects_partial_start_end(self):
        # --start만 주고 --end 없으면 조용히 window로 폴백하지 않고 에러 emit
        out = run_cli(["flights", "--dep", "ICN", "--arr", "KIX",
                       "--period", "4", "--start", "2026-08-01"])
        self.assertIn("error", out)


if __name__ == "__main__":
    unittest.main()
