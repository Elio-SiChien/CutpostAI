# ✂️ CutPost AI

**AI 剪播客 + 自动出公众号推文。** 把录音交给它：剪好的音频、和成品对得上的文字稿、章节时间轴、核查报告、可以直接粘贴进微信公众号的推文，一次出齐。中间只停一次——在浏览器里审一下 AI 建议删哪几段。

- 🎙 **剪播客**：转写 → 大模型给每段内容打分 → 你在网页上勾选留/删 → 从原始录音剪、压长停顿、加片头、响度标准化 → 成品 MP3
- 📝 **交付物**：文字稿（带时间和说话人）、5 章时间轴、删减清单、核查报告（时长、响度、峰值、静音、文件完整）
- 📰 **出推文**：大模型按文字稿写推文草稿（标题候选、导语、分节正文、金句），**金句逐句核对原文，对不上的直接丢掉**；按你的节目模板出 `article.html`，点「复制正文」粘进公众号
- ⚡ **转写可选**：填了语音 API Key 就用 API（1 小时录音 1–3 分钟）；不填就在本机转写（faster-whisper，录音不出电脑，CPU 上 50–60 分钟）

在一期 62 分钟的三人访谈上实测：剪到 39.5 分钟（目标 40），响度 −16 LUFS，无超过 2 秒的停顿。AI 删减建议和人工通读后的剪法重合约 77%，所以**审核这一步不能省**，没审过不让出片。

---

## 一、安装（Windows，第一次约 10 分钟）

1. 下载本仓库：GitHub 页面右上角 **Code → Download ZIP**，解压到一个文件夹，比如 `D:\CutPost`。
2. 双击 **`安装.bat`**。它会：
   - 找 Python 3.10–3.13（没有会提示你装，也可以让它用 winget 装）
   - 建虚拟环境 `.venv`，装 Python 包（国内网络失败会自动换清华镜像）
   - 检查 ffmpeg（没有可以让它用 winget 装）
   - 复制出 `.env`，问你要不要用记事本打开填 Key
   - 下载转写模型（约 1.6 GB，只下一次；失败会自动换 hf-mirror 镜像）
   - 最后自检，全部 ✅ 就能用
3. 打开 `.env`，把 `CUTPOST_LLM_API_KEY=` 后面换成你的大模型 Key（默认 DeepSeek，到 https://platform.deepseek.com 创建；一期 1 小时的节目花费不到 1 元）。
4. （推荐）转写想快：`.env` 里去掉 `# CUTPOST_ASR_API_KEY=` 前面的 `# `，填语音 API Key，见下面“转写用哪个”。不填也能用，就是本机转写慢。

> **Key 只放在 `.env`**：它只在你电脑上，已被 `.gitignore` 排除，不会被提交。不要把 Key 写进别的文件、发到群里。

随时可以运行 `cutpost.bat doctor` 自检。

### 转写用哪个

| 方式 | 怎么开 | 速度（1 小时录音） | 说明 |
| --- | --- | --- | --- |
| **语音 API（推荐）** | `.env` 填 `CUTPOST_ASR_API_KEY=你的Key` | 1–3 分钟 | 默认 Groq 的 whisper-large-v3（到 https://console.groq.com/keys 创建 Key，有免费额度）。录音会上传给这家服务。 |
| 换别家 API | 再填 `CUTPOST_ASR_BASE_URL`、`CUTPOST_ASR_MODEL` | — | 任何兼容 OpenAI `/audio/transcriptions`、能返回 `verbose_json` 时间戳的服务都行，如 OpenAI（`https://api.openai.com/v1` + `whisper-1`）。只返回文字、不返回时间戳的服务不能用（剪辑要时间戳），会直接报错。 |
| 本机转写 | 不填 Key，或写 `CUTPOST_ASR=local` | CPU 50–60 分钟 | faster-whisper，录音不出电脑；第一次下载模型约 1.6 GB。内存小于 8 GB 写 `CUTPOST_WHISPER_MODEL=small`。 |

默认 `CUTPOST_ASR=auto`：填了 Key 就用 API，API 出错（断网、额度用完）自动退回本机转写；写 `CUTPOST_ASR=api` 则只用 API、出错就停。录音按 10 分钟一段上传（每段约 2.4 MB），不受单文件 25 MB 限制。

## 二、剪一期（一条命令）

**最简单**：把录音文件拖到 **`拖录音到这里剪.bat`** 上。产出放在录音旁边的 `<录音名>_cutpost` 文件夹。

或者在 CutPost 文件夹里打开 PowerShell：

```powershell
.\cutpost.bat cut D:\录音\第12期.m4a D:\播客\第12期
```

它会先问几件事（每期都问，上期的答案只作参考，不会自动套用）：

1. 片头用哪个（把片头音频放在录音旁边、文件名带“片头”或 intro，就会列出来；不加片头输入 n）
2. 剪到多少分钟
3. 剪辑原则（哪些一定要留、哪些可以删）
4. 节目名、主持人、嘉宾
5. 认声音（可选，装了“区分说话人”才有用）：每个人自我介绍里的一句原话

然后自动转写（语音 API 1–3 分钟；本机 CPU 约 50–60 分钟）→ 出删减建议 → **自动打开审核网页**：红色是建议删的，可以听这一段、听删掉后的接缝，页面实时算成品时长；点「保存并结束审核」后自动出片、复核、写推文。

中途断了（关窗口、断电），重跑同一条命令会从断的地方接着走。看进度：`.\cutpost.bat status <本期文件夹>`。

不想交互（比如写进脚本），可以把答案直接写在命令里：

```powershell
.\cutpost.bat cut 录音.m4a D:\播客\第12期 --intro n --target 40 --rules "嘉宾观点都留，寒暄删掉" --show 我的节目 --hosts 主持人A --guest 嘉宾B
```

