"""Step ②: decode check + word-level transcription + speaker labels.

转写后端（CutPost 改动 2026-12-03）：
- dashscope（默认）：阿里云百炼 paraformer-v2 录音文件识别。国内直连，返回字级时间戳和说话人，不用装任何包、不下模型。
  录音先压成 16k 单声道 mp3，上传到百炼自带的临时存储（48 小时后自动删除），再提交异步任务。
- openai：任何兼容 OpenAI /audio/transcriptions 且返回 verbose_json 时间戳的服务（Groq、OpenAI）。
- local：本机 faster-whisper（可选安装，录音不出电脑）。

Why word timestamps for the timeline (2026-11-22): local FunASR paraformer sentence timestamps drifted
25–40 s on a 1-hour episode, so cuts landed in the wrong place. Word-level timestamps stay accurate.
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
    subprocess.run([ff, "-y", "-v", "error", "-i", str(src), "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(wav)],
                   check=True)
    import wave     # 标准库：不再需要 soundfile
    with wave.open(str(wav), "rb") as wf:
        decoded = wf.getnframes() / wf.getframerate()
    rep = {"header_sec": round(header, 2), "decoded_sec": round(decoded, 2)}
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
            if config.net_blocked(e.reason):
                raise RuntimeError(config.net_blocked_msg(f"语音 API {base}", e.reason)) from None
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


# ---------- 阿里云百炼 paraformer-v2 ----------
POLL_SEC = 5


def _ds_req(method: str, url: str, key: str | None = None, body: dict | None = None, headers: dict | None = None,
            raw: bool = False, timeout: int = 120, attempts: int = 3):
    import socket
    import urllib.error
    import urllib.request
    from urllib.parse import urlsplit
    h = dict(headers or {})
    if key:
        h["Authorization"] = "Bearer " + key
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8"); h["Content-Type"] = "application/json"
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h, method=method),
                                        timeout=timeout) as r:
                b = r.read()
            return b if raw else json.loads(b.decode("utf-8"))
        except urllib.error.HTTPError as e:
            msg = e.read().decode("utf-8", "replace")[:300]
            if e.code in (429, 500, 502, 503, 504) and attempt + 1 < attempts:
                time.sleep(10 * (attempt + 1)); continue
            hint = {400: "请求参数不对", 401: "Key 不对、已失效或与接入地域不匹配", 403: "没有开通这个模型或没有权限",
                    429: "请求太频繁或额度用完"}.get(e.code, "")
            raise RuntimeError(f"阿里云百炼报错 HTTP {e.code} {hint}：{msg}") from None
        except (urllib.error.URLError, OSError) as e:
            reason = getattr(e, "reason", e)
            host = urlsplit(url).hostname
            if config.net_blocked(reason):         # 沙箱/断网：重试没用，立刻说清楚
                dns = "DNS 解析失败，未收到 HTTP 响应。" if isinstance(reason, socket.gaierror) else ""
                raise RuntimeError(dns + config.net_blocked_msg(f"阿里云百炼 {host}", reason)) from None
            if attempt + 1 < attempts:
                time.sleep(5); continue
            raise RuntimeError(f"连不上阿里云百炼 {host}（{reason}），检查网络或代理") from None
    raise RuntimeError(f"阿里云百炼尝试 {attempts} 次仍失败")


def _ds_upload_policy(key: str, model: str, *, timeout: int = 120, attempts: int = 3) -> dict:
    result = _ds_req("GET", f"{config.DASHSCOPE_BASE}/uploads?action=getPolicy&model={model}", key,
                     timeout=timeout, attempts=attempts)
    policy = result.get("data") if isinstance(result, dict) else None
    if not isinstance(policy, dict) or not policy.get("upload_host"):
        raise RuntimeError("百炼接口未返回有效的上传授权。请核对接入地址和转写模型。")
    return policy


def _ds_upload(path: Path, key: str, model: str) -> str:
    """上传到百炼临时存储，返回 oss:// 地址（48 小时后自动删除，不经过公共网盘）。"""
    import urllib.error
    import urllib.request
    import uuid
    pol = _ds_upload_policy(key, model)
    obj = f'{pol["upload_dir"]}/{uuid.uuid4().hex}{path.suffix}'
    fields = [("OSSAccessKeyId", pol["oss_access_key_id"]), ("policy", pol["policy"]), ("Signature", pol["signature"]),
              ("key", obj), ("x-oss-object-acl", pol["x_oss_object_acl"]),
              ("x-oss-forbid-overwrite", pol["x_oss_forbid_overwrite"]), ("success_action_status", "200")]
    body, ctype = _multipart(fields, path.name, path.read_bytes())
    print(f"  上传录音到阿里云百炼临时存储（{path.stat().st_size / 1e6:.1f} MB，48 小时后自动删除）…", flush=True)
    try:
        with urllib.request.urlopen(urllib.request.Request(pol["upload_host"], data=body, method="POST",
                                                           headers={"Content-Type": ctype}), timeout=900) as r:
            r.read()
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"上传录音到百炼临时存储失败 HTTP {e.code}") from None
    except (urllib.error.URLError, OSError) as e:
        reason = getattr(e, "reason", e)
        if config.net_blocked(reason):
            raise RuntimeError(config.net_blocked_msg("百炼临时存储（上传录音）", reason)) from None
        raise RuntimeError(f"上传录音到百炼临时存储失败（{reason}）") from None
    return "oss://" + obj


