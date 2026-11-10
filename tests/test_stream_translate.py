"""Streamed translation requests (ported from EasyRead #88).  python -m unittest tests.test_stream_translate"""
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

from easyread import openai_api

MODE = {"name": "ok", "calls": []}


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        MODE["calls"].append(body)
        name = MODE["name"]
        if name == "no-stream" and body.get("stream"):
            msg = json.dumps({"error": {"message": "stream is not supported for this model"}}).encode()
            self.send_response(400)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(msg)))
            self.end_headers()
            self.wfile.write(msg)
            return
        if not body.get("stream"):
            msg = json.dumps({"choices": [{"message": {"content": "whole"}, "finish_reason": "stop"}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(msg)))
            self.end_headers()
            self.wfile.write(msg)
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        events = [{"choices": [{"delta": {"content": "Xin "}}]}, {"choices": [{"delta": {"content": "chào"}}]}]
        cut = name == "drop" and len(MODE["calls"]) == 1
        if not cut:
            events.append({"choices": [{"delta": {}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 3, "completion_tokens": 2}})
        for ev in events:
            self.wfile.write(("data: " + json.dumps(ev) + "\n\n").encode())
        if not cut:
            self.wfile.write(b"data: [DONE]\n\n")


class StreamTranslateTest(unittest.TestCase):
    def setUp(self):
        MODE["calls"].clear()
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.o = {"base_url": f"http://127.0.0.1:{self.srv.server_address[1]}/v1", "model": "m", "api_key": "k", "api": "chat"}

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()

    def test_collects_stream(self):
        MODE["name"] = "ok"
        self.assertEqual(openai_api.complete(self.o, "q", []), "Xin chào")
        self.assertTrue(MODE["calls"][0]["stream"])

    def test_retries_dropped_stream_once(self):
        MODE["name"] = "drop"
        with mock.patch.object(openai_api, "_sleep"):
            self.assertEqual(openai_api.complete(self.o, "q", []), "Xin chào")
        self.assertEqual(len(MODE["calls"]), 2)

    def test_falls_back_when_streaming_unsupported(self):
        MODE["name"] = "no-stream"
        self.assertEqual(openai_api.complete(self.o, "q", []), "whole")
        self.assertFalse(MODE["calls"][-1].get("stream"))

    def test_can_be_disabled(self):
        MODE["name"] = "ok"
        self.assertEqual(openai_api.complete({**self.o, "stream_translate": False}, "q", []), "whole")


if __name__ == "__main__":
    unittest.main()
