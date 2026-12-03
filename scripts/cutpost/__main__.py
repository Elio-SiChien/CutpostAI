"""CutPost 命令入口（Windows 上用 cutpost.bat；AI 工具也调这里）。

剪播客（需要 Python + ffmpeg + 阿里云百炼 API Key）：
    cut <录音> <本期文件夹>              一条命令：转写 → 删减建议 → 审核网页 → 出成品 → 文字稿/章节/核查 → 推文
    cut-new / transcribe / propose / review / assemble / verify / status <本期文件夹>   分步跑
    doctor                              检查 ffmpeg、Key
    set-key <百炼Key>                   把 Key 存进 ~/.cutpost/.env

出推文（只要 Python，不用装别的）：
    draft <本期文件夹> [--transcript 文字稿]   大模型从文字稿写推文草稿；有 episode.json 就出 article.html
    new <本期文件夹>                    开新一期（逐项问期号、栏目、嘉宾…）
    article <本期文件夹或episode.json>   按节目模板渲染 article.html（不调大模型）
    show add <名字> <节目配置文件夹>     登记一个节目
    show list                           列出已登记的节目
    where                               打印项目路径（给 AI 工具找提示词和文档）
"""
import argparse, os, sys

from . import shows, article, new, draft, __version__

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # skill 根目录


# 这些命令交给剪辑引擎（scripts/pcut）；cut = 引擎的 run，cut-new = 引擎的 new
CUT_CMDS = {'cut': 'run', 'cut-new': 'new', 'transcribe': 'transcribe', 'propose': 'propose', 'review': 'review',
            'assemble': 'assemble', 'verify': 'verify', 'status': 'status', 'doctor': 'doctor', 'set-key': 'set-key'}


def main(argv=None):
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8'); sys.stderr.reconfigure(encoding='utf-8')
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] in CUT_CMDS:
        try:
            from pcut.cli import main as cut_main
        except ImportError as e:
            sys.exit(f'剪辑功能缺 Python 包（{e.name}）。默认流程不需要额外的包；如果你在 .env 里写了 CUTPOST_ASR=local，先在 CutPost 文件夹的地址栏输入 cmd 回车，运行 安装.bat -Local。')
        return cut_main([CUT_CMDS[argv[0]]] + argv[1:])
    ap = argparse.ArgumentParser(prog='cutpost', description='CutPost AI：AI 剪播客 + 自动出公众号推文')
    ap.add_argument('--version', action='version', version=__version__)
    sub = ap.add_subparsers(dest='cmd', required=True)

    p = sub.add_parser('new', help='开新一期，生成 episode.json')
    p.add_argument('folder')

    p = sub.add_parser('article', help='生成公众号推文 article.html')
    p.add_argument('episode', help='本期文件夹，或 episode.json 路径')
    p.add_argument('--draft', help='article_draft.json（默认在本期文件夹里）')
    p.add_argument('-o', '--out', help='输出文件夹（默认本期文件夹）')

    p = sub.add_parser('draft', help='大模型从文字稿写推文草稿（article_draft.json + 推文草稿.md）')
    p.add_argument('folder', help='本期文件夹')
    p.add_argument('--transcript', help='文字稿文件（txt/md）；不给就在本期文件夹里找')
    p.add_argument('--chapters', help='章节文件（- `mm:ss` **标题** 格式）；不给就用 成品/章节.md')
    p.add_argument('--no-render', action='store_true', help='只写草稿，不出 article.html')

    for c in CUT_CMDS:
        sub.add_parser(c, help='剪播客：' + {'cut': '一条命令从录音到成品+推文', 'doctor': '自检', 'set-key': '保存阿里云百炼 Key'}.get(c, '分步'))

    p = sub.add_parser('show', help='管理节目配置')
    ss = p.add_subparsers(dest='action', required=True)
    a = ss.add_parser('add'); a.add_argument('name'); a.add_argument('folder')
    ss.add_parser('list')

    sub.add_parser('where', help='打印项目路径')

    a = ap.parse_args(argv)
    if a.cmd == 'draft':
        draft.run(a.folder, a.transcript, a.chapters, render=not a.no_render)
    elif a.cmd == 'new':
        new.run(a.folder)
    elif a.cmd == 'article':
        ep = a.episode
        if os.path.isdir(ep):
            ep = os.path.join(ep, 'episode.json')
        article.run(ep, a.draft, a.out)
    elif a.cmd == 'show':
        if a.action == 'add':
            shows.add_show(a.name, a.folder)
        else:
            for k, v in shows.list_shows().items():
                print(f'{k}\t{v}')
    elif a.cmd == 'where':
        print(f'项目: {ROOT}\n文档: {os.path.join(ROOT, "docs")}\n提示词: {os.path.join(ROOT, "prompts")}\n配置: {shows.CONFIG}')


if __name__ == '__main__':
    main()
