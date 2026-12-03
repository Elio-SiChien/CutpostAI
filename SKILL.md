---
name: cutpost
description: CutPost AI——AI 剪播客 + 自动出公众号推文。用户说“用 cutpost…”“剪一下这期播客”“新一期节目”“做这期的公众号推文”“按审核意见改音频”“安装/更新 cutpost”时使用。不用于视频剪辑，也不用于和播客无关的文章。
---

# CutPost AI

用户只需要说话，所有命令由你来跑。不要让用户自己敲命令。

**SKILL_DIR** = 本文件（SKILL.md）所在的文件夹。脚本入口：`python "<SKILL_DIR>/scripts/run.py" <命令>`（下文简写 `cutpost <命令>`）。
详细流程见 `<SKILL_DIR>/docs/workflow.md`。

## 0. 先判断用户要做什么
- 安装 / 更新 → 第 5 节
- 开新一期 / 剪一下 / 做推文 → 先做第 1 节，再做对应步骤
- 第一次用、还没有节目配置 → 第 4 节

## 1. 开新一期：必须先问用户
运行 `cutpost show list` 看可用的节目（自带 + 用户登记的）。然后在对话里逐项确认（一次问完，用户没给的再追问）：
1. 节目（已登记节目只有一个时直接确认）
2. **期号 EP（数字）——只能由用户给，绝不自己编号或推算**
3. 栏目（节目 show.json 里的 series）
4. 主持人
5. 每位嘉宾：姓名、介绍（标签：内容）、照片文件
6. 编尾卡片图片（每期不同，可以晚点给）
7. 原始音频文件
8. 本期文件夹放在哪里（默认：音频所在的文件夹）

问完后写 `<本期文件夹>/episode.json`，格式照 `<SKILL_DIR>/schemas/episode.example.json`。照片、编尾卡片写相对本期文件夹的路径。

## 2. 剪辑（先跑 `cutpost doctor`）
这里的 `cutpost` 指 `<SKILL_DIR>/cutpost.bat`（Windows）或 `python <SKILL_DIR>/scripts/run.py`。
**在用户自己的电脑上跑**（本机的 Codex / Claude Code）。

**联网（Codex 必读）**：CutPost 要连阿里云百炼。Codex 默认沙箱不让命令联网，会报 `【网络被拦住了】` / `DNS 解析失败` / `getaddrinfo failed` / `WinError 10013`。
这不是 Key、代码或网络坏了。**凡是 `doctor`、`cut`、`run`、`transcribe`、`propose`、`verify`、`draft` 这些命令，都用“有网络权限 / 沙箱外运行（escalated）”的方式跑**；已经报了就原样提权重跑，让用户点允许。
用户想以后不再被问：征得同意后在 `~/.codex/config.toml` 加 `[sandbox_workspace_write]` + `network_access = true`，请用户重开 Codex。
**绝不**因为连不上就改装 faster-whisper、下载模型、改 `CUTPOST_ASR`、改代码或跑测试。

0. 先跑 `cutpost doctor`（会真的连一下百炼，只拿上传授权，不上传录音）。转写和大模型都用**阿里云百炼 API Key**（一个 Key 两用），不需要装 Python 包、不下载模型，只要 Python + ffmpeg。
   - 没有 Key：告诉用户到 https://bailian.console.aliyun.com 开通百炼 →「API-KEY」→ 创建并复制；拿到后运行 `cutpost set-key <Key>`（写进 `~/.cutpost/.env`），或让用户自己用记事本填进 CutPost 文件夹的 `.env`。
   - 不要去装 faster-whisper、下载模型、换 pip 镜像——那是可选的“本机转写”，只有用户明确要求录音不出电脑时才让用户运行 `安装.bat -Local`。
   - 缺 ffmpeg：让用户运行 `winget install Gyan.FFmpeg`。
