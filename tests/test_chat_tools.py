"""API chat tools: the model reads text / page images only when it asks.  python -m unittest tests.test_chat_tools"""
import json
import shutil
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from easyread import chat_tools, openai_api

SEEN = []


def _sse(handler, events):
    handler.send_response(200)
    handler.send_header("Content-Type", "text/event-stream")
    handler.end_headers()
    for ev in events:
        handler.wfile.write(("data: " + json.dumps(ev) + "\n\n").encode())
    handler.wfile.write(b"data: [DONE]\n\n")


class FakeToolAPI(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        SEEN.append(body)
        if len(SEEN) == 1:
            _sse(self, [
                {"choices": [{"delta": {"tool_calls": [{"index": 0, "id": "c1", "function": {"name": "view_page", "arguments": "{\"page\":"}}]}}]},
                {"choices": [{"delta": {"tool_calls": [{"index": 0, "function": {"arguments": " 1}"}}]}}]},
                {"choices": [{"delta": {}, "finish_reason": "tool_calls"}]},
            ])
        else:
            _sse(self, [{"choices": [{"delta": {"content": "Page 1 shows a title."}}]},
                        {"choices": [{"delta": {}, "finish_reason": "stop"}]}])


class ChatToolsTest(unittest.TestCase):
    def test_tool_round_puts_image_in_user_message(self):
        SEEN.clear()
        srv = ThreadingHTTPServer(("127.0.0.1", 0), FakeToolAPI)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        calls = []

        def run_tool(name, args):
            calls.append((name, json.loads(args)))
            return "Original PDF page 1", "data:image/jpeg;base64,AAAA"
        try:
            o = {"base_url": f"http://127.0.0.1:{srv.server_address[1]}/v1", "model": "fake", "api_key": "k", "api": "chat"}
            out = "".join(openai_api.stream_tools(o, "question", threading.Event(), None, [], chat_tools.SPECS, run_tool))
        finally:
            srv.shutdown()
            srv.server_close()
        self.assertEqual(out, "Page 1 shows a title.")
        self.assertEqual(calls, [("view_page", {"page": 1})])
        self.assertIn("tools", SEEN[0])
        msgs = SEEN[1]["messages"]
        self.assertEqual(msgs[1]["tool_calls"][0]["function"]["arguments"], "{\"page\": 1}")
        self.assertEqual(msgs[2]["role"], "tool")
        self.assertIsInstance(msgs[2]["content"], str)  # relays stringify images inside role=tool
        self.assertEqual(msgs[3]["role"], "user")
        self.assertEqual(msgs[3]["content"][1]["type"], "image_url")

    def test_read_and_search_paper(self):
        root = Path(tempfile.mkdtemp())
        try:
            blocks = [{"id": "p1-1", "page": 1, "type": "para", "en": "Alpha beta.", "zh": "Alpha beta (vi)."},
                      {"id": "p2-1", "page": 2, "type": "para", "en": "Gamma delta."}]
            (root / "paper.json").write_text(json.dumps({"blocks": blocks}), encoding="utf-8")
            self.assertIn("Gamma delta.", chat_tools.read_paper(root, 2))
            self.assertNotIn("Alpha", chat_tools.read_paper(root, 2))
            self.assertIn("(translation) Alpha beta (vi).", chat_tools.read_paper(root, 1, 2))
            self.assertIn("p2-1", chat_tools.search_paper(root, "gamma"))
            text, image = chat_tools.run(root, "nope", "{}")
            self.assertIn("Unknown tool", text)
            self.assertIsNone(image)
        finally:
            shutil.rmtree(root)


if __name__ == "__main__":
    unittest.main()
