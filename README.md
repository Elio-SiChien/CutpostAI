# ✂️ CutPost AI

**AI 剪播客 + 自动出公众号推文。** 把录音交给它：剪好的音频、和成品对得上的文字稿、章节时间轴、核查报告、可以直接粘贴进微信公众号的推文，一次出齐。中间只停一次——在浏览器里审一下 AI 建议删哪几段。

- 🎙 **剪播客**：转写 → 大模型给每段内容打分 → 你在网页上勾选留/删 → 从原始录音剪、压长停顿、加片头、响度标准化 → 成品 MP3
- 📝 **交付物**：文字稿（带时间和说话人）、5 章时间轴、删减清单、核查报告（时长、响度、峰值、静音、文件完整）
- 📰 **出推文**：大模型按文字稿写推文草稿（标题候选、导语、分节正文、金句），**金句逐句核对原文，对不上的直接丢掉**；按你的节目模板出 `article.html`，点「复制正文」粘进公众号
- 🔑 **只要一个 Key**：用阿里云百炼的 API 转写（1 小时录音约 1–3 分钟，带字级时间戳、自动区分说话人）和写稿（通义千问）。**不用装 Python 包、不用下载模型**，国内网络直接能用

在一期 62 分钟的三人访谈上实测：剪到 39.5 分钟（目标 40），响度 −16 LUFS，无超过 2 秒的停顿。AI 删减建议和人工通读后的剪法重合约 77%，所以**审核这一步不能省**，没审过不让出片。

---

## 一、安装（Windows，约 5 分钟）

**用之前先准备一个阿里云百炼 API Key**（免费注册，新用户有免费额度）：

1. 打开 https://bailian.console.aliyun.com ，用阿里云账号登录（没有就注册一个），按提示开通百炼。
2. 左下角点「API-KEY」→「创建 API-KEY」→ 复制那串 `sk-` 开头的字符。

费用参考：1 小时录音转写约 1 元左右，出删减建议和写推文不到 1 元。

然后安装：

1. 下载本仓库：GitHub 页面右上角 **Code → Download ZIP**，解压到一个文件夹，比如 `D:\CutPost`。
2. 双击 **`安装.bat`**。它会：
   - 自动找 Python（没有就自动装）、自动装 ffmpeg
   - **只问你一件事：粘贴百炼 Key**，写进本机的 `.env`
   - 最后自检，全部 ✅ 就能用

   不装任何 Python 包、不下载模型。
3. 以后要换 Key：用记事本打开 CutPost 文件夹里的 `.env`，把 `DASHSCOPE_API_KEY=` 后面换成新的 Key，保存。

> **Key 只放在 `.env`**：它只在你电脑上，已被 `.gitignore` 排除，不会被提交。不要把 Key 写进别的文件、发到群里。

装好后可以自己检查一遍：在 CutPost 文件夹的地址栏输入 `powershell` 回车，运行 `.\cutpost.bat doctor`。它会真的连一下百炼（只拿上传授权，不上传录音），全部 ✅ 就能拖录音开始剪。

### 转写用哪个

| 方式 | 怎么开 | 速度（1 小时录音） | 说明 |
| --- | --- | --- | --- |
| **阿里云百炼（默认）** | `.env` 填 `DASHSCOPE_API_KEY=你的Key` | 1–3 分钟 | paraformer-v2 录音文件识别：字级时间戳 + 区分说话人，国内直连。录音先上传到百炼自己的临时存储，48 小时后自动删除。同一个 Key 也用来调通义千问写稿。海外（阿里云国际站）账号再加 `CUTPOST_DASHSCOPE_BASE_URL=https://dashscope-intl.aliyuncs.com/api/v1`。 |
| 兼容 OpenAI 的语音 API | `.env` 填 `CUTPOST_ASR_API_KEY`，写 `CUTPOST_ASR=openai` | 1–3 分钟 | Groq（默认 whisper-large-v3）、OpenAI（`https://api.openai.com/v1` + `whisper-1`）等，需能返回 `verbose_json` 时间戳。国内一般连不上。不区分说话人。 |
| 本机转写 | 运行 `安装.bat -Local`，`.env` 写 `CUTPOST_ASR=local` | CPU 50–60 分钟 | faster-whisper，录音不出电脑；要多装约 2 GB。 |

大模型默认也走百炼（通义千问 qwen-max）。想换 DeepSeek 等，在 `.env` 填 `CUTPOST_LLM_API_KEY`（见 `.env.example`）。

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
5. 认声音（可选，推荐）：每个人自我介绍里的一句原话，用来把说话人对上名字；不填就按“说得最多的是嘉宾、其余按出场顺序是主持人”推断

问完之后全自动往下走，你只需要在第 3 步审一遍：

