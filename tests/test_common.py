# tests/test_common.py
import io
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src", "tools"))
import common  # noqa: E402


class FakeHTTPError(Exception):
    pass


class CommonTests(unittest.TestCase):
    def test_is_error(self):
        self.assertTrue(common.is_error({"error": "x"}))
        self.assertFalse(common.is_error({"items": []}))

    def test_require_env_missing_exits_zero_with_json(self):
        buf = io.StringIO()
        with mock.patch.dict(os.environ, {}, clear=True), \
             mock.patch("sys.stdout", buf), self.assertRaises(SystemExit) as ctx:
            common.require_env("MRT_API_KEY")
        self.assertEqual(ctx.exception.code, 0)
        out = json.loads(buf.getvalue())
        self.assertIn("MRT_API_KEY", out["error"])

    def test_http_json_retries_on_429_then_returns_error_dict(self):
        import urllib.error
        err = urllib.error.HTTPError("http://x", 429, "Too Many", {}, io.BytesIO(b"slow down"))
        calls = []
        def fake_urlopen(req, timeout=0):
            calls.append(1)
            raise err
        with mock.patch("urllib.request.urlopen", fake_urlopen), \
             mock.patch("time.sleep"):
            resp = common.http_json("http://x", payload={}, retries=1)
        self.assertEqual(len(calls), 2)          # 최초 1회 + 재시도 1회
        self.assertTrue(common.is_error(resp))
        self.assertEqual(resp["status"], 429)


if __name__ == "__main__":
    unittest.main()
