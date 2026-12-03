"""阿里云百炼 paraformer-v2 转写后端：用本机假服务测 上传临时存储 → 提交异步任务 → 轮询 → 下载结果 → 字级时间戳、
说话人换成名字。不需要 Key、不联网；需要 ffmpeg。
Run:  python -m unittest discover -s tests -v
"""
import io
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from pcut import config, transcribe  # noqa: E402

LOG = []
RESULT = {"transcripts": [{"sentences": [
    {"begin_time": 1000, "end_time": 4000, "text": "大家好，我是小王。", "speaker_id": 0,
     "words": [{"begin_time": 1000, "end_time": 1500, "text": "大家", "punctuation": ""},
               {"begin_time": 1500, "end_time": 2000, "text": "好", "punctuation": "，"}]},
    {"begin_time": 5000, "end_time": 20000, "text": "我是嘉宾老李，今天聊聊再保险。", "speaker_id": 1,
     "words": [{"begin_time": 5000, "end_time": 5400, "text": "我是", "punctuation": ""}]},
    {"begin_time": 21000, "end_time": 23000, "text": "好的谢谢。", "speaker_id": 0, "words": []}]}]}


class FakeDashScope(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _json(self, obj, code=200):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)

    def do_GET(self):
        LOG.append(("GET", self.path, self.headers.get("Authorization")))
        port = self.server.server_address[1]
        if self.path.startswith("/api/v1/uploads?action=getPolicy"):
            if self.headers.get("Authorization") != "Bearer ds-key":
                return self._json({"code": "InvalidApiKey"}, 401)
            return self._json({"data": {"upload_dir": "tmp/dir", "upload_host": f"http://127.0.0.1:{port}/oss",
                                        "oss_access_key_id": "AK", "policy": "P", "signature": "S",
                                        "x_oss_object_acl": "private", "x_oss_forbid_overwrite": "true"}})
        if self.path.startswith("/api/v1/tasks/"):
            self.server.polls += 1
            if self.server.polls < 2:
                return self._json({"output": {"task_status": "RUNNING"}})
            if self.server.fail_task:
                return self._json({"output": {"task_status": "FAILED", "message": "音频格式不支持"}})
            return self._json({"output": {"task_status": "SUCCEEDED", "results": [
                {"subtask_status": "SUCCEEDED", "transcription_url": f"http://127.0.0.1:{port}/result.json"}]}})
        if self.path == "/result.json":
            return self._json(RESULT)
        self._json({}, 404)

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        LOG.append(("POST", self.path, self.headers.get("Authorization"), body[:4000]))
        if self.path == "/oss":
            self.send_response(200); self.end_headers(); return
        if self.path == "/api/v1/services/audio/asr/transcription":
            LOG.append(("HEADERS", self.headers.get("X-DashScope-Async"), self.headers.get("X-DashScope-OssResourceResolve")))
            return self._json({"output": {"task_id": "t1", "task_status": "PENDING"}})
        self._json({}, 404)


