"""命令行参数：`--intro n`（不加片头）不能被当成文件路径（2026-11-29 全新目录端到端验证发现）。不需要 Key、模型、ffmpeg。"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from pcut import cli  # noqa: E402


class IntroNo(unittest.TestCase):
    def test_intro_n_means_no_intro(self):
        tmp = Path(tempfile.mkdtemp())
        audio = tmp / "录音.mp3"; audio.write_bytes(b"x")
        ep = tmp / "第1期"
        with mock.patch.object(cli, "LAST", tmp / "last.json"):
            cli.main(["new", str(audio), str(ep), "--intro", "n", "--target", "1", "--rules", "测试",
                      "--hosts", "主持人甲", "--guest", "嘉宾甲"])
        req = json.loads((ep / "本期要求.json").read_text(encoding="utf-8"))
        self.assertEqual(req["intro"], "")
        self.assertEqual(req["intro_name"], "无")


if __name__ == "__main__":
    unittest.main()