def _run_dashscope(work: Path, n_speakers: int):
    """整期一次识别。返回 (words, sentences)，sentences 带 'sid'（百炼的说话人编号）。"""
    key, model = config.dashscope_key(), config.DASHSCOPE_ASR_MODEL
    total = json.loads((work / "duration.json").read_text(encoding="utf-8"))["decoded_sec"]
    mp3 = work / "asr_upload.mp3"
    subprocess.run([config.ffmpeg(), "-y", "-v", "error", "-i", str(work / "audio16k.wav"), "-ac", "1", "-ar", "16000",
                    "-b:a", "32k", str(mp3)], check=True)
    print("  申请阿里云百炼临时存储上传授权…", flush=True)
    url = _ds_upload(mp3, key, model)
    params = {"diarization_enabled": True, "timestamp_alignment_enabled": True, "language_hints": ["zh", "en"]}
    if n_speakers >= 2:
        params["speaker_count"] = n_speakers
    task = _ds_req("POST", f"{config.DASHSCOPE_BASE}/services/audio/asr/transcription", key,
                   {"model": model, "input": {"file_urls": [url]}, "parameters": params},
                   {"X-DashScope-Async": "enable", "X-DashScope-OssResourceResolve": "enable"})
    tid, t0 = task["output"]["task_id"], time.time()
    while True:
        time.sleep(POLL_SEC)
        out = _ds_req("GET", f"{config.DASHSCOPE_BASE}/tasks/{tid}", key)["output"]
        st = out.get("task_status")
        if st == "SUCCEEDED":
            break
        if st in ("FAILED", "CANCELED", "UNKNOWN"):
            raise RuntimeError(f"阿里云百炼识别失败：{out.get('message') or out.get('code') or st}")
        print(f"  百炼识别中…已等 {time.time() - t0:.0f}s（{total / 60:.0f} 分钟录音一般 1–3 分钟）", flush=True)
        if time.time() - t0 > 3600:
            raise RuntimeError(f"百炼识别超过 1 小时没完成（任务号 {tid}）")
    res = (out.get("results") or [{}])[0]
    if res.get("subtask_status") not in (None, "SUCCEEDED") or not res.get("transcription_url"):
        raise RuntimeError(f"阿里云百炼识别失败：{res.get('message') or res.get('code') or res}")
    raw = _ds_req("GET", res["transcription_url"], raw=True, timeout=300)
    (work / "asr_raw_dashscope.json").write_bytes(raw)        # 原始结果留一份，查问题用
    data = json.loads(raw.decode("utf-8"))
    mp3.unlink(missing_ok=True)
    words, sents = [], []
    for s in (data.get("transcripts") or [{}])[0].get("sentences") or []:
        t = (s.get("text") or "").strip()
        if not t:
            continue
        sents.append({"start": round(s["begin_time"] / 1000, 2), "end": round(s["end_time"] / 1000, 2), "text": t,
                      "sid": s.get("speaker_id")})
        for w in s.get("words") or []:
            words.append({"w": ((w.get("text") or "") + (w.get("punctuation") or "")).strip(),
                          "s": round(w["begin_time"] / 1000, 2), "e": round(w["end_time"] / 1000, 2)})
    if not sents:
        raise RuntimeError("阿里云百炼没识别出文字（录音是不是没声音？）")
    return words, sents