@unittest.skipUnless(config.ffmpeg(), "需要 ffmpeg")
class DashScopeBackend(unittest.TestCase):
    def setUp(self):
        LOG.clear()
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), FakeDashScope); self.srv.polls = 0; self.srv.fail_task = False
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.tmp = Path(tempfile.mkdtemp())
        subprocess.run([config.ffmpeg(), "-y", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=25",
                        "-ac", "1", "-ar", "16000", str(self.tmp / "src.wav")], check=True)
        base = f"http://127.0.0.1:{self.srv.server_address[1]}/api/v1"
        self.patches = [mock.patch.object(config, "DASHSCOPE_BASE", base), mock.patch.object(config, "ASR", "auto"),
                        mock.patch.object(config, "_ENV", {}), mock.patch.object(transcribe, "POLL_SEC", 0),
                        mock.patch.dict(os.environ, {"DASHSCOPE_API_KEY": "ds-key"})]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.srv.shutdown()

    def test_full_flow_words_and_speaker_names(self):
        self.assertEqual(transcribe.backend(), "dashscope")
        rep = transcribe.decode(self.tmp / "src.wav", self.tmp)          # 解码不再需要 soundfile
        self.assertAlmostEqual(rep["decoded_sec"], 25.0, delta=0.1)
        req = {"hosts": ["小王"], "guest": "老李"}
        s = transcribe.words(self.tmp, "提示", req)
        self.assertEqual([x["start"] for x in s], [1.0, 5.0, 21.0])
        self.assertEqual([x["spk"] for x in s], ["小王", "老李", "小王"])          # 靠“我是小王”“我是嘉宾老李”认出来
        w = json.loads((self.tmp / "words.json").read_text(encoding="utf-8"))
        self.assertEqual(w[1], {"w": "好，", "s": 1.5, "e": 2.0})
        submit = [x for x in LOG if x[0] == "POST" and x[1].endswith("/transcription")][0]
        body = json.loads(submit[3])
        self.assertEqual(body["model"], "paraformer-v2")
        self.assertTrue(body["input"]["file_urls"][0].startswith("oss://tmp/dir/"))
        self.assertEqual(body["parameters"]["speaker_count"], 2)
        self.assertTrue(body["parameters"]["diarization_enabled"])
        self.assertIn(("HEADERS", "enable", "enable"), LOG)
        upload = [x for x in LOG if x[0] == "POST" and x[1] == "/oss"][0]
        self.assertIn(b'name="key"\r\n\r\ntmp/dir/', upload[3])
        self.assertFalse((self.tmp / "asr_upload.mp3").exists())          # 上传用的临时 mp3 删掉

    def test_cli_transcribe_end_to_end(self):
        """走 cutpost 命令入口（cut-new → transcribe），和同事实际用法一致；在没装任何包的环境里也要能跑。"""
        from cutpost.__main__ import main
        ep = self.tmp / "ep"
        with mock.patch.object(config, "HOME", self.tmp / "home"):
            main(["cut-new", str(self.tmp / "src.wav"), str(ep), "--intro", "n", "--target", "1", "--rules", "x",
                  "--hosts", "小王", "--guest", "老李"])
            main(["transcribe", str(ep)])
        s = json.loads((ep / "work" / "sentences.json").read_text(encoding="utf-8"))
        self.assertEqual([x["spk"] for x in s][:2], ["小王", "老李"])

    def test_self_intro_beats_talk_time(self):
        """片段里主持人话最多：不能按“说得最多是嘉宾”把主持人认成嘉宾（2026-12-03 用真实录音片段测出来的）。"""
        sents = [{"start": 0, "end": 60, "text": "我是你们的老朋友小王，欢迎收听", "sid": 0},
                 {"start": 61, "end": 70, "text": "大家好我是老李", "sid": 1},
                 {"start": 71, "end": 130, "text": "那我们聊聊再保险", "sid": 0}]
        transcribe.name_speakers(sents, ["小王"], "老李")
        self.assertEqual([x["spk"] for x in sents], ["小王", "老李", "小王"])

    def test_no_intro_falls_back_to_talk_time(self):
        sents = [{"start": 0, "end": 5, "text": "欢迎", "sid": 0}, {"start": 6, "end": 60, "text": "说了很多", "sid": 1}]
        transcribe.name_speakers(sents, ["小王"], "老李")
        self.assertEqual([x["spk"] for x in sents], ["小王（按出场顺序推断）", "老李"])

    def test_enroll_phrase_wins(self):
        sents = [{"start": 0, "end": 30, "text": "我是老李", "sid": 0}, {"start": 31, "end": 33, "text": "欢迎", "sid": 1}]
        transcribe.name_speakers(sents, ["小王"], "老李", {"老李": ["我是老李"]})
        self.assertEqual([x["spk"] for x in sents], ["老李", "小王（按出场顺序推断）"])

    def test_task_failure_message(self):
        self.srv.fail_task = True
        transcribe.decode(self.tmp / "src.wav", self.tmp)
        with self.assertRaises(SystemExit) as cm:
            transcribe.words(self.tmp, "提示", {"hosts": ["小王"], "guest": "老李"})
        self.assertIn("音频格式不支持", str(cm.exception))

    def test_bad_key(self):
        transcribe.decode(self.tmp / "src.wav", self.tmp)
        with mock.patch.dict(os.environ, {"DASHSCOPE_API_KEY": "wrong"}), self.assertRaises(SystemExit) as cm:
            transcribe.words(self.tmp, "提示")
        self.assertIn("Key 不对", str(cm.exception))

    def test_no_key_tells_where_to_get_one(self):
        with mock.patch.dict(os.environ, {"DASHSCOPE_API_KEY": "", "CUTPOST_ASR_API_KEY": "", "GROQ_API_KEY": ""}), \
                mock.patch.object(config, "local_whisper_installed", return_value=False), \
                self.assertRaises(SystemExit) as cm:
            transcribe.backend()
        self.assertIn("bailian.console.aliyun.com", str(cm.exception))