1. 向用户问清：录音文件、本期文件夹、片头（或不加）、目标分钟、剪辑原则、节目名、主持人、嘉宾。**每期都问，不套用上期。**
2. 运行 `cutpost cut "<录音>" "<本期文件夹>" --intro <片头路径或 n> --target <分钟> --rules "<原则>" --show <节目> --hosts <主持人> --guest <嘉宾>`。
   百炼转写 1 小时录音约 1–3 分钟（含上传），会自动区分说话人。
3. 跑到审片页会自动打开浏览器：**让用户自己审**（AI 建议和人工剪法只重合约 77%）。不要替用户加 `--yes`。
   告诉用户一句就够：“划掉的句子会被剪掉，点方框删掉/恢复，切到‘试听成品’听效果，审完点右上角‘完成审片’。”
   这一步命令会一直等用户审完（可能几十分钟）：用足够长的超时运行，或放到后台。命令万一被中断，原样重跑同一条命令即可，审片页会重新打开，用户的改动都已自动保存。
4. 用户审完，流程自动出片、复核、写推文。把 `<本期文件夹>/成品/` 里的成品 mp3、核查报告、删减清单路径告诉用户。
5. 删错了：`cutpost review` 重新勾 → `cutpost assemble` → `cutpost verify` → `cutpost draft`。

## 3. 生成公众号推文
1. 有文字稿就能做（剪辑产出的，或用户给的 txt/md）。
2. 运行 `cutpost draft "<本期文件夹>"`（文字稿不在默认位置就加 `--transcript <文件>`）。它调大模型写 `article_draft.json` 和 `推文草稿.md`，金句自动核对原文。
   没有 Key 时（不是网络被拦——网络被拦就提权重跑），退回旧办法：读 `<SKILL_DIR>/prompts/article_draft.md`，由你按要求写 `article_draft.json`。
3. 需要 `episode.json`（第 1 节问用户后写）。有了就运行 `cutpost article "<本期文件夹>"`；报错就按报错改 JSON 再跑。
4. 告诉用户（只说这些，不要贴命令）：
   - 打开 `article.html`，点「复制正文」，到公众号编辑器里粘贴
   - 页面顶部的标题单独复制到标题栏
   - 两行红字处：插入本期音频、插入编尾卡片，然后删掉红字

## 4. 节目配置 / 做新模板
- 自带节目放在 `<SKILL_DIR>/shows/` 下，不用登记就能用：`hydro90`（示范节目：Hydro90会客室，三个栏目）、`demo`（最简模板）。
- 用户想做自己的节目：参考 `<SKILL_DIR>/shows/hydro90/README.md`，复制 hydro90 文件夹改名修改。**放在用户自己的文件夹里再登记**（放进已安装的 skill 目录会在“更新 cutpost”时被覆盖）。
- 用户已有节目配置文件夹（里面有 show.json）：`cutpost show add <名字> "<文件夹>"`
- 用户想用自己已发布的推文做模板：按 `<SKILL_DIR>/docs/make-a-template.md` 做好节目配置文件夹，再登记。
- 修改栏目名、固定导语：直接改那个节目的 show.json。

## 5. 安装 / 更新
用户说“安装 cutpost”或“更新 cutpost”时，运行 `python "<SKILL_DIR>/install.py"`。
它把整个 skill 复制到 `~/.claude/skills/cutpost`（Claude Code）和 `~/.agents/skills/cutpost`（Codex）。已登记的节目保存在 `~/.cutpost/`，更新不会丢。

## 规则
- 不替用户安装软件。默认流程只要 Python + ffmpeg + 百炼 Key，不需要任何 Python 包。
- 不打印、不读出 `.env` 里的密钥；Key 只通过 `cutpost set-key` 写进 `~/.cutpost/.env`，或由用户自己填进 `.env`，不写进任何其他文件。
- 用户的修改意见默认只改本期；用户明确说“以后都这样”，才改节目配置。
- 不要把嘉宾的真实信息（姓名、照片、联系方式、经历）写进 skill 文件夹里；每期的文件放在用户自己的本期文件夹。