def name_speakers(sents: list[dict], hosts: list[str], guest: str, enroll: dict | None = None) -> dict:
    """把百炼的说话人编号换成名字（就地写 s['spk']）。
    1) 认声音短语（用户填的“每个人自我介绍里的一句原话”）；2) 没填就自动找“我是/我叫 + 名字”的自我介绍；
    3) 还对不上的：说得最多的是嘉宾，其余按出场顺序对应主持人（和本机 CAM++ 聚类同一规则）。"""
    if all(s.get("sid") is None for s in sents):
        return {"mode": "none"}
    dur, first = {}, {}
    for i, s in enumerate(sents):
        k = s.get("sid")
        dur[k] = dur.get(k, 0.0) + s["end"] - s["start"]; first.setdefault(k, i)
    host_names = [h.partition("=")[0].strip() for h in hosts if h.strip()]
    aliases = {h.partition("=")[0].strip(): [h.partition("=")[0].strip()] + [x for x in h.partition("=")[2].split("|") if x]
               for h in hosts if h.strip()}
    if guest:
        aliases[guest] = [guest]
    given = bool(enroll)
    phrases = enroll or {n: [p + a for a in al for p in ("我是", "我叫", "老朋友")] for n, al in aliases.items()}
    name_of, how = {}, {}
    for name, ps in phrases.items():
        votes = {}
        for s in sents:
            if any(p and p in s["text"] for p in ps):
                votes[s.get("sid")] = votes.get(s.get("sid"), 0) + 1
        for k in sorted(votes, key=lambda k: -votes[k]):
            if k not in name_of:
                name_of[k] = name; how[name] = "认声音短语" if given else "自我介绍"
                break
    rest = [k for k in sorted(dur, key=lambda k: -dur[k]) if k not in name_of]
    if guest and guest not in name_of.values() and rest:
        name_of[rest.pop(0)] = guest; how[guest] = "说得最多"
    left = [h for h in host_names if h not in name_of.values()]
    for k, h in zip(sorted(rest, key=lambda k: first[k]), left):
        name_of[k] = h + "（按出场顺序推断）"; how[h] = "出场顺序"
    for s in sents:
        k = s.pop("sid", None)
        s["spk"] = name_of.get(k, f"说话人{k}")
    minutes = {}
    for s in sents:
        minutes[s["spk"]] = minutes.get(s["spk"], 0) + (s["end"] - s["start"]) / 60
    return {"mode": "百炼说话人区分", "依据": how, "minutes": {k: round(v, 1) for k, v in minutes.items()}}


NO_KEY = ("还没填语音转写的 Key。CutPost 用大厂语音 API 转写，用前要先填 Key：\n"
          "  1. 到阿里云百炼 https://bailian.console.aliyun.com 开通服务，在“API-KEY”页面创建一个 Key（新用户有免费额度）\n"
          "  2. 用记事本打开 CutPost 文件夹里的 .env，把 DASHSCOPE_API_KEY= 后面换成你的 Key，保存\n"
          "  3. 运行 cutpost doctor 确认\n"
          "（同一个 Key 也用于出删减建议和写推文。海外可改填 CUTPOST_ASR_API_KEY 用 Groq / OpenAI，见 README“转写用哪个”。）")


def backend() -> str:
    """'dashscope' | 'openai' | 'local'。没配好就停下来给中文提示。"""
    b = config.asr_backend()
    if b == "dashscope" and not config.dashscope_key():
        raise SystemExit(NO_KEY)
    if b == "openai" and not config.asr_api()[0]:
        raise SystemExit("CUTPOST_ASR=openai 但没填 CUTPOST_ASR_API_KEY（见 README“转写用哪个”）。")
    if b == "local" and not config.local_whisper_installed():
        raise SystemExit("CUTPOST_ASR=local 但没装本机转写：在 CutPost 文件夹的地址栏输入 cmd 回车，运行 安装.bat -Local。")
    if not b:
        raise SystemExit(NO_KEY)
    return b


def _save(work: Path, w: list, s: list, how: str) -> list:
    (work / "words.json").write_text(json.dumps(w, ensure_ascii=False), encoding="utf-8")
    (work / "sentences.json").write_text(json.dumps(s, ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"  转写完成（{how}）：{len(s)} 句，{len(w)} 个词")
    return s


def words(work: Path, prompt: str, req: dict | None = None) -> list[dict]:
    """Writes words.json and sentences.json; returns sentences [{start,end,text[,spk]}].
    百炼会顺带区分说话人：传了 req（主持人、嘉宾）就直接把名字写进 s['spk']。"""
    b = backend()
    if b == "dashscope":
        req = req or {}
        n = len(req.get("hosts") or []) + (1 if req.get("guest") else 0)
        try:
            w, s = _run_dashscope(work, n)
        except RuntimeError as e:
            raise SystemExit(f"转写失败：{e}")
        if req:
            print("  ", name_speakers(s, req.get("hosts") or [], req.get("guest") or "", req.get("enroll") or {}))
        else:
            for x in s:
                x.pop("sid", None)
        return _save(work, w, s, f"阿里云百炼 {config.DASHSCOPE_ASR_MODEL}")
    if b == "openai":
        try:
            w, s = _run_api(work, prompt)
        except RuntimeError as e:
            if config.ASR == "openai" or not config.local_whisper_installed():
                raise SystemExit(f"转写失败：{e}")
            print(f"  ⚠️ {e}\n  改用本机 faster-whisper 转写（慢一些）…")
        else:
            return _save(work, w, s, "语音 API")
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
    return _save(work, w, s, "本机 faster-whisper")
