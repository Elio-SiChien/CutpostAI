"""Step ②: decode check + word-level transcription (faster-whisper) + optional speaker separation (CAM++).

Why faster-whisper word timestamps for the timeline (2026-11-22): FunASR paraformer sentence timestamps drifted
25–40 s on a 1-hour episode, so cuts landed in the wrong place. Whisper word timestamps stayed accurate.
"""
from __future__ import annotations

import json
import os
import subprocess
import time
from pathlib import Path

from . import config


def decode(src: str | Path, work: Path) -> dict:
    """16 kHz mono wav + compare header duration with decoded duration (catches truncated files)."""
    ff, fp = config.ffmpeg(), config.ffprobe()
    if not ff:
        raise SystemExit("找不到 ffmpeg。运行 `cutpost doctor` 看怎么装。")
    work.mkdir(parents=True, exist_ok=True)
    wav = work / "audio16k.wav"
    header = 0.0
    if fp:
        out = subprocess.run([fp, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(src)],
                             capture_output=True, text=True).stdout.strip()
        header = float(out or 0)
    subprocess.run([ff, "-y", "-v", "error", "-i", str(src), "-ac", "1", "-ar", "16000", str(wav)], check=True)
    import soundfile as sf
    info = sf.info(str(wav))
    rep = {"header_sec": round(header, 2), "decoded_sec": round(info.frames / info.samplerate, 2)}
    rep["diff_sec"] = round(rep["decoded_sec"] - header, 2)
    (work / "duration.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")
    if header and abs(rep["diff_sec"]) > 2:
        print(f"⚠️ 文件头时长 {header:.1f}s 和实际解码 {rep['decoded_sec']:.1f}s 差 {rep['diff_sec']}s，以解码为准")
    return rep


def whisper_prompt(req: dict) -> str:
    names = [h.partition("=")[0] for h in req.get("hosts", [])] + [req.get("guest", "")]
    terms = req.get("terms", [])
    return ("以下是普通话播客，简体中文。" + (req.get("show") or "") + "，"
            + "、".join(n for n in names if n) + ("，" + "，".join(terms) if terms else "") + "。")


def _run_whisper(audio, device: str, prompt: str, progress=True):
    from faster_whisper import WhisperModel
    compute = "default" if device == "cuda" else "int8"     # default: 显卡不支持 float16（如 GTX 10 系）时自动选能用的
    model = WhisperModel(config.WHISPER_MODEL, device=device, compute_type=compute, cpu_threads=os.cpu_count() or 4)
    segs, _info = model.transcribe(audio, language="zh", word_timestamps=True, vad_filter=True,
                                   initial_prompt=prompt, beam_size=5, condition_on_previous_text=False)
    words, sents, last_e, t0 = [], [], 0.0, time.time()
    for s in segs:
        # faster-whisper occasionally decodes the same stretch twice (timestamps jump back) — drop the repeat
        if s.start < last_e - 0.5:
            continue
        last_e = max(last_e, s.end)
        sents.append({"start": round(s.start, 2), "end": round(s.end, 2), "text": s.text.strip()})
        for w in s.words or []:
            words.append({"w": w.word.strip(), "s": round(w.start, 2), "e": round(w.end, 2)})
        if progress and len(sents) % 50 == 0:
            print(f"  已转写到 {s.end / 60:.1f} 分钟（{device}，用时 {time.time() - t0:.0f}s）", flush=True)
    return words, sents


CHUNK_SEC = 600          # API 单文件有大小上限（Groq / OpenAI 25 MB）：按 10 分钟切，每段压成约 2.4 MB 的 mp3


def _multipart(fields: list[tuple[str, str]], fname: str, data: bytes) -> tuple[bytes, str]:
    import uuid
    b = "----cutpost" + uuid.uuid4().hex
    out = []
    for k, v in fields:
        out.append(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode("utf-8"))
    out.append(f'--{b}\r\nContent-Disposition: form-data; name="file"; filename="{fname}"\r\n'
               f"Content-Type: audio/mpeg\r\n\r\n".encode("utf-8") + data + b"\r\n")
    out.append(f"--{b}--\r\n".encode("utf-8"))
    return b"".join(out), "multipart/form-data; boundary=" + b


def _api_chunk(path: Path, prompt: str, key: str, base: str, model: str) -> dict:
    import urllib.error
    import urllib.request
    fields = [("model", model), ("language", "zh"), ("prompt", prompt), ("response_format", "verbose_json"),
              ("temperature", "0"), ("timestamp_granularities[]", "segment"), ("timestamp_granularities[]", "word")]
    body, ctype = _multipart(fields, path.name, path.read_bytes())
    url = base.rstrip("/") + "/audio/transcriptions"
    for attempt in range(3):
        req = urllib.request.Request(url, data=body, headers={"Content-Type": ctype, "Authorization": "Bearer " + key})
        try:
            with urllib.request.urlopen(req, timeout=600) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            hint = {401: "Key 不对或已失效", 402: "账户余额不足", 413: "单段音频太大", 429: "请求太频繁或额度用完"}.get(e.code, "")
            if e.code in (429, 500, 502, 503, 504) and attempt < 2:
                time.sleep(20 * (attempt + 1)); continue
            raise RuntimeError(f"语音 API 报错 HTTP {e.code} {hint}（{base}，模型 {model}）") from None
        except urllib.error.URLError as e:
            if attempt < 2:
                time.sleep(10); continue
            raise RuntimeError(f"连不上语音 API {base}：{e.reason}") from None
    raise RuntimeError("语音 API 重试 3 次仍失败")