class DashScopeDoctor(unittest.TestCase):
    def run_doctor(self, *args, key="ds-key", backend="dashscope"):
        from cutpost.__main__ import main

        output = io.StringIO()
        with mock.patch.object(config, "ASR", backend), \
                mock.patch.object(config, "DASHSCOPE_BASE", "https://dashscope.example/api/v1"), \
                mock.patch.object(config, "DASHSCOPE_ASR_MODEL", "paraformer-v2"), \
                mock.patch.object(config, "dashscope_key", return_value=key), \
                mock.patch.object(config, "asr_api", return_value=("asr-key", "https://asr.example", "asr-model")), \
                mock.patch.object(config, "llm", return_value=("ds-key", "https://dashscope.example", "qwen-max")), \
                mock.patch.object(config, "ffmpeg", return_value="ffmpeg"), \
                redirect_stdout(output), self.assertRaises(SystemExit) as result:
            main(["doctor", *args])
        return result.exception.code, output.getvalue()

    @mock.patch("urllib.request.urlopen")
    def test_offline_doctor_does_not_claim_connectivity_or_use_network(self, urlopen):
        code, output = self.run_doctor("--offline")
        self.assertEqual(code, 0)
        self.assertIn("本地配置检查通过", output)
        self.assertNotIn("百炼上传授权通过", output)
        urlopen.assert_not_called()

    @mock.patch("urllib.request.urlopen")
    def test_online_doctor_checks_policy_without_uploading_audio(self, urlopen):
        response = {"data": {"upload_host": "https://oss.example", "signature": "test-secret"}}
        urlopen.return_value.__enter__.return_value = io.BytesIO(json.dumps(response).encode())
        code, output = self.run_doctor("--online")
        self.assertEqual(code, 0)
        self.assertIn("百炼上传授权通过", output)
        self.assertNotIn("test-secret", output)
        request = urlopen.call_args.args[0]
        self.assertEqual(request.get_method(), "GET")
        self.assertEqual(request.full_url, "https://dashscope.example/api/v1/uploads?action=getPolicy&model=paraformer-v2")
        self.assertIsNone(request.data)
        urlopen.assert_called_once()

    @mock.patch("urllib.request.urlopen")
    def test_online_doctor_reports_dns_error_before_http(self, urlopen):
        urlopen.side_effect = urllib.error.URLError(socket.gaierror(11001, "getaddrinfo failed"))
        code, output = self.run_doctor("--online")
        self.assertEqual(code, 1)
        self.assertIn("DNS 解析失败", output)
        self.assertIn("未收到 HTTP 响应", output)
        self.assertIn(config.NET_BLOCKED_MARK, output)
        self.assertNotIn("可以开始剪", output)
        urlopen.assert_called_once()

    @mock.patch("urllib.request.urlopen")
    def test_online_doctor_distinguishes_authentication_error(self, urlopen):
        urlopen.side_effect = urllib.error.HTTPError("https://dashscope.example", 401, "Unauthorized", {},
                                                    io.BytesIO(b'{"code":"InvalidApiKey"}'))
        code, output = self.run_doctor("--online")
        self.assertEqual(code, 1)
        self.assertIn("HTTP 401", output)
        self.assertIn("接入地域", output)
        self.assertNotIn("DNS 解析失败", output)

    @mock.patch("urllib.request.urlopen")
    def test_online_doctor_does_not_request_policy_when_key_is_missing(self, urlopen):
        code, output = self.run_doctor("--online", key=None)
        self.assertEqual(code, 1)
        self.assertIn("DASHSCOPE_API_KEY", output)
        urlopen.assert_not_called()

    @mock.patch("urllib.request.urlopen")
    def test_doctor_checks_online_by_default(self, urlopen):
        response = {"data": {"upload_host": "https://oss.example"}}
        urlopen.return_value.__enter__.return_value = io.BytesIO(json.dumps(response).encode())
        code, output = self.run_doctor()
        self.assertEqual(code, 0)
        self.assertIn("百炼上传授权通过", output)
        self.assertIn("可以开始剪", output)

    @mock.patch("urllib.request.urlopen")
    def test_doctor_explains_windows_sandbox_10013(self, urlopen):
        err = PermissionError(10013, "以一种访问权限不允许的方式做了一个访问套接字的尝试。")
        urlopen.side_effect = urllib.error.URLError(err)
        code, output = self.run_doctor()
        self.assertEqual(code, 1)
        self.assertIn(config.NET_BLOCKED_MARK, output)
        self.assertIn("不要装本机 whisper", output)
        urlopen.assert_called_once()           # 网络被拦时不白白重试、不等

    @mock.patch("urllib.request.urlopen")
    def test_other_backend_doctor_does_not_touch_dashscope(self, urlopen):
        code, output = self.run_doctor(backend="openai")
        self.assertEqual(code, 0)
        urlopen.assert_not_called()


