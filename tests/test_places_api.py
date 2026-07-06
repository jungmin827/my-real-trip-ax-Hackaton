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

    def test_cluster_missing_input_emits_error_json(self):
        buf = io.StringIO()
        with mock.patch("sys.stdout", buf):
            with self.assertRaises(SystemExit) as cm:
                places_api.main(["cluster", "--input", "/no/such/file.json"])
        self.assertEqual(cm.exception.code, 0)
        out = json.loads(buf.getvalue())
        self.assertIn("error", out)

    def test_cluster_corrupt_json_emits_error_json(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False,
                                         encoding="utf-8") as f:
            f.write("{ this is not valid json ")
            path = f.name
        buf = io.StringIO()
        with mock.patch("sys.stdout", buf):
            with self.assertRaises(SystemExit) as cm:
                places_api.main(["cluster", "--input", path])
        self.assertEqual(cm.exception.code, 0)
        out = json.loads(buf.getvalue())
        self.assertIn("error", out)


if __name__ == "__main__":
    unittest.main()
