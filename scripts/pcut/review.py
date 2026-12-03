"""Step ③b: local review page (review.html). One row per sentence; AI-suggested cuts are struck through with the reason.
Toggle any sentence, preview the finished cut (playback skips deleted parts), autosave. Binds to 127.0.0.1 only.

CutPost AI 改动（2026-12-03）：页面从按块勾选改成逐句审片 + 试听成品 + 自动保存；保存支持逐句（apply_sent_keep）。
"""
from __future__ import annotations

import json
import mimetypes
import os
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .select import SILENCE_FACTOR, keep_ranges

PAGE_FILE = Path(__file__).with_name("review.html")
PAD = 0.04             # same padding select.delete_segments uses around kept stretches


def build_data(plan: dict, sents: list[dict], title: str, intro_sec: float, total_sec: float | None = None) -> dict:
    """Everything the review page needs: one row per sentence, with the block's reason on the block's first row."""
    rows = [{"start": x["start"], "end": x["end"], "spk": x.get("spk", ""), "text": x["text"], "keep": False,
             "ai_keep": False, "g": -1, "head": False, "reason": "", "type": ""} for x in sents]
    blocks = []
    for g, b in enumerate(plan["blocks"]):
        s, e = sents[b["from"]]["start"], sents[b["to"]]["end"]
        ai = bool(b.get("ai_keep", b["keep"]))
        blocks.append({"start": s, "end": e, "sec": e - s, "keep": bool(b["keep"]), "importance": b.get("importance"),
                       "type": b.get("type"), "reason": b.get("reason", ""),
                       "text": "\n".join(f"{x.get('spk', '')}：{x['text']}" for x in sents[b["from"]: b["to"] + 1])})
        for i in range(b["from"], b["to"] + 1):
            rows[i].update(keep=bool(b["keep"]), ai_keep=ai, g=g, type=b.get("type") or "", reason=b.get("reason", ""),
                           head=i == b["from"])
    # 相邻、理由相同、AI 判断相同的小块（上次保存时拆开的）在页面上算一段
    for i in range(1, len(rows)):
        p, c = rows[i - 1], rows[i]
        if c["head"] and c["g"] >= 0 and p["g"] >= 0 and (p["reason"], p["ai_keep"]) == (c["reason"], c["ai_keep"]):
            c["head"] = False
            old = c["g"]
            for r in rows[i:]:
                if r["g"] != old:
                    break
                r["g"] = p["g"]
    chapters = [c for c in plan.get("llm_chapters") or [] if isinstance(c.get("from"), int) and 0 <= c["from"] < len(sents)]
    return {"title": title, "target": plan.get("target_min"), "factor": SILENCE_FACTOR, "intro": intro_sec + 0.5,
            "pad": PAD, "total": total_sec or (sents[-1]["end"] if sents else 0), "notes": plan.get("notes", ""),
            "chapters": chapters, "sentences": rows, "blocks": blocks}


def apply_keep(plan: dict, keep: list[bool]) -> dict:
    """Old block-level save: one bool per block."""
    if len(keep) != len(plan["blocks"]):
        raise ValueError("block count mismatch")
    for b, k in zip(plan["blocks"], keep):
        b.setdefault("ai_keep", b["keep"])
        b["keep"] = bool(k)
    plan["keep"] = keep_ranges(plan["blocks"])
    return plan


def apply_sent_keep(plan: dict, keep: list[bool], n_sent: int) -> dict:
    """Sentence-level save: split blocks wherever the reviewer kept part of a block. Each piece keeps the block's
    type/reason/score and remembers what the AI suggested (ai_keep), so 删减清单 and re-review still make sense."""
    if len(keep) != n_sent:
        raise ValueError("sentence count mismatch")
    keep = [bool(k) for k in keep]
    owner: list[dict | None] = [None] * n_sent
    for b in plan["blocks"]:
        for i in range(b["from"], b["to"] + 1):
            owner[i] = b
    out, i = [], 0
    while i < n_sent:
        j = i
        while j + 1 < n_sent and owner[j + 1] is owner[i] and keep[j + 1] == keep[i]:
            j += 1
        src = owner[i]
        if src is None:
            piece = {"from": i, "to": j, "keep": keep[i], "ai_keep": False, "importance": None, "type": "未分块", "reason": ""}
        else:
            piece = dict(src, **{"from": i, "to": j, "keep": keep[i], "ai_keep": bool(src.get("ai_keep", src["keep"]))})
        out.append(piece)
        i = j + 1
    plan["blocks"] = out
    plan["keep"] = keep_ranges(out)
    return plan


