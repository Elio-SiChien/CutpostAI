# 第三方代码与许可

CutPost AI 本身用 MIT 许可（见 `LICENSE`）。剪辑部分来自下面这个开源项目，同样是 MIT 许可，按要求保留原版权声明和许可全文。

## podcastcut-skills-oss

- 来源：https://github.com/luoyuweidu1/podcastcut-skills-oss （MIT）
- 许可全文：[`scripts/third_party/LICENSE-podcastcut`](scripts/third_party/LICENSE-podcastcut)，版权声明 `Copyright (c) 2026 Podcastcut contributors`
- 用到的文件：
  | CutPost 里的位置 | 原项目位置 | 改动 |
  | --- | --- | --- |
  | `scripts/third_party/cut_audio.py` | `shared/scripts/cut_audio.py` | 修了不到 1 分钟的音频除以 0 |
  | `scripts/third_party/trim_silences.py` | `shared/scripts/trim_silences.py` | 临时文件不再写死 `/tmp`（Windows 可用） |
  | `scripts/pcut/` | `app/pcut/`（fork 里新增的 Windows 流水线 pcut v0.2） | 路径改成本仓库布局；配置目录改为 `~/.cutpost`；变量名同时认 `CUTPOST_*`；大模型调用改用标准库；说话人模型缺失时自动下载；最后一步接 CutPost 推文生成；2026-12-03：转写默认改用阿里云百炼 paraformer-v2 API（带说话人区分），大模型没单独配置时用同一个百炼 Key 调通义千问，解码改用标准库 wave，本机 faster-whisper 改为可选；新增 `set-key`；说话人先按“我是/我叫+名字”的自我介绍对名字；`diarize.py` 不再在模块顶部 import numpy；`.env` 里的占位 Key 不再盖住别处的真 Key；出片响度改为两遍 loudnorm |
  | `tests/test_pipeline.py` | `app/tests/test_pipeline.py` | 导入路径 |

- 2026-12-03：`scripts/pcut/` 的 `doctor` 默认联网验证百炼临时上传授权（`--offline` 只查本机）；网络被沙箱拦住（DNS 失败、WinError 10013）时立刻停下并说明怎么放行；`run` 在提问前先测一次连通。
- 2026-12-03：`scripts/pcut/review.py` 审核页重写为逐句审片（`review.html`）：试听成品、Shift 连选、整段恢复、说话人改名、自动保存；只有点“完成审片”才算审完。