### 产出（都在 `<本期文件夹>\成品\`）

| 文件 | 是什么 |
| --- | --- |
| `<本期文件夹名>.mp3` | 成品音频（192k，−16 LUFS） |
| `删减清单.md` | 删了哪几段、原始时间、为什么删 |
| `文字稿.md` | 成品重新转写的文字稿，时间对应成品 |
| `章节.md` | 5 章时间轴（必须覆盖整期，不合格会重分） |
| `核查报告.md` | 时长、响度、峰值、最长静音、文件完整 + 要人工听的地方 |
| `推文草稿.md` | 标题候选、导语、分节正文、已核对的金句 |
| `article.html` | 可粘贴进公众号的推文（要先有 `episode.json`，见下） |

**删错了**：重新 `.\cutpost.bat review <本期文件夹>` 勾回来，再跑 `assemble`、`verify`、`draft`。

**名字老被识别错**：在本期文件夹放 `glossary.json`，如 `{"replace": {"章三": "张三", "Open AI": "OpenAI"}}`，文字稿和推文都会按它统一。

## 三、只出推文（不用剪辑，只要 Python）

已经有文字稿（自己剪的也行），只想出推文：

```powershell
.\cutpost.bat draft D:\播客\第12期 --transcript D:\播客\第12期\文字稿.txt
```

- 写出 `article_draft.json`（给模板用）和 `推文草稿.md`（给人看）
- 本期文件夹里有 `episode.json`（期号、栏目、嘉宾介绍——**要人来填，程序从不自动编号**）就同时出 `article.html`。没有的话运行 `.\cutpost.bat new <本期文件夹>` 逐项回答，再 `.\cutpost.bat article <本期文件夹>`。
- 打开 `article.html` → 点「复制正文」→ 公众号编辑器里粘贴；标题单独复制；在两行红字处插入音频和编尾卡片，删掉红字。

这一部分只用 Python 标准库，没运行过安装.bat 也能用（系统里有 Python 就行）。

## 四、做自己节目的推文模板

自带两个模板：`shows/hydro90`（示范节目，三个栏目）、`shows/demo`（最简）。做自己的：复制 `shows/hydro90` → 改 `show.json` 的节目名和栏目 → 用你已发布的一篇推文生成模板。详见 [docs/make-a-template.md](docs/make-a-template.md)。登记：`.\cutpost.bat show add 我的节目 D:\我的节目模板`。

## 五、在 Claude Code / Codex 里用（可选）

这个文件夹也是一个技能包。在 Claude Code 或 Codex 里说“安装这个 skill：<CutPost 文件夹路径>”，之后说“用 cutpost 剪这期”“用 cutpost 做这期推文”即可，AI 会替你跑上面的命令。说明见 `SKILL.md`。

## 六、常见问题

| 看到 | 怎么办 |
| --- | --- |
| `没有大模型 Key` | `.env` 里 `CUTPOST_LLM_API_KEY=` 没填或还是占位字 |
| `大模型接口报错 HTTP 401 / 402` | Key 不对 / 账户没余额 |
| `找不到 ffmpeg` | 运行 `winget install Gyan.FFmpeg`，装完**重开**窗口 |
| `剪辑功能缺 Python 包` | 重新双击 `安装.bat` |
| 转写模型下载失败 | `.env` 加一行 `HF_ENDPOINT=https://hf-mirror.com` |
| 转写太慢 / 内存不够 | 填语音 API Key（见“转写用哪个”）；或 `.env` 加 `CUTPOST_WHISPER_MODEL=small`（快，准确率低一些） |
| `语音 API 报错 HTTP 401 / 429` | Key 不对 / 免费额度用完；`auto` 模式会自动退回本机转写 |
| `语音 API 只返回了文字、没有时间戳` | 这家服务不支持 `verbose_json`，换 Groq / OpenAI，或用本机转写 |
| `删减建议还没人审过` | 先 `review`；确实不审加 `--yes`（不推荐） |
| 说话人标错 | 很短的句子按时间最近的长句推断，以音频为准；`cut-new` 时填“认声音”能明显改善 |

## 七、隐私约定

- 录音、成品、文字稿、`.env` 都**不进仓库**（`.gitignore` 已排除音频和每期产出）。每期文件放在仓库外。
- 仓库里的示例只用虚构内容，不放嘉宾或主持人的真实姓名、照片、联系方式、对话。
- 发给大模型的只有文字稿。录音：本机转写时不出电脑；填了语音 API Key 时会上传给那家转写服务——嘉宾不同意就别填，或写 `CUTPOST_ASR=local`。嘉宾不想公开的内容，审核时删掉。

## 目录

| 路径 | 内容 |
| --- | --- |
| `安装.bat` / `cutpost.bat` / `拖录音到这里剪.bat` | 安装、命令入口、拖文件剪 |
| `.env.example` | 配置样板（只有占位符） |
| `scripts/cutpost/` | 推文生成（draft）、模板渲染（article）、节目管理 |
| `scripts/pcut/` | 剪辑流水线（转写、打分、审核网页、出片、复核） |
| `scripts/third_party/` | 剪辑脚本 `cut_audio.py`、`trim_silences.py`（MIT，见下） |
| `shows/` | 推文模板：`hydro90` 示范、`demo` 最简 |
| `prompts/` | 写推文的规则 |
| `tests/` | 测试：`python -m unittest discover -s tests`（不需要 Key 和模型） |

## 致谢与许可

剪辑部分来自 [podcastcut-skills-oss](https://github.com/luoyuweidu1/podcastcut-skills-oss)（MIT，© 2026 Podcastcut contributors），改动见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

本项目：MIT
