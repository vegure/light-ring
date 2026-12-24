"""Offline contract tests. Neither a working API key nor a microphone is required."""
import base64
import http.client
import io
import json
import os
import struct
import threading
import unittest
from unittest.mock import patch
import wave

import gateway


TOKEN = "a" * 64
SESSION = "1234567890abcdef"
SILENCE = b"\xff" * 2_000


def completion(frames=8, rate=24_000, channels=1, truncate=0):
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setparams((channels, 2, rate, 0, "NONE", "not compressed"))
        wav.writeframes(bytes(2 * channels * frames))
    raw = buffer.getvalue()
    audio = {"transcript": "测试", "data": base64.b64encode(raw[:len(raw)-truncate]).decode()}
    return {"choices": [{"finish_reason": "stop", "message": {"audio": audio}}]}


class AudioTests(unittest.TestCase):
    def test_g711_and_input(self):
        message = gateway.input_message(bytes([0, 0x80, 0x7f, 0xff, 0xfe, 1]))
        data = message["content"][0]["input_audio"]
        self.assertEqual(data["format"], "wav")
        with wave.open(io.BytesIO(base64.b64decode(data["data"])), "rb") as wav:
            self.assertEqual(wav.getparams()[:4], (1, 2, 8000, 6))
            self.assertEqual(wav.readframes(6), struct.pack("<6h", -32124, 32124, 0, 0, 8, -31100))

    def test_wav_bounds(self):
        self.assertEqual(len(gateway.decode_reply(completion(480_000))[0]), 960_000)
        for bad in [completion(0), completion(480_001), completion(rate=16_000),
                    completion(channels=2), completion(truncate=1)]:
            with self.assertRaises(ValueError):
                gateway.decode_reply(bad)

    @patch.dict(os.environ, {"OPENAI_API_KEY": "fake", "OPENAI_AUDIO_MODEL": "test-model"})
    @patch("gateway.http.client.HTTPSConnection")
    def test_upstream_protocol(self, mock):
        conn = mock.return_value
        response = conn.getresponse.return_value
        response.status = 200
        response.read.return_value = json.dumps(completion()).encode()
        self.assertEqual(gateway.complete([gateway.input_message(SILENCE)]), (bytes(16), "测试"))
        mock.assert_called_with("api.openai.com", timeout=20)
        method, url, body, headers = conn.request.call_args.args
        self.assertEqual((method, url), ("POST", "/v1/chat/completions"))
        self.assertEqual(headers["Authorization"], "Bearer fake")
        body = json.loads(body)
        self.assertEqual(body["model"], "test-model")
        self.assertEqual(body["audio"]["format"], "wav")
        self.assertEqual(body["modalities"], ["text", "audio"])
        self.assertFalse(body["store"])
        response.status = 302
        with self.assertRaises(ValueError):
            gateway.complete([])
        response.status = 200
        response.read.return_value = bytes(1_500_001)
        with self.assertRaises(ValueError):
            gateway.complete([])
        self.assertEqual(conn.close.call_count, 3)


class ProtocolTests(unittest.TestCase):
    def setUp(self):
        with self.assertRaises(ValueError):
            gateway.Gateway(("127.0.0.1", 0), "")
        self.server = gateway.Gateway(("127.0.0.1", 0), TOKEN)
        self.addCleanup(self.server.server_close)
        worker = threading.Thread(target=self.server.serve_forever, args=(.01,), daemon=True)
        worker.start()
        self.addCleanup(worker.join, 1)
        self.addCleanup(self.server.shutdown)
        mock = patch("gateway.complete", return_value=(bytes(16), "测试"))
        self.complete = mock.start()
        self.addCleanup(mock.stop)

    def post(self, data=SILENCE, path="/v1/talk", **headers):
        defaults = {"Authorization": "Bearer " + TOKEN, "X-Session": SESSION,
                    "Content-Type": "audio/basic"}
        defaults.update(headers)
        conn = http.client.HTTPConnection(*self.server.server_address, timeout=2)
        try:
            conn.request("POST", path, data, {k: v for k, v in defaults.items() if v is not None})
            response = conn.getresponse()
            return response.status, response.headers, response.read()
        finally:
            conn.close()

    def test_auth_and_validation(self):
        for code, kwargs in [
            (401, {"Authorization": None}), (401, {"Authorization": "Bearer wrong"}),
            (404, {"path": "/other"}), (400, {"X-Session": "bad"}),
            (415, {"Content-Type": "audio/mpeg"}), (400, {"data": SILENCE[:-1]}),
            (413, {"Content-Length": "64001"}), (400, {"Content-Length": "-5"}),
            (400, {"Transfer-Encoding": "chunked"}),
        ]:
            with self.subTest(code=code, kwargs=kwargs):
                self.assertEqual(self.post(**kwargs)[0], code)
        with self.server.lock:
            self.assertEqual(self.post()[0], 429)
        self.complete.assert_not_called()

    def test_success_and_history(self):
        status, headers, pcm = self.post(SILENCE * 32)
        self.assertEqual((status, pcm), (200, bytes(16)))
        self.assertEqual(headers["Content-Type"], "application/octet-stream")
        self.assertEqual(headers["Content-Length"], "16")
        self.assertEqual(headers["Cache-Control"], "no-store")
        for history_len in [3, 5, 5]:
            self.assertEqual(self.post()[0], 200)
            self.assertEqual(len(self.complete.call_args.args[0]), history_len)
        self.assertEqual(self.post(**{"X-Session": "0" * 16})[0], 200)
        self.assertEqual(len(self.complete.call_args.args[0]), 1)
        self.server.expires = 0
        self.server.service_actions()
        self.assertEqual(self.server.history, [])
        self.assertIsNone(self.server.session)

    def test_failed_turn_not_retained(self):
        for error, code in [(ValueError("secret"), 502), (TimeoutError(), 504)]:
            self.complete.side_effect = error
            status, _, body = self.post()
            self.assertEqual((status, body), (code, b""))
            self.assertEqual(self.server.history, [])
        self.complete.side_effect = None
        self.assertEqual(self.post()[0], 200)


if __name__ == "__main__":
    unittest.main()
