# 给 AI 编程助手的说明（Claude Code 读 CLAUDE.md，Codex 读 AGENTS.md，两份内容相同）

这个仓库本身就是 CutPost AI 技能包。使用方法见 `SKILL.md`，详细流程见 `docs/workflow.md`。

开发时注意：
1. 保持通用：具体节目的名字、模板、栏目只放在节目配置文件夹里，不写进代码。
2. 推文部分（scripts/cutpost）只用 Python 标准库；剪辑部分（scripts/pcut）的依赖只写进 requirements*.txt。不新增别的依赖。
3. 期号永远由用户指定，代码里不能自动编号。
4. 仓库里的示例只用虚构内容：不放嘉宾或主持人的真实姓名、照片、联系方式、经历。真实节目的每期文件放在仓库外。
5. 绝不提交 .env、Key、音频、每期产出；改动第三方代码（scripts/third_party、scripts/pcut）要在 THIRD_PARTY_NOTICES.md 记一笔。
