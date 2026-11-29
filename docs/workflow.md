# 工作流（人和 AI 工具共用）

这份是给 AI 看的详细流程（用户只需要说话）。Claude Code、Codex 都按同一份流程操作。
步骤之间只通过文件交接。下文 `cutpost` = `python <SKILL_DIR>/scripts/run.py`，SKILL_DIR 是本 skill 所在文件夹。

## 第 0 步：开新一期 —— 先问用户
向用户逐项确认，**不要自己推断，期号只能由用户给**：节目、期号、栏目、主持人、嘉宾（姓名/介绍/照片）、编尾卡片、原始音频。

在对话里问完，按 `schemas/episode.example.json` 写 `<本期文件夹>/episode.json`。
（不用 AI 时，人也可以运行 `cutpost new <本期文件夹>` 逐项回答。）

## 第 1 步：剪辑
`cutpost cut <录音> <本期文件夹>`，或分步：`cut-new` → `transcribe` → `propose` → `review`（人审，必需）→ `assemble` → `verify`。
产物在 `<本期文件夹>/成品/`：成品 mp3、删减清单、文字稿（对应成品）、章节、核查报告。中间文件在 `work/`。

## 第 2 步：审核改版
嘉宾或主持人提意见后：`cutpost review` 重新勾选 → `assemble` → `verify` → `draft`。
每一版都从“原始录音 + 删减决定（work/plan.json）”重新剪，不在剪过的音频上二次剪，可追溯、可回滚。

## 第 3 步：公众号推文
1. `cutpost draft <本期文件夹>`：大模型按 `prompts/article_draft.md` 写 `article_draft.json` 和 `推文草稿.md`（无 Key 时由 AI 工具手写 JSON）
2. `cutpost article <本期文件夹>`（draft 时已有 episode.json 会自动做这一步）
3. 浏览器打开 `article.html` → 「复制正文」→ 公众号编辑器粘贴；标题单独复制
4. 在红字提示处插入本期音频、编尾卡片，删掉提示

音频改版后时间轴变了：更新 `chapters` 和受影响的段落，重新运行第 2 条即可。

## 约定
- 推文部分（new / draft / article / show）只用 Python 标准库（有 Pillow 会自动压缩图片）；剪辑部分的依赖由 `安装.bat` 装进 `.venv`。
- `.env` 密钥、嘉宾照片、音频、文字稿不提交到 git。
- 修改意见默认只影响本期；用户明确说“以后都这样”才改节目配置。
