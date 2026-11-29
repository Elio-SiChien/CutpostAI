"""Where tools, keys and models live. Everything can be overridden by environment variables or a .env file.

Lookup order for each setting: environment variable → <repo>/.env → ~/.cutpost/.env → default.
Every PCUT_* setting can also be written as CUTPOST_* (CUTPOST_ wins).

CutPost AI 改动（2026-11-29）：从 podcastcut-skills-oss 的 app/pcut 搬进 CutPost 仓库的 scripts/pcut；
路径改成 CutPost 仓库布局，配置目录改成 ~/.cutpost，变量名同时认 CUTPOST_*。
"""
from __future__ import annotations

import glob
import os
import shutil
from pathlib import Path

APP = Path(__file__).resolve().parent.parent          # <repo>/scripts
REPO = APP.parent
SCRIPTS = APP / "third_party"                          # cut_audio.py / trim_silences.py (MIT, podcastcut)
HOME = Path(os.getenv("CUTPOST_HOME") or os.getenv("PCUT_HOME") or Path.home() / ".cutpost")


def _load_env_files() -> dict:
    vals = {}
    extra = os.environ.get("CUTPOST_ENV_FILE") or os.environ.get("PCUT_ENV_FILE")          # point at an existing .env instead of copying keys around
    for f in [HOME / ".env", REPO / ".env"] + ([Path(extra)] if extra else []):   # later wins
        if f.exists():
            for line in f.read_text(encoding="utf-8").splitlines():
                k, sep, v = line.strip().partition("=")
                if sep and not k.startswith("#"):
                    vals[k.strip()] = v.strip().strip('"').strip("'")
    return vals


_ENV = _load_env_files()
# .env 里写的模型下载镜像要真正进环境变量，huggingface / modelscope 才认（国内可写 HF_ENDPOINT=https://hf-mirror.com）
for _k in ("HF_ENDPOINT", "MODELSCOPE_CACHE", "HF_HOME"):
    if _ENV.get(_k) and not os.environ.get(_k):
        os.environ[_k] = _ENV[_k]


def get(name: str, default: str | None = None) -> str | None:
    names = [name.replace("PCUT_", "CUTPOST_", 1), name] if name.startswith("PCUT_") else [name]
    for n in names:
        v = os.environ.get(n) or _ENV.get(n)
        if v:
            return v
    return default


def ffmpeg() -> str | None:
    """ffmpeg path: PCUT_FFMPEG, PATH, or the usual winget install folder."""
    p = get("PCUT_FFMPEG") or shutil.which("ffmpeg")
    if p:
        return p
    hits = sorted(glob.glob(os.path.expandvars(
        r"%LOCALAPPDATA%\Microsoft\WinGet\Packages\Gyan.FFmpeg*\ffmpeg-*\bin\ffmpeg.exe")))
    return hits[-1] if hits else None


def ffprobe() -> str | None:
    f = ffmpeg()
    if not f:
        return None
    p = Path(f).with_name("ffprobe.exe" if f.endswith(".exe") else "ffprobe")
    return str(p) if p.exists() else shutil.which("ffprobe")


# LLM: any OpenAI-compatible endpoint. Default DeepSeek (cheap; a 1-hour episode costs well under 1 RMB).
def llm():
    key = get("PCUT_LLM_API_KEY") or get("DEEPSEEK_API_KEY")
    if key and (not key.isascii() or " " in key):     # .env.example 里的占位字没换掉，当作没填
        key = None
    base = get("PCUT_LLM_BASE_URL") or get("DEEPSEEK_BASE_URL") or "https://api.deepseek.com"
    model = get("PCUT_LLM_MODEL") or get("DEEPSEEK_MODEL") or "deepseek-chat"
    return key, base, model


# 转写（CutPost 改动 2026-11-29）：可插拔。auto = 填了语音 API Key 就用 API，没填用本机 faster-whisper；api / local 强制。
ASR = (get("PCUT_ASR", "auto") or "auto").strip().lower()


def asr_api():
    """语音转写 API：任何兼容 OpenAI /audio/transcriptions 的服务（默认 Groq whisper-large-v3，也可换 OpenAI 等）。"""
    key = get("PCUT_ASR_API_KEY") or get("GROQ_API_KEY")
    if key and (not key.isascii() or " " in key):     # 占位字没换掉，当作没填
        key = None
    base = get("PCUT_ASR_BASE_URL") or "https://api.groq.com/openai/v1"
    model = get("PCUT_ASR_MODEL") or "whisper-large-v3"
    return key, base, model


WHISPER_MODEL = get("PCUT_WHISPER_MODEL", "mobiuslabsgmbh/faster-whisper-large-v3-turbo")
WHISPER_DEVICE = get("PCUT_WHISPER_DEVICE", "auto")     # auto | cpu | cuda

# CAM++ speaker-embedding model (optional; without it, speakers are not separated)
CAMPP = get("PCUT_CAMPP_DIR", str(Path.home() / ".cache" / "modelscope" / "models"
                                  / "iic--speech_campplus_sv_zh-cn_16k-common" / "snapshots" / "master"))
CAMPP_ID = "iic/speech_campplus_sv_zh-cn_16k-common"     # 本地没有就按这个名字自动下载


def subprocess_env() -> dict:
    """Env for child scripts: UTF-8 everywhere (Windows cp1252 breaks on Chinese paths) and ffmpeg on PATH."""
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
    f = ffmpeg()
    if f:
        env["PATH"] = str(Path(f).parent) + os.pathsep + env.get("PATH", "")
    return env
