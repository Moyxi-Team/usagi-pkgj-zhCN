# -*- coding: utf-8 -*-
"""用维基百科跨语言链接为缺名条目补中文名（社区/通用译名，非机翻）。

输入 reports/gaps.tsv，输出 data/wiki_zh.json: {英文名: {"zh": ..., "src": ...}}

用法:
    python collect_wiki.py
    python collect_wiki.py --gaps ../../reports/gaps.tsv
"""
import argparse
import json
import os
import re
import time
import urllib.parse
import urllib.request

BASE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(BASE, '..', '..'))
UA = {'User-Agent': 'usagi-pkgj-zhCN/1.0 (+https://github.com/Moyxi-Team/usagi-pkgj-zhCN)'}
KANA = re.compile(r'[\u3040-\u30ff]')
TRADEMARK = re.compile(r'[\u2122\u00ae\u00a9]')
VERSION = re.compile(r'\s*[\(（]\s*\d+(\.\d+)*\s*[\)）]\s*$')
TRIM_TAIL = re.compile(r'\s*[\(\（](Limited Edition|Demo|Trial|Bundle|PS Vita|PSP|PS one Classic|PS1|PS2 Classic)[\)\）]\s*$', re.I)

# 这些文件里绝大多数是欧美扩展包，社区无公认中文名，查了也没用
SKIP_FILES = {'titles_psvdlcs.tsv'}


def api(params, host='en.wikipedia.org'):
    url = 'https://%s/w/api.php?%s' % (host, urllib.parse.urlencode(params))
    for _ in range(3):
        try:
            req = urllib.request.Request(url, headers=UA)
            return json.loads(urllib.request.urlopen(req, timeout=20).read().decode('utf-8'))
        except Exception:
            time.sleep(1.2)
    return {}


def clean(s):
    s = TRADEMARK.sub('', s)
    s = VERSION.sub('', s)
    s = TRIM_TAIL.sub('', s)
    return re.sub(r'\s+', ' ', s).strip()


def batch_langlinks(titles):
    out = {}
    for i in range(0, len(titles), 40):
        chunk = titles[i:i + 40]
        d = api({'action': 'query', 'prop': 'langlinks', 'lllang': 'zh',
                 'titles': '|'.join(chunk), 'format': 'json', 'redirects': 1})
        q = d.get('query', {})
        norm_map = {n['to']: n['from'] for n in q.get('normalized', [])}
        redir_map = {n['to']: n['from'] for n in q.get('redirects', [])}
        for page in q.get('pages', {}).values():
            title = page.get('title')
            langs = page.get('langlinks') or []
            if not title or not langs:
                continue
            src = redir_map.get(title, title)
            src = norm_map.get(src, src)
            out[src] = langs[0].get('*')
        time.sleep(0.15)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--gaps', default=os.path.join(REPO, 'reports', 'gaps.tsv'))
    ap.add_argument('--out', default=os.path.join(BASE, 'data', 'wiki_zh.json'))
    args = ap.parse_args()

    if not os.path.exists(args.gaps):
        raise SystemExit('未找到 %s，请先运行 localize.py 生成缺口清单' % args.gaps)

    names, seen = [], set()
    with open(args.gaps, encoding='utf-8') as f:
        next(f, None)
        for line in f:
            parts = line.rstrip('\n').split('\t')
            if len(parts) < 4 or parts[0] in SKIP_FILES:
                continue
            n = clean(parts[3])
            if not n or n.lower() in seen or KANA.search(n):
                continue
            seen.add(n.lower())
            names.append(n)

    print('待查英文名: %d' % len(names), flush=True)
    got = batch_langlinks(names)
    print('英文维基命中: %d' % len(got), flush=True)

    old = {}
    if os.path.exists(args.out):
        old = json.load(open(args.out, encoding='utf-8'))
    for n in names:
        if got.get(n):
            old[n] = {'zh': got[n], 'src': 'en-wiki-langlink'}

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    json.dump(old, open(args.out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('写出 %s（累计 %d 条）' % (args.out, len(old)))


if __name__ == '__main__':
    main()