def _run_api(work: Path, prompt: str):
    """整期切成 10 分钟一段送语音 API，时间戳加回段起点。返回 (words, sentences)。"""
    key, base, model = config.asr_api()
    total = json.loads((work / "duration.json").read_text(encoding="utf-8"))["decoded_sec"]
    tmp = work / "asr_chunks"; tmp.mkdir(exist_ok=True)
    words, sents, last_e, t0 = [], [], 0.0, time.time()
    n = max(1, -(-int(max(total - 0.5, 0)) // CHUNK_SEC))        # 向上取整；最后不足 0.5 秒的尾巴不单独送
    for i in range(n):
        off = i * CHUNK_SEC
        mp3 = tmp / f"chunk_{i:03d}.mp3"
        subprocess.run([config.ffmpeg(), "-y", "-v", "error", "-ss", str(off), "-t", str(CHUNK_SEC), "-i",
                        str(work / "audio16k.wav"), "-ac", "1", "-ar", "16000", "-b:a", "32k", str(mp3)], check=True)
        r = _api_chunk(mp3, prompt, key, base, model)
        for s in r.get("segments") or []:
            a, b, t = off + float(s["start"]), off + float(s["end"]), (s.get("text") or "").strip()
            if not t or a < last_e - 0.5:
                continue
            last_e = max(last_e, b)
            sents.append({"start": round(a, 2), "end": round(b, 2), "text": t})
        for w in r.get("words") or []:
            words.append({"w": (w.get("word") or "").strip(), "s": round(off + float(w["start"]), 2),
                          "e": round(off + float(w["end"]), 2)})
        if not r.get("segments") and (r.get("text") or "").strip():
            raise RuntimeError("语音 API 只返回了文字、没有时间戳（这个服务不支持 verbose_json），剪辑需要时间戳，换一家或用本机转写")
        print(f"  已转写到 {min(total, off + CHUNK_SEC) / 60:.1f} 分钟（语音 API {model}，用时 {time.time() - t0:.0f}s）", flush=True)
        mp3.unlink(missing_ok=True)
    return words, sents


def backend() -> str:
    """'api' 或 'local'。auto：填了语音 API Key 就用 API。"""
    if config.ASR == "api":
        if not config.asr_api()[0]:
            raise SystemExit("CUTPOST_ASR=api 但没填语音 API Key：.env 里填 CUTPOST_ASR_API_KEY=你的Key（见 README“转写用哪个”）。")
        return "api"
    if config.ASR == "local":
        return "local"
    return "api" if config.asr_api()[0] else "local"


def words(work: Path, prompt: str) -> list[dict]:
    """Writes words.json and sentences.json; returns sentences [{start,end,text}]."""
    if backend() == "api":
        try:
            w, s = _run_api(work, prompt)
        except RuntimeError as e:
            import importlib.util
            if config.ASR == "api" or importlib.util.find_spec("faster_whisper") is None:
                raise SystemExit(f"转写失败：{e}")
            print(f"  ⚠️ {e}\n  改用本机 faster-whisper 转写（慢一些）…")
        else:
            (work / "words.json").write_text(json.dumps(w, ensure_ascii=False), encoding="utf-8")
            (work / "sentences.json").write_text(json.dumps(s, ensure_ascii=False, indent=0), encoding="utf-8")
            print(f"  转写完成（语音 API）：{len(s)} 句，{len(w)} 个词")
            return s
    else:
        print("  （没填语音 API Key，用本机 faster-whisper 转写；想更快见 README“转写用哪个”）")
    import soundfile as sf
    # pass a numpy array: faster-whisper's file reader clashes with some PyAV versions (metadata_errors)
    audio, _ = sf.read(str(work / "audio16k.wav"), dtype="float32")
    dev = config.WHISPER_DEVICE
    order = ["cuda", "cpu"] if dev == "auto" else [dev]
    last_err = None
    for d in order:
        try:
            w, s = _run_whisper(audio, d, prompt)
            break
        except Exception as e:  # e.g. cublas64_12.dll missing on a machine without CUDA 12
            last_err = e
            print(f"  {d} 转写失败（{type(e).__name__}: {str(e)[:120]}），换下一个设备")
    else:
        raise SystemExit(f"转写失败：{last_err}")
    (work / "words.json").write_text(json.dumps(w, ensure_ascii=False), encoding="utf-8")
    (work / "sentences.json").write_text(json.dumps(s, ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"  转写完成：{len(s)} 句，{len(w)} 个词")
    return s
