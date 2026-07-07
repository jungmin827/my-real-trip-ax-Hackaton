import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__) and
                os.path.join(os.path.dirname(__file__), "..", "src", "tools"))
import verify_draft  # noqa: E402


class VerifyDraftTests(unittest.TestCase):
    def setUp(self):
        os.environ["MRT_API_KEY"] = "k"
        os.environ["GOOGLE_PLACES_API_KEY"] = "k"

    def _write(self, obj):
        f = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False,
                                        encoding="utf-8")
        json.dump(obj, f, ensure_ascii=False)
        f.close()
        return f.name

    def test_report_counts_ok_and_missing(self):
        matched = self._write({"clusters": [
            {"cluster": "A 일대", "mrt_products": [{"gid": "G1"}, {"gid": "G2"}]}]})
        verified = self._write({"places": [
            {"place_id": "P1", "verified": True}, {"verified": False}]})

        def fake_http(url, *, payload=None, headers=None, method="POST", **kw):
            if url.endswith("/v1/products/tna/detail"):
                if payload["gid"] == "G1":
                    # 실제 wire-format: {data, meta, result} 봉투 + title은 빈 문자열일
                    # 수 있음 (T10 실측) — description 등 실체 필드로 실존 판정
                    return {"data": {"gid": "G1", "title": "",
                                     "description": "실재 상품 설명",
                                     "itineraries": []},
                            "meta": {}, "result": {"status": 200, "code": "success"}}
                # 미존재 gid도 404가 아니라 200 + 전 필드 빈 값 (T10 실측)
                return {"data": {"gid": payload["gid"], "title": "",
                                 "description": "", "reviewScore": None,
                                 "itineraries": []},
                        "meta": {}, "result": {"status": 200, "code": "success"}}
            # Places 상세: GET https://places.googleapis.com/v1/places/P1
            return {"id": "P1", "displayName": {"text": "장소1"}}

        buf = io.StringIO()
        with mock.patch.object(verify_draft, "http_json", fake_http), \
             mock.patch("sys.stdout", buf):
            verify_draft.main(["--matched", matched, "--verified", verified])
        out = json.loads(buf.getvalue())
        self.assertEqual(out["summary"],
                         {"products_total": 2, "products_ok": 1,
                          "places_total": 1, "places_ok": 1})
        self.assertFalse(out["products"][1]["exists"])

    def test_missing_matched_emits_error_json(self):
        verified = self._write({"places": []})
        buf = io.StringIO()
        with mock.patch("sys.stdout", buf):
            with self.assertRaises(SystemExit) as cm:
                verify_draft.main(["--matched", "/no/such/file.json",
                                   "--verified", verified])
        self.assertEqual(cm.exception.code, 0)
        out = json.loads(buf.getvalue())
        self.assertIn("error", out)


if __name__ == "__main__":
    unittest.main()
