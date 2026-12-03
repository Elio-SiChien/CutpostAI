# 给 AI 助手的说明（Claude Code 读 CLAUDE.md，Codex 读 AGENTS.md，两份内容相同）

这个仓库本身就是 CutPost AI 技能包。

## 用户是来“用”CutPost 的（剪播客 / 做推文）——绝大多数情况

照 `SKILL.md` 做，详细流程见 `docs/workflow.md`。几条硬规矩：

1. **所有命令你来跑，不让用户敲命令。** 入口：Windows 用 `cutpost.bat <命令>`，其他系统用 `python scripts/run.py <命令>`。
2. **先跑 `cutpost doctor`。** 它会真的连一下阿里云百炼（不上传录音）。
3. **CutPost 必须联网（阿里云百炼）。** 看到 `【网络被拦住了】`、`DNS 解析失败`、`getaddrinfo failed`、`WinError 10013`、`Temporary failure in name resolution`：
   - 这是你所在的沙箱不让命令联网，**不是** Key、网络或代码的问题。
   - 立刻用“有网络权限 / 沙箱外运行（escalated / require_escalated）”的方式**原样重跑同一条命令**，让用户点允许。
   - 用户想以后不再被问：征得同意后，在 `~/.codex/config.toml` 加 `[sandbox_workspace_write]` 和 `network_access = true` 两行（见 README“Codex 用户必看”），请用户重开 Codex。
4. **转写只用阿里云百炼。** 不要装 faster-whisper / funasr / torch，不要下载模型，不要换 pip 镜像，不要把 `CUTPOST_ASR` 改成 local 或 openai——同事的电脑下不了模型。只有用户明确说“录音不能出电脑”才谈本机转写。
5. **不要改仓库里的代码、不要跑测试、不要“修” CutPost 本身。** 命令报错就把报错原文（中文提示）告诉用户，按提示办；提示里说的就是解决办法。
6. 期号只能由用户给，不要自己编号。审核页让用户自己审，不替用户加 `--yes`。
7. 不打印、不读出 `.env` 里的 Key。

## 用户是来“开发”这个仓库的（改代码）

1. 保持通用：具体节目的名字、模板、栏目只放在节目配置文件夹里，不写进代码。
2. 推文部分（scripts/cutpost）只用 Python 标准库；剪辑部分（scripts/pcut）的依赖只写进 requirements*.txt。不新增别的依赖。
3. 期号永远由用户指定，代码里不能自动编号。
4. 仓库里的示例只用虚构内容：不放嘉宾或主持人的真实姓名、照片、联系方式、经历。真实节目的每期文件放在仓库外。
5. 绝不提交 .env、Key、音频、每期产出；改动第三方代码（scripts/third_party、scripts/pcut）要在 THIRD_PARTY_NOTICES.md 记一笔。
6. 测试：`python -m unittest discover -s tests`（默认不需要任何第三方包；需要 ffmpeg）。
