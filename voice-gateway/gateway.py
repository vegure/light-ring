"""Single-device voice relay. Bind only to loopback behind an HTTPS reverse proxy."""
import base64
import hmac
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
import re
import struct
import threading
import time
import wave


MAX_REPLY_FRAMES = 24_000 * 20
SESSION_TTL = 120
PROMPT = (
    "你是 Light Ring 的 AI 语音助手。使用对方的语言，以一两句口语简短作答，"
    "控制在 12 秒以内。听不清就请对方重复。只用语音回答，不演唱或播放音乐。"
    "你无法读取此设备的传感器或控制灯光。"
)


def decode_mulaw(code):
    """G.711 µ-law octet to a signed 16-bit sample."""
    u = code ^ 0xff
    magnitude = (((u & 15) * 8 + 132) << ((u >> 4) & 7)) - 132
    return -magnitude if u & 128 else magnitude


MULAW = [struct.pack("<h", decode_mulaw(i)) for i in range(256)]


def input_message(recording):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav:
        wav.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
        wav.writeframes(b"".join(MULAW[b] for b in recording))
    encoded = base64.b64encode(buf.getvalue()).decode("ascii")
    return {"role": "user", "content": [
        {"type": "input_audio", "input_audio": {"format": "wav", "data": encoded}}
    ]}


def decode_reply(result):
    choice = result["choices"][0]
    audio = choice["message"]["audio"]
    text = audio["transcript"]
    if choice["finish_reason"] != "stop" or not isinstance(text, str) or not text.strip():
        raise ValueError("incomplete reply")
    encoded = base64.b64decode(audio["data"], validate=True)
    with wave.open(io.BytesIO(encoded), "rb") as wav:
        frames = wav.getnframes()
        if not (wav.getnchannels() == 1 and wav.getsampwidth() == 2
                and wav.getframerate() == 24_000 and 0 < frames <= MAX_REPLY_FRAMES):
            raise ValueError("unsupported WAV")
        pcm = wav.readframes(frames + 1)
        if len(pcm) != 2 * frames:
            raise ValueError("invalid PCM length")
    return pcm, text


def complete(messages):
    body = json.dumps({
        "model": os.getenv("OPENAI_AUDIO_MODEL", "gpt-audio-1.5"),
        "modalities": ["text", "audio"],
        "audio": {"voice": os.getenv("OPENAI_AUDIO_VOICE", "alloy"), "format": "wav"},
        "store": False,
        "messages": [{"role": "system", "content": PROMPT}, *messages],
    }).encode()
    conn = http.client.HTTPSConnection("api.openai.com", timeout=20)
    try:
        conn.request("POST", "/v1/chat/completions", body, {
            "Authorization": "Bearer " + os.environ["OPENAI_API_KEY"],
            "Content-Type": "application/json",
        })
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError("upstream status")
        # 20 s of base64 PCM plus space for the JSON envelope and transcript.
        data = response.read(1_500_001)
        if len(data) > 1_500_000:
            raise ValueError("oversized response")
        return decode_reply(json.loads(data))
    finally:
        conn.close()


class Gateway(ThreadingHTTPServer):
    def __init__(self, address, token):
        if not re.fullmatch(r"[A-Za-z0-9_-]{32,128}", token):
            raise ValueError("Set a random LIGHT_RING_TOKEN (32–128 URL-safe characters)")
        self.authorization = b"Bearer " + token.encode("ascii")
        self.lock = threading.Lock()
        self.history = []
        self.session = None
        self.expires = 0
        super().__init__(address, Handler)

    def service_actions(self):
        # serve_forever calls this even when no new requests arrive.
        if self.lock.acquire(blocking=False):
            try:
                if time.monotonic() >= self.expires:
                    self.history.clear()
                    self.session = None
            finally:
                self.lock.release()

    def talk(self, session, recording):
        if self.session != session or time.monotonic() >= self.expires:
            self.history.clear()
        messages = [*self.history, input_message(recording)]
        pcm, transcript = complete(messages)
        # Keep only the last two successful exchanges. No audio IDs or durable storage.
        self.history = [*messages[-3:], {"role": "assistant", "content": transcript}]
        self.session = session
        self.expires = time.monotonic() + SESSION_TTL
        return pcm

    def handle_error(self, request, client_address):
        # Never expose request data, provider errors or credentials in a traceback.
        print("Voice request failed", flush=True)


class Handler(BaseHTTPRequestHandler):
    timeout = 10

    def log_message(self, *args):
        pass

    def reply(self, status, pcm=b""):
        self.send_response(status)
        self.send_header("Connection", "close")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(pcm)))
        if pcm:
            self.send_header("Content-Type", "application/octet-stream")
        self.end_headers()
        self.wfile.write(pcm)

    def do_POST(self):
        if self.path != "/v1/talk":
            return self.reply(404)
        auth = self.headers.get_all("Authorization", [])
        if len(auth) != 1 or not hmac.compare_digest(
                auth[0].encode("latin-1"), self.server.authorization):
            return self.reply(401)
        session = self.headers.get_all("X-Session", [])
        if len(session) != 1 or not re.fullmatch(r"[0-9a-fA-F]{16}", session[0]):
            return self.reply(400)
        if self.headers.get_all("Content-Type") != ["audio/basic"]:
            return self.reply(415)
        sizes = self.headers.get_all("Content-Length", [])
        if "Transfer-Encoding" in self.headers or "Content-Encoding" in self.headers:
            return self.reply(400)
        if len(sizes) != 1 or not re.fullmatch(r"[0-9]{1,5}", sizes[0]):
            return self.reply(400)
        n = int(sizes[0])
        if not 2_000 <= n <= 64_000:
            return self.reply(413 if n > 64_000 else 400)
        if not self.server.lock.acquire(blocking=False):
            return self.reply(429)
        try:
            recording = self.rfile.read(n)
            if len(recording) != n:
                return self.reply(400)
            pcm = self.server.talk(session[0], recording)
        except TimeoutError:
            return self.reply(504)
        except (OSError, http.client.HTTPException, ValueError, KeyError, IndexError,
                TypeError, wave.Error, EOFError, struct.error):
            return self.reply(502)
        finally:
            self.server.lock.release()
        self.reply(200, pcm)


if __name__ == "__main__":
    if not os.getenv("OPENAI_API_KEY", "").strip():
        raise SystemExit("Set OPENAI_API_KEY on the gateway host")
    with Gateway(("127.0.0.1", 8787), os.getenv("LIGHT_RING_TOKEN", "")) as gateway:
        gateway.serve_forever()
