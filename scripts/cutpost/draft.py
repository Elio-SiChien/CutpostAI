"""根据文字稿自动写公众号推文草稿（article_draft.json + 推文草稿.md），有 episode.json 就顺手出 article.html。

可以独立用：不剪辑，只要有一份文字稿（txt / md，或剪辑步骤产出的 work/verify/sentences.json）就能跑。
只用 Python 标准库：直接调兼容 OpenAI 接口的大模型（默认 DeepSeek），Key 从 .env 读。

    cutpost draft <本期文件夹> [--transcript 文字稿.md] [--chapters 章节.md] [--no-render]

规则：
- 金句必须一字不差出现在文字稿里，对不上的直接丢掉（防止大模型编话）。
- 有现成章节（剪辑产出的 成品/章节.md）就直接用它的时间，不让大模型改时间。
- 期号、嘉宾介绍、主持人只从 episode.json 读，大模型不写。
"""
import json, os, re, sys, urllib.error, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PROMPT = os.path.join(ROOT, 'prompts', 'article_draft.md')
TIME_RE = re.compile(r'^\d{1,2}:\d{2}(:\d{2})?$')


def _config():
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from pcut import config  # 只用标准库
    return config


def mmss(t):
    return f'{int(t // 60):02d}:{int(t % 60):02d}'


# ---------- 读输入 ----------
def find_transcript(folder, given=None):
    """返回 (文字, 来源路径)。优先：指定文件 → 剪辑产出的成品转写 → 成品/文字稿.md → 本期文件夹里的文字稿。"""
    if given:
        if not os.path.isfile(given):
            sys.exit(f'找不到文字稿：{given}')
        return read_text_transcript(given), given
    sj = os.path.join(folder, 'work', 'verify', 'sentences.json')
    if os.path.isfile(sj):
        sents = json.load(open(sj, encoding='utf-8-sig'))
        paras, cur = [], None
        for s in sents:
            spk = s.get('spk', '')
            if cur and cur['spk'] == spk and s['start'] - cur['end'] < 3:
                cur['text'] += ('' if cur['text'][-1:] in '。？！，,.?!' else '，') + s['text']; cur['end'] = s['end']
            else:
                cur = {'spk': spk, 'start': s['start'], 'end': s['end'], 'text': s['text']}; paras.append(cur)
        return '\n'.join(f"{p['spk'] or '—'}（{mmss(p['start'])}）：{p['text']}" for p in paras), sj
    for name in [os.path.join('成品', '文字稿.md'), '文字稿.md', 'transcript.md', '文字稿.txt', 'transcript.txt']:
        p = os.path.join(folder, name)
        if os.path.isfile(p):
            return read_text_transcript(p), p
    sys.exit(f'{folder} 里没找到文字稿。用 --transcript 指定一个 txt / md 文件，或者先剪辑（cutpost cut）。')


def read_text_transcript(path):
    t = open(path, encoding='utf-8-sig').read()
    if not t.strip():
        sys.exit(f'文字稿是空的：{path}')
    return t


def find_chapters(folder, given=None):
    """解析 `- \\`mm:ss\\` **标题**：概括` 格式的章节文件；没有返回 []。"""
    p = given or os.path.join(folder, '成品', '章节.md')
    if not os.path.isfile(p):
        if given:
            sys.exit(f'找不到章节文件：{given}')
        return []
    out = []
    for line in open(p, encoding='utf-8'):
        m = re.match(r'\s*[-*]\s*`?(\d{1,2}:\d{2}(?::\d{2})?)`?\s*\**([^*：:]+)', line)
        if m:
            out.append({'time': m.group(1), 'title': m.group(2).strip()})
    return out


def episode_info(folder):
    p = os.path.join(folder, 'episode.json')
    if not os.path.isfile(p):
        return None
    return json.load(open(p, encoding='utf-8-sig'))


# ---------- 调大模型 ----------
def ask_json(prompt, temperature=0.5):
    cfg = _config()
    key, base, model = cfg.llm()
    if not key:
        sys.exit('没有大模型 Key：把 CutPost 文件夹里的 .env.example 复制成 .env，填 DASHSCOPE_API_KEY=你的阿里云百炼 Key（转写和大模型共用）；或单独填 CUTPOST_LLM_API_KEY（如 DeepSeek）。')
    body = json.dumps({'model': model, 'temperature': temperature, 'response_format': {'type': 'json_object'},
                       'messages': [{'role': 'user', 'content': prompt}]}).encode('utf-8')
    req = urllib.request.Request(base.rstrip('/') + '/chat/completions', data=body,
                                 headers={'Content-Type': 'application/json', 'Authorization': 'Bearer ' + key})
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            data = json.loads(r.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        hint = {401: 'Key 不对或已失效', 402: '账户余额不足', 429: '请求太频繁或额度用完'}.get(e.code, '')
        sys.exit(f'大模型接口报错 HTTP {e.code} {hint}（{base}，模型 {model}）')
    except (urllib.error.URLError, OSError) as e:
        reason = getattr(e, 'reason', e)
        if cfg.net_blocked(reason):
            sys.exit(cfg.net_blocked_msg(f'大模型接口 {base}', reason))
        sys.exit(f'连不上大模型接口 {base}：{reason}。检查网络，或 .env 里的 CUTPOST_LLM_BASE_URL')
    text = data['choices'][0]['message']['content']
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r'\{.*\}', text, re.S)
        if not m:
            sys.exit('大模型没有返回 JSON，重跑一次 draft。')
        return json.loads(m.group(0))


