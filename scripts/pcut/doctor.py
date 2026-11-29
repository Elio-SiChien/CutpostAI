"""`cutpost doctor`: check everything the pipeline needs and say how to fix what's missing."""
from __future__ import annotations

import importlib.util
import sys

from . import config


def main() -> int:
    rows, bad = [], 0

    def check(name, ok, fix, required=True):
        nonlocal bad
        rows.append(("✅" if ok else ("❌" if required else "⚠️"), name, "" if ok else fix))
        bad += (not ok) and required

    check("Python ≥ 3.10", sys.version_info >= (3, 10), "装 Python 3.10–3.12：https://www.python.org/downloads/")
    check("ffmpeg", bool(config.ffmpeg()), "运行 winget install Gyan.FFmpeg，或设置 PCUT_FFMPEG=ffmpeg.exe 路径")
    akey, abase, amodel = config.asr_api()
    use_api = config.ASR == "api" or (config.ASR == "auto" and bool(akey))
    if config.ASR == "api":
        check(f"语音 API Key（{amodel} @ {abase}）", bool(akey), "在 .env 填 CUTPOST_ASR_API_KEY=你的Key（见 README“转写用哪个”）")
    elif use_api:
        rows.append(("✅", f"转写：语音 API（{amodel} @ {abase}）；API 出错时自动退回本机 faster-whisper", ""))
    else:
        rows.append(("ℹ️", "转写：本机 faster-whisper（没填语音 API Key）。想更快：.env 填 CUTPOST_ASR_API_KEY，见 README", ""))
    for mod, pip in (("faster_whisper", "faster-whisper"), ("soundfile", "soundfile"), ("numpy", "numpy")):
        check(f"Python 包 {pip}", importlib.util.find_spec(mod) is not None,
              "重新双击 安装.bat（或运行 .venv/Scripts/pip install " + pip + "）",
              required=not (mod == "faster_whisper" and use_api))
    key, base, model = config.llm()
    check(f"大模型 Key（{model} @ {base}）", bool(key), "把仓库根目录的 .env.example 复制成 .env，填 CUTPOST_LLM_API_KEY=你的Key（或设置 CUTPOST_ENV_FILE 指向已有的 .env）")
    has_funasr = importlib.util.find_spec("funasr") is not None
    import os
    check("说话人区分（可选）：funasr", has_funasr,
          "重新运行 安装.bat 并选“装说话人区分”（多下载约 2 GB）；不装也能剪，只是文字稿不标是谁说的。"
          "CAM++ 模型第一次用时自动下载", required=False)
    cuda = False
    try:
        import ctranslate2
        cuda = ctranslate2.get_cuda_device_count() > 0
    except Exception:
        pass
    check("NVIDIA 显卡（可选；转写先试显卡，缺 CUDA 库会自动退回 CPU）", cuda, "没有也能跑，CPU 转写 1 小时录音约 50–60 分钟", required=False)
    for mark, name, fix in rows:
        print(f"{mark} {name}" + (f"\n     → {fix}" if fix else ""))
    print("\n可以开始剪了。" if not bad else f"\n还有 {bad} 项必须先解决。")
    return 1 if bad else 0
