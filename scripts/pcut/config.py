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
                k, v = k.strip(), v.strip().strip('"').strip("'")
                if not sep or k.startswith("#") or not v:
                    continue
                if k.endswith("_KEY") and (not v.isascii() or " " in v):
                    continue     # .env.example 里的占位字（“在这里填你的Key”）不能盖住别处填好的真 Key
                vals[k] = v
    return vals


NET_BLOCKED_MARK = "【网络被拦住了】"


def net_blocked(reason) -> bool:
    """DNS 解析失败 / Windows 10013（套接字被禁止）/ 连接被拒——多半是 AI 工具的沙箱不让联网，不是 Key 或代码的问题。"""
    import socket
    if isinstance(reason, (socket.gaierror, PermissionError, ConnectionRefusedError)):
        return True
    s = str(reason)
    return any(x in s for x in ("getaddrinfo", "10013", "11001", "11004", "Name or service not known",
                                "Temporary failure in name resolution", "nodename nor servname",
                                "Network is unreachable", "Operation not permitted", "10051", "10065"))


def net_blocked_msg(what: str, reason) -> str:
    return (f"{NET_BLOCKED_MARK}连不上{what}（{reason}）。\n"
            "  这台电脑没把网络开放给这条命令——在 Codex 等 AI 工具里，多半是沙箱默认不让联网，不是 Key 或代码的问题。\n"
            "  给 AI 助手：用“有网络权限 / 提权（escalated）”的方式原样重跑这一条命令；"
            "不要改代码、不要装本机 whisper、不要换别的转写方式。\n"
            "  给用户：Codex 问“是否允许这条命令联网 / 在沙箱外运行”时点允许（可选“本次会话都允许”）。"
            "一劳永逸的办法见 README“在 Codex 里用”。")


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


def _real(key):
    """.env.example 里的占位字（中文、带空格）没换掉时当作没填。"""
    return key if key and key.isascii() and " " not in key else None


# 阿里云百炼（DashScope）：默认的语音转写 + 大模型。一个 Key 两用。CutPost 改动 2026-12-03。
def dashscope_key():
    return _real(get("DASHSCOPE_API_KEY") or get("CUTPOST_DASHSCOPE_API_KEY"))


DASHSCOPE_BASE = (get("CUTPOST_DASHSCOPE_BASE_URL") or "https://dashscope.aliyuncs.com/api/v1").rstrip("/")
DASHSCOPE_ASR_MODEL = get("CUTPOST_DASHSCOPE_ASR_MODEL") or "paraformer-v2"


# LLM: any OpenAI-compatible endpoint. 填了 CUTPOST_LLM_API_KEY（如 DeepSeek）就用它；没填但有百炼 Key 就用通义千问（qwen-max）。
def llm():
    key = _real(get("PCUT_LLM_API_KEY") or get("DEEPSEEK_API_KEY"))
    if key:
        base = get("PCUT_LLM_BASE_URL") or get("DEEPSEEK_BASE_URL") or "https://api.deepseek.com"
        model = get("PCUT_LLM_MODEL") or get("DEEPSEEK_MODEL") or "deepseek-chat"
        return key, base, model
    dk = dashscope_key()
    if dk:
        base = get("PCUT_LLM_BASE_URL") or DASHSCOPE_BASE.replace("/api/v1", "/compatible-mode/v1")
        # qwen-max：2026-12-03 实测 qwen-plus 写推文会编没说过的内容，qwen-max 老实得多；一期多花几毛钱
        return dk, base, get("PCUT_LLM_MODEL") or "qwen-max"
    return None, get("PCUT_LLM_BASE_URL") or "https://api.deepseek.com", get("PCUT_LLM_MODEL") or "deepseek-chat"


# 转写（CutPost 改动 2026-12-03）：默认用大厂语音 API，用前要填 Key。
#   auto（默认）：有百炼 Key 用百炼；否则有 CUTPOST_ASR_API_KEY 用兼容 OpenAI 的服务（Groq / OpenAI）；
#                 都没有、但装了本机 faster-whisper 才用本机；全都没有就停下来提示填 Key。
#   dashscope / openai / local：强制用某一个（旧写法 api = openai）。
ASR = (get("PCUT_ASR", "auto") or "auto").strip().lower()
if ASR == "api":
    ASR = "openai"


def asr_api():
    """兼容 OpenAI /audio/transcriptions 的语音服务（Groq、OpenAI 等）。"""
    key = _real(get("PCUT_ASR_API_KEY") or get("GROQ_API_KEY"))
    base = get("PCUT_ASR_BASE_URL") or "https://api.groq.com/openai/v1"
    model = get("PCUT_ASR_MODEL") or "whisper-large-v3"
    return key, base, model


def local_whisper_installed() -> bool:
    import importlib.util
    return importlib.util.find_spec("faster_whisper") is not None and importlib.util.find_spec("soundfile") is not None


def asr_backend() -> str:
    """'dashscope' | 'openai' | 'local' | ''（什么都没配）。"""
    if ASR in ("dashscope", "openai", "local"):
        return ASR
    if dashscope_key():
        return "dashscope"
    if asr_api()[0]:
        return "openai"
    return "local" if local_whisper_installed() else ""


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
