"""`cutpost doctor`: check everything the pipeline needs and say how to fix what's missing."""
from __future__ import annotations

import importlib.util
import sys

from . import config


def main(online: bool = True) -> int:
    """online=True（默认）时实际连一下百炼、拿上传授权（不上传录音），沙箱不让联网会在这里就暴露。"""
    rows, bad = [], 0

    def check(name, ok, fix, required=True):
        nonlocal bad
        rows.append(("✅" if ok else ("❌" if required else "⚠️"), name, "" if ok else fix))
        bad += (not ok) and required

    check("Python ≥ 3.10", sys.version_info >= (3, 10), "装 Python 3.10–3.12：https://www.python.org/downloads/")
    check("ffmpeg", bool(config.ffmpeg()), "运行 winget install Gyan.FFmpeg，或设置 PCUT_FFMPEG=ffmpeg.exe 路径")
    b = config.asr_backend()
    if b == "dashscope":
        key = config.dashscope_key()
        model = config.DASHSCOPE_ASR_MODEL
        check(f"转写：阿里云百炼 {model}（检查 Key 配置）", bool(key), "在 .env 填 DASHSCOPE_API_KEY=你的Key")
        if online and key:
            from .transcribe import _ds_upload_policy

            try:
                _ds_upload_policy(key, model, timeout=10, attempts=1)
            except RuntimeError as exc:
                check("百炼上传授权", False, str(exc))
            except (OSError, ValueError):
                check("百炼上传授权", False, "连接超时或接口响应无效。检查网络、代理和百炼接入地址后重试。")
            else:
                check("百炼上传授权通过（未上传录音）", True, "")
    elif b == "openai":
        akey, abase, amodel = config.asr_api()
        check(f"转写：兼容 OpenAI 的语音 API（{amodel} @ {abase}）", bool(akey),
              "在 .env 填 CUTPOST_ASR_API_KEY=你的Key")
    elif b == "local":
        check("转写：本机 faster-whisper", config.local_whisper_installed(),
              "在 CutPost 文件夹的地址栏输入 cmd 回车，运行 安装.bat -Local；或者去掉 .env 里的 CUTPOST_ASR=local，改用百炼 API")
    else:
        check("语音转写 Key（阿里云百炼）", False,
              "到 https://bailian.console.aliyun.com 开通百炼、在“API-KEY”页面创建 Key，"
              "用记事本打开 CutPost 文件夹里的 .env，填 DASHSCOPE_API_KEY=你的Key")
    key, base, model = config.llm()
    check(f"大模型（{model} @ {base}）", bool(key),
          "填了 DASHSCOPE_API_KEY 就会自动用通义千问；也可单独填 CUTPOST_LLM_API_KEY（如 DeepSeek）")
    if b == "local":
        import importlib.util
        check("说话人区分（可选）：funasr", importlib.util.find_spec("funasr") is not None,
              "在 CutPost 文件夹的地址栏输入 cmd 回车，运行 安装.bat -Speakers（多下载约 2 GB）；不装也能剪，只是文字稿不标是谁说的", required=False)
    if b == "local":
        cuda = False
        try:
            import ctranslate2
            cuda = ctranslate2.get_cuda_device_count() > 0
        except Exception:
            pass
        check("NVIDIA 显卡（可选；本机转写先试显卡，缺 CUDA 库会自动退回 CPU）", cuda,
              "没有也能跑，CPU 转写 1 小时录音约 50–60 分钟", required=False)
    for mark, name, fix in rows:
        print(f"{mark} {name}" + (f"\n     → {fix}" if fix else ""))
    if bad:
        print(f"\n还有 {bad} 项必须先解决。")
    elif b == "dashscope" and not online:
        print("\n本地配置检查通过（没有联网验证）。去掉 --offline 再跑一次 doctor，确认真能连上百炼。")
    else:
        print("\n可以开始剪了。")
    return 1 if bad else 0