class NetworkBlocked(unittest.TestCase):
    def test_detects_sandbox_errors(self):
        for r in (socket.gaierror(11001, "getaddrinfo failed"), PermissionError(10013, "x"),
                  "[WinError 10013] 以一种访问权限不允许的方式", "[Errno -3] Temporary failure in name resolution"):
            self.assertTrue(config.net_blocked(r), r)
        self.assertFalse(config.net_blocked("timed out"))

    @mock.patch("time.sleep")
    @mock.patch("urllib.request.urlopen")
    def test_ds_req_fails_fast_without_retry(self, urlopen, sleep):
        urlopen.side_effect = urllib.error.URLError(socket.gaierror(11001, "getaddrinfo failed"))
        with self.assertRaises(RuntimeError) as cm:
            transcribe._ds_req("GET", "https://dashscope.aliyuncs.com/api/v1/x", "k")
        self.assertIn(config.NET_BLOCKED_MARK, str(cm.exception))
        urlopen.assert_called_once(); sleep.assert_not_called()

    @mock.patch("urllib.request.urlopen")
    def test_run_stops_before_asking_questions(self, urlopen):
        from pcut import cli
        urlopen.side_effect = urllib.error.URLError(socket.gaierror(11001, "getaddrinfo failed"))
        ep = Path(tempfile.mkdtemp())
        a = cli.argparse.Namespace(episode=str(ep))
        with mock.patch.object(config, "ASR", "dashscope"), \
                mock.patch.object(config, "dashscope_key", return_value="ds-key"), \
                mock.patch.object(cli, "cmd_new", side_effect=AssertionError("不该开始问问题")), \
                self.assertRaises(SystemExit) as cm:
            cli.cmd_run(a)
        self.assertIn(config.NET_BLOCKED_MARK, str(cm.exception.code))

    @mock.patch("urllib.request.urlopen")
    def test_draft_llm_blocked_message(self, urlopen):
        from cutpost import draft
        urlopen.side_effect = urllib.error.URLError(PermissionError(10013, "x"))
        with mock.patch.object(config, "llm", return_value=("k", "https://dashscope.aliyuncs.com/compatible-mode/v1", "qwen-max")), \
                self.assertRaises(SystemExit) as cm:
            draft.ask_json("hi")
        self.assertIn(config.NET_BLOCKED_MARK, str(cm.exception.code))


class EnvFiles(unittest.TestCase):
    def test_placeholder_in_repo_env_does_not_hide_set_key(self):
        home, repo = Path(tempfile.mkdtemp()), Path(tempfile.mkdtemp())
        (home / ".env").write_text("DASHSCOPE_API_KEY=sk-real\n", encoding="utf-8")
        (repo / ".env").write_text("DASHSCOPE_API_KEY=在这里填你的Key\nCUTPOST_LLM_API_KEY=在这里填你的Key\n", encoding="utf-8")
        with mock.patch.object(config, "HOME", home), mock.patch.object(config, "REPO", repo), \
                mock.patch.dict(os.environ, {"DASHSCOPE_API_KEY": "", "CUTPOST_ENV_FILE": ""}):
            env = config._load_env_files()
        self.assertEqual(env.get("DASHSCOPE_API_KEY"), "sk-real")
        self.assertNotIn("CUTPOST_LLM_API_KEY", env)


class OneKey(unittest.TestCase):
    def test_llm_falls_back_to_qwen_with_dashscope_key(self):
        env = {"DASHSCOPE_API_KEY": "ds-key", "CUTPOST_LLM_API_KEY": "", "PCUT_LLM_API_KEY": "", "DEEPSEEK_API_KEY": ""}
        with mock.patch.dict(os.environ, env), mock.patch.object(config, "_ENV", {}):
            key, base, model = config.llm()
        self.assertEqual((key, model), ("ds-key", "qwen-max"))
        self.assertTrue(base.endswith("/compatible-mode/v1"))

    def test_explicit_llm_key_wins(self):
        env = {"DASHSCOPE_API_KEY": "ds-key", "CUTPOST_LLM_API_KEY": "sk-deepseek"}
        with mock.patch.dict(os.environ, env), mock.patch.object(config, "_ENV", {}):
            self.assertEqual(config.llm()[2], "deepseek-chat")


if __name__ == "__main__":
    unittest.main()
