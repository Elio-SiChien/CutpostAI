"""语音 API 转写后端：用本机假服务（兼容 OpenAI /audio/transcriptions 的 verbose_json）测切段、时间戳偏移、去重、出错退回。
不需要 Key、不联网；需要 ffmpeg（同 test_pipeline）。
Run:  python -m unittest discover -s tests -v
"""
import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from pcut import config, transcribe  # noqa: E402

SEEN = []


class FakeASR(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        SEEN.append({"path": self.path, "auth": self.headers.get("Authorization"), "verbose": b"verbose_json" in body,
                     "word": b'name="timestamp_granularities[]"\r\n\r\nword' in body, "mp3": b"audio/mpeg" in body})
        if self.server.fail:
            self.send_response(401); self.end_headers(); return
        n = len(SEEN)
        out = {"text": f"第{n}段", "segments": [{"start": 1.0, "end": 4.0, "text": f"第{n}段第一句"},
                                                {"start": 5.0, "end": 9.5, "text": f"第{n}段第二句"}],
               "words": [{"word": "第", "start": 1.0, "end": 1.3}]}
        data = json.dumps(out, ensure_ascii=False).encode("utf-8")
        self.send_response(200); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)


@unittest.skipUnless(config.ffmpeg(), "需要 ffmpeg")
class ApiBackend(unittest.TestCase):
    def setUp(self):
        SEEN.clear()
        self.srv = HTTPServer(("127.0.0.1", 0), FakeASR); self.srv.fail = False
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.tmp = Path(tempfile.mkdtemp())
        import subprocess
        subprocess.run([config.ffmpeg(), "-y", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=70",
                        "-ac", "1", "-ar", "16000", str(self.tmp / "audio16k.wav")], check=True)
        (self.tmp / "duration.json").write_text(json.dumps({"decoded_sec": 70.0}), encoding="utf-8")
        self.env = mock.patch.dict(os.environ, {"CUTPOST_ASR_API_KEY": "test-key",
                                                "CUTPOST_ASR_BASE_URL": f"http://127.0.0.1:{self.srv.server_address[1]}/v1"})
        self.env.start()

    def tearDown(self):
        self.env.stop(); self.srv.shutdown()

    def test_backend_choice(self):
        with mock.patch.object(config, "_ENV", {}), mock.patch.object(config, "ASR", "auto"), \
                mock.patch.object(config, "dashscope_key", return_value=None):
            self.assertEqual(transcribe.backend(), "openai")          # 没有百炼 Key、有兼容 OpenAI 的 Key
        with mock.patch.dict(os.environ, {"CUTPOST_ASR_API_KEY": "在这里填你的Key"}), \
                mock.patch.object(config, "_ENV", {}), mock.patch.object(config, "ASR", "auto"), \
                mock.patch.object(config, "dashscope_key", return_value=None), \
                mock.patch.object(config, "local_whisper_installed", return_value=False), \
                self.assertRaises(SystemExit) as cm:
            transcribe.backend()                                       # 占位字当没填 → 提示去填 Key
        self.assertIn("DASHSCOPE_API_KEY", str(cm.exception))

    def test_chunks_offsets_and_request(self):
        with mock.patch.object(config, "ASR", "openai"), mock.patch.object(transcribe, "CHUNK_SEC", 30):
            s = transcribe.words(self.tmp, "测试提示")
        self.assertEqual(len(SEEN), 3)                               # 70 秒按 30 秒切 = 3 段
        self.assertTrue(all(x["path"] == "/v1/audio/transcriptions" and x["auth"] == "Bearer test-key"
                            and x["verbose"] and x["word"] and x["mp3"] for x in SEEN))
        self.assertEqual([x["start"] for x in s], [1.0, 5.0, 31.0, 35.0, 61.0, 65.0])
        self.assertEqual(s[2]["text"], "第2段第一句")
        self.assertTrue((self.tmp / "sentences.json").exists() and (self.tmp / "words.json").exists())

    def test_error_in_api_mode_stops_with_chinese_message(self):
        self.srv.fail = True
        with mock.patch.object(config, "ASR", "openai"), self.assertRaises(SystemExit) as cm:
            transcribe.words(self.tmp, "测试提示")
        self.assertIn("Key 不对", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