def serve(ep: Path, audio: Path, plan_path: Path, sents: list[dict], title: str, intro_sec: float,
          on_save, port: int = 0, open_browser: bool = True, block: bool = True, total_sec: float | None = None,
          on_rename=None):
    """Start the review server. on_save(plan) is called after every save. Returns (server, url)."""
    done = threading.Event()

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, body: bytes, ctype="application/json; charset=utf-8", extra=None):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def do_GET(self):
            if self.path == "/":
                return self._send(200, PAGE_FILE.read_bytes(), "text/html; charset=utf-8", {"Cache-Control": "no-store"})
            if self.path == "/data":
                plan = json.loads(plan_path.read_text(encoding="utf-8"))
                data = build_data(plan, sents, title, intro_sec, total_sec)
                return self._send(200, json.dumps(data, ensure_ascii=False).encode(), extra={"Cache-Control": "no-store"})
            if self.path == "/audio":
                return self._audio()
            self._send(404, b"{}")

        def _audio(self):
            size = os.path.getsize(audio)
            ctype = mimetypes.guess_type(str(audio))[0] or "application/octet-stream"
            rng = self.headers.get("Range")
            start, end = 0, size - 1
            if rng and rng.startswith("bytes="):
                a, _, b = rng[6:].partition("-")
                start = int(a) if a else max(0, size - int(b))
                end = int(b) if a and b else size - 1
            end = min(end, size - 1, start + 4 * 1024 * 1024 - 1)       # 4 MB per response
            with open(audio, "rb") as f:
                f.seek(start)
                body = f.read(end - start + 1)
            self._send(206 if rng else 200, body, ctype,
                       {"Accept-Ranges": "bytes", "Content-Range": f"bytes {start}-{end}/{size}"})

        def do_POST(self):
            n = int(self.headers.get("Content-Length", 0))
            if self.path == "/rename":            # 整期改说话人名字：改内存里的句子，再交给 on_rename 写盘
                try:
                    body = json.loads(self.rfile.read(n))
                    old, new = str(body.get("old", "")), str(body.get("new", "")).strip()
                    if not new or len(new) > 40:
                        raise ValueError("名字不能为空，也别太长")
                    for x in sents:
                        if x.get("spk", "") == old:
                            x["spk"] = new
                    if on_rename:
                        on_rename(sents, old, new)
                except Exception as e:
                    return self._send(400, json.dumps({"error": str(e)}, ensure_ascii=False).encode())
                return self._send(200, b'{"ok":true}')
            if self.path not in ("/save", "/done"):
                return self._send(404, b"{}")
            try:
                body = json.loads(self.rfile.read(n))
                plan = json.loads(plan_path.read_text(encoding="utf-8"))
                if "sent_keep" in body:
                    plan = apply_sent_keep(plan, body["sent_keep"], len(sents))
                else:
                    plan = apply_keep(plan, body["keep"])
                if self.path == "/done":          # 自动保存只存进度；点了“完成审片”才算审过
                    plan["reviewed"] = True
                plan_path.write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
                on_save(plan)
            except Exception as e:  # report, don't crash the server
                return self._send(400, json.dumps({"error": str(e)}).encode())
            self._send(200, b'{"ok":true}')
            if self.path == "/done":
                done.set()

    srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    url = f"http://127.0.0.1:{srv.server_address[1]}/"
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    if open_browser:
        webbrowser.open(url)
    if block:
        print(f"审片页面已在浏览器打开：{url}\n（没自动打开就复制这个地址到浏览器）审完点右上角“完成审片”，这边会自动继续。", flush=True)
        try:
            done.wait()
        except KeyboardInterrupt:
            pass
        srv.shutdown()
    return srv, url
