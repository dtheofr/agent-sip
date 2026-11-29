import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from agent_sip import http_utils

SSE = (
    b": comment\n\n"
    b"data: one\n\n"
    b"event: ignored\ndata: two\ndata: lines\n\n"
    b'data:{"k": 1}\r\n\r\n'
    b"data: [DONE]\n\n"
    b"data: after done\n\n"
)


seen: list[tuple[str, dict[str, str], bytes]] = []


class Fake(BaseHTTPRequestHandler):
    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        seen.append((self.path, dict(self.headers), body))
        if self.path == "/json":
            self._send(200, json.dumps({"echo": json.loads(body)}).encode(), "application/json")
        elif self.path == "/form":
            self._send(200, b'{"text": "ok"}', "application/json")
        elif self.path == "/raw":
            self._send(200, b"\x00\x01raw", "audio/wav")
        elif self.path == "/sse":
            self._send(200, SSE, "text/event-stream")
        elif self.path == "/sse-eof":
            self._send(200, b"data: last", "text/event-stream")
        else:
            self._send(500, b"x" * 300, "text/plain")

    def log_message(self, *a):
        pass


class HttpTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = HTTPServer(("127.0.0.1", 0), Fake)
        cls.thread = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.srv.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.thread.join()

    def headers(self) -> dict[str, str]:
        return {k.lower(): v for k, v in seen[-1][1].items()}

    def test_post_json(self):
        out = http_utils.post_json(
            self.base + "/json", {"a": [1, 2]}, timeout=5, label="LLM", api_key="k"
        )
        self.assertEqual(out, {"echo": {"a": [1, 2]}})
        h = self.headers()
        self.assertEqual(h["content-type"], "application/json")
        self.assertEqual(h["authorization"], "Bearer k")

    def test_no_api_key_no_auth_header(self):
        http_utils.post_json(self.base + "/json", {}, timeout=5, label="LLM")
        self.assertNotIn("authorization", self.headers())

    def test_post_raw(self):
        out = http_utils.post(self.base + "/raw", b"{}", "application/json", timeout=5, label="TTS")
        self.assertEqual(out, b"\x00\x01raw")

    def test_post_multipart(self):
        fields = {"model": "m", "language": "fr"}
        out = http_utils.post_multipart(
            self.base + "/form", fields, "a.wav", b"RIFFdata", "audio/wav", timeout=5, label="STT"
        )
        self.assertEqual(out, {"text": "ok"})
        ctype = self.headers()["content-type"]
        self.assertTrue(ctype.startswith("multipart/form-data; boundary="))
        boundary = ctype.split("=", 1)[1]
        body = seen[-1][2]
        self.assertIn(b'name="model"\r\n\r\nm\r\n', body)
        self.assertIn(b'name="language"\r\n\r\nfr\r\n', body)
        self.assertIn(
            b'name="file"; filename="a.wav"\r\nContent-Type: audio/wav\r\n\r\nRIFFdata\r\n', body
        )
        self.assertTrue(body.endswith(f"--{boundary}--\r\n".encode()))

    def test_http_error(self):
        with self.assertRaises(RuntimeError) as cm:
            http_utils.post_json(self.base + "/fail", {}, timeout=5, label="LLM")
        self.assertEqual(str(cm.exception), f"LLM HTTP 500: {b'x' * 200!r}")

    def test_stream_sse(self):
        events = list(
            http_utils.stream_sse(self.base + "/sse", {"stream": True}, timeout=5, label="LLM")
        )
        self.assertEqual(events, ["one", "two\nlines", '{"k": 1}'])
        h = self.headers()
        self.assertEqual(h["accept"], "text/event-stream")
        self.assertEqual(json.loads(seen[-1][2]), {"stream": True})

    def test_stream_sse_eof_without_blank_line(self):
        events = list(http_utils.stream_sse(self.base + "/sse-eof", {}, timeout=5, label="LLM"))
        self.assertEqual(events, ["last"])

    def test_stream_sse_closed_early(self):
        gen = http_utils.stream_sse(self.base + "/sse", {}, timeout=5, label="LLM")
        self.assertEqual(next(gen), "one")
        gen.close()  # must release the connection without error

    def test_stream_sse_http_error(self):
        gen = http_utils.stream_sse(self.base + "/fail", {}, timeout=5, label="LLM")
        with self.assertRaisesRegex(RuntimeError, r"^LLM HTTP 500: "):
            next(gen)


if __name__ == "__main__":
    unittest.main()