def _norm(s):
    return re.sub(r'[\s，。,.!?！？、：:；;“”"\'‘’（）()…—-]', '', s)


def build_prompt(transcript, chapters, ep):
    rules = open(PROMPT, encoding='utf-8').read()
    who = ''
    if ep:
        names = '、'.join(g.get('name', '') for g in ep.get('guests', []))
        who = f"嘉宾：{names}；主持人：{ep.get('hosts', '')}。用嘉宾名字转述。"
    ch = ('\n## 现成章节（时间不要改，直接用）\n' + '\n'.join(f"{c['time']} {c['title']}" for c in chapters)) if chapters else ''
    return (rules + '\n\n## 这次的额外要求（程序在调用你）\n'
            '只返回一个 JSON 对象，字段：topic、intro（2 段的数组）、chapters（[{time,title}]）、'
            'sections（[{heading,paragraphs}]）、note，另外加：\n'
            '- titles：3 个公众号标题候选（每个 30 字以内）\n'
            '- quotes：5 句金句 [{"text": "嘉宾原话，必须一字不差摘自文字稿", "time": "mm:ss"}]，只摘嘉宾的话\n'
            '## 最重要的规则：不许编\n'
            'topic、intro、sections、titles 里的每一个事实、经历、例子、数字、专业名词，都必须在下面的文字稿里找得到。'
            '文字稿没说过的（比如嘉宾具体做过什么项目、用过什么技术、服务多少客户），一个字都不要写，也不要“合理推断”或润色出新内容。'
            '也不要替嘉宾解释原因、补充背景知识或行业常识（比如“这是因为……”“这体现了……”）。'
            '文字稿短，推文就写短；宁可少写一段，也不要扩写。写完逐句自查一遍，删掉找不到出处的句子。'
            '推文是给读者看的：不要写“文字稿中未提及……”“他没有说……”这类说明，没说的直接不写。\n'
            + who + ch + '\n\n## 文字稿\n' + transcript)


def check(d, transcript, chapters):
    """修正和校验大模型的输出。返回 (draft, 丢掉的金句)。"""
    for k, default in [('topic', ''), ('intro', []), ('chapters', []), ('sections', []),
                       ('note', '注：本文稿根据节目录音转写整理。'), ('titles', []), ('quotes', [])]:
        d.setdefault(k, default)
    if isinstance(d['intro'], str):
        d['intro'] = [p for p in d['intro'].split('\n') if p.strip()]
    if chapters:
        d['chapters'] = chapters
    d['chapters'] = [c for c in d['chapters'] if TIME_RE.match(str(c.get('time', ''))) and c.get('title')]
    for sec in d['sections']:          # 有的模型把段落返回成一整段字符串，统一成列表
        if isinstance(sec.get('paragraphs'), str):
            sec['paragraphs'] = [p for p in sec['paragraphs'].split('\n') if p.strip()]
    d['sections'] = [s for s in d['sections'] if s.get('heading') and s.get('paragraphs')]
    full = _norm(transcript)
    good, dropped = [], []
    for q in d['quotes']:
        t = _norm(q.get('text', '')) if isinstance(q, dict) else ''
        (good if t and t in full else dropped).append(q)
    d['quotes'] = good
    if not d['topic'] or not d['sections']:
        sys.exit('大模型返回的草稿缺主题或正文，重跑一次 draft。')
    return d, dropped


def to_markdown(d):
    md = ['# 推文草稿（发布前请人工通读）', '', '## 标题候选'] + [f'{i + 1}. {t}' for i, t in enumerate(d['titles'])]
    md += ['', f"## 主题\n{d['topic']}", '', '## 导语'] + d['intro'] + ['', '## 本期时间轴']
    md += [f"- {c['time']} {c['title']}" for c in d['chapters']]
    md += ['', '## 文字版']
    for s in d['sections']:
        md += ['', f"### {s['heading']}"] + s['paragraphs']
    md += ['', '## 金句（都已核对过文字稿原文）'] + [f"> {q['text']}（{q.get('time', '')}）" for q in d['quotes']]
    md += ['', d['note'], '']
    return '\n'.join(md)


def run(folder, transcript=None, chapters=None, render=True):
    folder = os.path.abspath(folder)
    if not os.path.isdir(folder):
        sys.exit(f'找不到本期文件夹：{folder}')
    text, src = find_transcript(folder, transcript)
    chs = find_chapters(folder, chapters)
    ep = episode_info(folder)
    print(f'读文字稿：{src}（{len(text)} 字）' + (f'；现成章节 {len(chs)} 个' if chs else ''))
    print('大模型写推文草稿（1 小时节目约 1 分钟）…', flush=True)
    d, dropped = check(ask_json(build_prompt(text, chs, ep), temperature=0.2), text, chs)
    out_json = os.path.join(folder, 'article_draft.json')
    json.dump(d, open(out_json, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
    out_dir = os.path.join(folder, '成品') if os.path.isdir(os.path.join(folder, '成品')) else folder
    out_md = os.path.join(out_dir, '推文草稿.md')
    open(out_md, 'w', encoding='utf-8').write(to_markdown(d))
    print(f'已写：{out_json}\n已写：{out_md}' + (f'（丢掉了 {len(dropped)} 句对不上原文的金句）' if dropped else ''))
    if not render:
        return
    if not ep:
        print('还差 episode.json（期号、栏目、嘉宾介绍，要人来填）才能出可粘贴的 article.html：'
              f'运行 cutpost new "{folder}"，再运行 cutpost article "{folder}"')
        return
    from . import article
    article.run(os.path.join(folder, 'episode.json'), out_json, out_dir)
