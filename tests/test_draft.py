"""推文生成的离线测试：不需要 Key，不调大模型（用假的大模型返回值）。

运行：python -m unittest discover -s tests -v      （在仓库根目录）
"""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

for _s in (sys.stdout, sys.stderr):      # Windows 控制台默认编码打不出中文
    try:
        _s.reconfigure(encoding="utf-8")
    except Exception:
        pass
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from cutpost import draft  # noqa: E402

TRANSCRIPT = """主持人A（00:00）：欢迎来到示例节目。
嘉宾C（00:12）：我觉得做研究最重要的是先把问题想清楚，再去找数据。
嘉宾C（01:05）：工具会变，但是把问题拆小的能力不会过时。
"""

FAKE = {
    "topic": "把问题想清楚再动手",
    "intro": ["导语一。", "导语二。"],
    "chapters": [{"time": "00:00", "title": "开场"}, {"time": "1:05", "title": "能力"}, {"time": "bad", "title": "x"}],
    "sections": [{"heading": "1. 先想问题", "paragraphs": ["嘉宾C提到……"]}, {"heading": "", "paragraphs": []}],
    "titles": ["标题一", "标题二", "标题三"],
    "quotes": [{"text": "工具会变，但是把问题拆小的能力不会过时", "time": "01:05"},
               {"text": "这句话嘉宾从来没说过", "time": "02:00"}],
}


class Draft(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        (self.tmp / "文字稿.md").write_text(TRANSCRIPT, encoding="utf-8")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_quotes_verified_and_bad_parts_dropped(self):
        d, dropped = draft.check(json.loads(json.dumps(FAKE)), TRANSCRIPT, [])
        self.assertEqual([q["time"] for q in d["quotes"]], ["01:05"])
        self.assertEqual(len(dropped), 1)
        self.assertEqual([c["time"] for c in d["chapters"]], ["00:00", "1:05"])
        self.assertEqual(len(d["sections"]), 1)

    def test_paragraphs_as_string_are_split(self):
        d = {"topic": "主题", "sections": [{"heading": "1. 甲", "paragraphs": "第一段\n第二段"}], "intro": "导语"}
        out, _ = draft.check(d, "第一段第二段", [])
        self.assertEqual(out["sections"][0]["paragraphs"], ["第一段", "第二段"])

    def test_existing_chapters_win(self):
        (self.tmp / "成品").mkdir()
        (self.tmp / "成品" / "章节.md").write_text("# 章节\n\n- `00:00` **开场白**：概括\n- `12:34` **第二章**：概括\n",
                                                  encoding="utf-8")
        chs = draft.find_chapters(str(self.tmp))
        self.assertEqual(chs, [{"time": "00:00", "title": "开场白"}, {"time": "12:34", "title": "第二章"}])
        d, _ = draft.check(json.loads(json.dumps(FAKE)), TRANSCRIPT, chs)
        self.assertEqual(d["chapters"], chs)

    def test_run_writes_draft_and_renders_with_demo_show(self):
        ep = {"show": str(ROOT / "shows" / "demo"), "ep": 1, "series": "", "hosts": "主持人A",
              "guests": [{"name": "嘉宾C", "photo": "", "fields": [{"label": "方向", "value": "示例"}]}],
              "audio": "", "end_card": ""}
        # 用带 BOM 的 UTF-8 写：Windows 记事本 / PowerShell 存的文件常带 BOM
        (self.tmp / "episode.json").write_text(json.dumps(ep, ensure_ascii=False), encoding="utf-8-sig")
        with mock.patch.object(draft, "ask_json", return_value=json.loads(json.dumps(FAKE))):
            draft.run(str(self.tmp))
        self.assertTrue((self.tmp / "article_draft.json").exists())
        self.assertIn("工具会变", (self.tmp / "推文草稿.md").read_text(encoding="utf-8"))
        html = (self.tmp / "article.html").read_text(encoding="utf-8")
        self.assertIn("把问题想清楚再动手", html)

    def test_no_key_message(self):
        with mock.patch.object(draft, "_config") as cfg:
            cfg.return_value.llm.return_value = (None, "https://api.deepseek.com", "deepseek-chat")
            with self.assertRaises(SystemExit) as e:
                draft.ask_json("x")
        self.assertIn(".env", str(e.exception))


class Config(unittest.TestCase):
    def test_placeholder_key_counts_as_missing(self):
        from pcut import config
        with mock.patch.object(config, "get", side_effect=lambda n, d=None: "在这里填你的Key" if "KEY" in n else d):
            self.assertIsNone(config.llm()[0])


if __name__ == "__main__":
    unittest.main()