1. **转写**：录音交给阿里云百炼，1 小时录音 1–3 分钟出逐字稿，自动标出谁在说话。
2. **AI 出删减建议**：按你给的目标时长和剪辑原则，标出哪些段落可以删、为什么删。
3. **审片（浏览器自动打开）**：
   - 逐句文字稿，AI 建议删的句子被划掉，后面跟着理由。
   - 点句子前的方框：删掉或恢复这一句；按住 Shift 再点另一句：中间整段一起改；点理由标签里的「整段恢复」：一次放回整段。
   - 点文字：从那句开始播放。切到 **试听成品**：自动跳过删掉的部分，直接听剪完的效果和接缝。
   - 左边实时显示：成品还剩多长（超过目标会变红）、每位说话人占多少、章节导航。说话人名字标错了点 ✎ 直接改，整期一起改。
   - 改动自动保存，关掉页面也不会丢。审完点右上角 **完成审片**。
4. **出片、复核、写推文**：自动剪出成品 mp3（片头、响度都处理好），把成品重新转写一遍核对，再写好公众号推文草稿。

| 编辑：划掉的会被剪掉 | 试听成品：跳过删掉的连着播 |
| --- | --- |
| ![审片页 · 编辑](docs/img/review-edit.jpg) | ![审片页 · 试听成品](docs/img/review-preview.jpg) |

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

## 五、在 Codex / Claude Code 里用

这个文件夹也是一个技能包。在 Codex 或 Claude Code 里说“安装这个 skill：<CutPost 文件夹路径>”，之后说“用 cutpost 剪这期”“用 cutpost 做这期推文”即可，AI 会替你跑命令。说明见 `SKILL.md`。

### Codex 用户必看：让它能联网

CutPost 要连阿里云百炼（转写、写稿都在百炼上）。**Codex 默认把命令关在不能联网的“沙箱”里**，所以第一次会看到 `【网络被拦住了】`、`DNS 解析失败`、`getaddrinfo failed`、`WinError 10013` 这类字样——这**不是** Key 坏了，也**不是**代码有问题，更不需要装本机 whisper。

二选一：

1. **每次点允许（最简单）**：Codex 问“是否允许运行这条命令 / 联网 / 在沙箱外运行”时，点允许（可以选“本次会话都允许”）。
2. **一次设好，以后不再问**：用记事本打开 `C:\Users\你的用户名\.codex\config.toml`（没有就新建），加上下面两行，保存后重开 Codex：

   ```toml
   [sandbox_workspace_write]
   network_access = true
   ```

   如果你是直接在 CutPost 文件夹里打开 Codex，并且在 Codex 问“是否信任这个文件夹”时选了信任，仓库自带的 `.codex/config.toml` 已经写好这两行，不用自己改。

设好后让 Codex 跑一次 `cutpost doctor`，看到「百炼上传授权通过」就说明通了。

## 六、常见问题

| 看到 | 怎么办 |
| --- | --- |
| `还没填语音转写的 Key` / `没有大模型 Key` | `.env` 里 `DASHSCOPE_API_KEY=` 没填或还是占位字；按提示去百炼创建 Key |
| `阿里云百炼报错 HTTP 401` | Key 不对或已删除，重新复制一遍 |
| `阿里云百炼报错 HTTP 403` | 账号还没开通百炼，或子账号没有权限；到百炼控制台开通 |
| `阿里云百炼报错 HTTP 429` / 额度用完 | 免费额度用完或请求太频繁；到阿里云账户充值 |
| `【网络被拦住了】` / `DNS 解析失败` / `getaddrinfo failed` / `WinError 10013` | 多半是 Codex 等 AI 工具的沙箱不让联网，见上面“Codex 用户必看”。自己在 PowerShell 里跑 `.\cutpost.bat doctor` 也失败的话，才是这台电脑的网络 / 代理问题。**不要改装本机转写。** |
| `连不上阿里云百炼` | 在 PowerShell 跑 `.\cutpost.bat doctor` 检查网络；返回 HTTP 401 时核对 Key 和百炼接入地域（国内站 / 国际站）是否匹配。 |
| `大模型接口报错 HTTP 401 / 402` | Key 不对 / 账户没余额 |
| `找不到 ffmpeg` | 运行 `winget install Gyan.FFmpeg`，装完**重开**窗口 |
| 本机转写模型下载失败 | 只有用本机转写才会下模型：`.env` 加一行 `HF_ENDPOINT=https://hf-mirror.com`；或者改用百炼 API |
| `删减建议还没人审过` | 先 `review` 打开审片页，审完点「完成审片」；确实不审加 `--yes`（不推荐） |
| 说话人标错 | 没填“认声音”时按“说得最多的是嘉宾”推断；`cut-new` 时填每个人自我介绍里的一句原话能对准名字 |

## 七、隐私约定

- 录音、成品、文字稿、`.env` 都**不进仓库**（`.gitignore` 已排除音频和每期产出）。每期文件放在仓库外。
- 仓库里的示例只用虚构内容，不放嘉宾或主持人的真实姓名、照片、联系方式、对话。
- 发给大模型的只有文字稿。录音：默认上传给阿里云百炼转写（存在它的临时存储，48 小时后自动删除）；嘉宾不同意上传就改用本机转写（`CUTPOST_ASR=local`）。嘉宾不想公开的内容，审核时删掉。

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
