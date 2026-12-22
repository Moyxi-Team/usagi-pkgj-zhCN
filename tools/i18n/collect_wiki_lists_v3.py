# -*- coding: utf-8 -*-
"""从中文维基游戏列表页抽取「外文名 -> 中文名」对照（严格版）。

表格排版（已核对）:
    PlayStation遊戲列表 / Portable / Vita 表体首两格为「中文名 | 外文名」，
    其后才是开发商/发行商/日期，因此只取前两格配对。
    Vita 表另有 {{tsl|en|English Title|中文名}} 模板写法。

用法:
    python collect_wiki_lists_v3.py --out data/wiki_zh.json --report ../../reports/wiki_lists.tsv
"""
import argparse
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

BASE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(BASE, '..', '..'))
UA = {'User-Agent': 'usagi-pkgj-zhCN/1.0 (+https://github.com/Moyxi-Team/usagi-pkgj-zhCN)'}

PAGES = [
    'PlayStation Vita遊戲列表',
    'PlayStation Portable遊戲列表',
    'PlayStation遊戲列表',
]

CJK = re.compile(r'[\u4e00-\u9fff]')
LATIN = re.compile(r'[A-Za-z]')
KANA = re.compile(r'[\u3040-\u30ff]')
TRADEMARK = re.compile(r'[\u2122\u00ae\u00a9]')
VERSION = re.compile(r'\s*[\(（]\s*\d+(\.\d+)*\s*[\)）]\s*$')
TRIM_TAIL = re.compile(
    r'\s*[\(\（](Limited Edition|Demo|Trial|Bundle|PS Vita|PSP|Minis|PS one Classic|PS1|PS2 Classic)\s*[\)\）]\s*$',
    re.I)
DATEISH = re.compile(r'\d{4}\s*[-/年.]\s*\d{1,2}|\d{1,2}\s*[-/]\s*\d{1,2}\s*[-/]\s*\d{2,4}')
TSL = re.compile(r'\{\{\s*tsl\s*\|([^{}]*)\}\}', re.I)
LINK = re.compile(r'\[\[([^\[\]|]+)(?:\|([^\[\]]+))?\]\]')
REF = re.compile(r'<ref[^>]*?/>|<ref[^>]*?>.*?</ref>', re.S | re.I)
TPL = re.compile(r'\{\{[^{}]*\}\}')
NOTE = re.compile(r'<[^>]+>')

# 明显的非游戏名词（发行商/平台/泛词），出现即丢弃
STOP_ZH = {
    '艺电', '索尼', '任天堂', '世嘉', '卡普空', '科乐美', '万代', '光荣', '微软', '史克威尔',
    '南梦宫', '代理商', '发行商', '开发商', '日本', '北美', '欧洲', '亚洲', '限定版', '体验版',
    '体积', '传说', '无双', '合集', '重制版', '完全版', '廉价版', '同捆版', '下载版',
}
# 中文名里出现这些词，说明抓到的是厂商/地区列而不是游戏名
STOP_TOKEN = re.compile(
    r'^(EA|SCE|SCEA|SCEJ|SCEE)|加拿大|美国|英国|法国|德国|韩国|台湾|香港|工作室|公司|有限|股份|'
    r'娱乐$|互动$|软件$|发行$|制作$|Studios?$', re.I)


def clean(s):
    s = REF.sub('', s)
    s = NOTE.sub('', s)
    s = TRADEMARK.sub('', s)
    s = VERSION.sub('', s)
    s = TRIM_TAIL.sub('', s)
    s = s.replace("'''", '').replace("''", '')
    return re.sub(r'\s+', ' ', s).strip()


def cell_text(cell):
    s = REF.sub('', cell)
    s = LINK.sub(lambda m: (m.group(2) or m.group(1)), s)
    s = TPL.sub('', s)
    s = NOTE.sub('', s)
    return clean(s)


def is_zh_name(s):
    return bool(s) and bool(CJK.search(s)) and not KANA.search(s)


def ok_zh(zh, foreign):
    if not is_zh_name(zh):
        return False
    if not (1 <= len(zh) <= 45):
        return False
    if zh in STOP_ZH:
        return False
    if STOP_TOKEN.search(zh):
        return False
    # 原名里的关键数字必须在中文名里出现（防 地下狂飙2 这类张冠李戴）
    nums = set(re.findall(r'\d+', foreign))
    nums = {n for n in nums if n not in ('1', '0')}
    if nums and not any(n in zh for n in nums):
        return False
    if zh.replace(' ', '').lower() == foreign.replace(' ', '').lower():
        return False
    return True


def ok_foreign(f):
    if not f or not (2 <= len(f) <= 90):
        return False
    if not (LATIN.search(f) or KANA.search(f)):
        return False
    if DATEISH.search(f):
        return False
    if re.match(r'^[\s,\.\)\|\(\-–—/]', f):
        return False
    if f.count(',') > 2:
        return False
    return True


def add(out, foreign, zh, src):
    if ok_foreign(foreign) and ok_zh(zh, foreign):
        out.setdefault(foreign, (zh, src))


def parse_tsl(text, out):
    # 只有出现在行首格（游戏名列）的 tsl 才是标题，开发商列的 tsl 一律不取
    for line in text.split('\n'):
        st = line.strip()
        if not st.startswith('|') or st.startswith('|-') or st.startswith('|}'):
            continue
        first = re.split(r'\|\|', st[1:])[0]
        for m in TSL.finditer(first):
            parts = [p.strip() for p in m.group(1).split('|')]
            if len(parts) < 3:
                continue
            add(out, clean(TPL.sub('', parts[1])), clean(TPL.sub('', parts[2])), 'zh-wiki-list-tsl')


def split_rows(text):
    rows, cur = [], []
    for line in text.split('\n'):
        st = line.strip()
        if st.startswith('|-') or st.startswith('|}') or st.startswith('{|'):
            if cur:
                rows.append(cur)
                cur = []
            continue
        if not st.startswith('|') or st.startswith('|+') or st.startswith('!'):
            continue
        for part in re.split(r'\|\|', st[1:]):
            cur.append(part)
    if cur:
        rows.append(cur)
    return rows


def parse_rows(rows, out):
    for cells in rows:
        if len(cells) < 2:
            continue
        a, b = cell_text(cells[0]), cell_text(cells[1])
        if is_zh_name(a):
            add(out, b, a, 'zh-wiki-list')
        elif is_zh_name(b):
            add(out, a, b, 'zh-wiki-list')


def parse_inline_links(text, out):
    for line in text.split('\n'):
        if not line.strip().startswith('|'):
            continue
        for m in LINK.finditer(line):
            zh = cell_text(m.group(2) or m.group(1))
            if not is_zh_name(zh):
                continue
            tail = line[m.end():m.end() + 80]
            tail = re.split(r'<ref|\{\{|\[\[|\|\||\n|\|', tail)[0]
            add(out, cell_text(tail), zh, 'zh-wiki-list-inline')


def fetch(title):
    url = 'https://zh.wikipedia.org/w/index.php?' + urllib.parse.urlencode(
        {'title': title, 'action': 'raw'})
    for _ in range(3):
        try:
            req = urllib.request.Request(url, headers=UA)
            return urllib.request.urlopen(req, timeout=25).read().decode('utf-8', 'replace')
        except Exception as e:
            print('[warn] %s %r' % (title, e), file=sys.stderr)
            time.sleep(1.5)
    return ''


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=os.path.join(BASE, 'data', 'wiki_zh.json'))
    ap.add_argument('--report', default=os.path.join(REPO, 'reports', 'wiki_lists.tsv'))
    args = ap.parse_args()

    pairs = {}
    for title in PAGES:
        text = fetch(title)
        if not text:
            continue
        before = len(pairs)
        parse_tsl(text, pairs)
        parse_rows(split_rows(text), pairs)
        parse_inline_links(text, pairs)
        print('%s: +%d（累计 %d）' % (title, len(pairs) - before, len(pairs)), flush=True)

    old = {}
    if os.path.exists(args.out):
        old = json.load(open(args.out, encoding='utf-8'))

    # 原有条目做一次质量复核，脏值（如 Volume->体积）剔除
    kept = {}
    for k, v in old.items():
        zh = v['zh'] if isinstance(v, dict) else v
        if ok_foreign(k) and ok_zh(zh, k):
            kept[k] = v
    dropped = len(old) - len(kept)

    added = 0
    for k, (v, src) in pairs.items():
        if k in kept:
            continue
        kept[k] = {'zh': v, 'src': src}
        added += 1

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    json.dump(kept, open(args.out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

    os.makedirs(os.path.dirname(args.report), exist_ok=True)
    with open(args.report, 'w', encoding='utf-8', newline='') as f:
        f.write('foreign\tzh\tsrc\n')
        for k in sorted(pairs):
            f.write('%s\t%s\t%s\n' % (k, pairs[k][0], pairs[k][1]))

    print('原条目 %d，剔除脏值 %d，新增 %d，最终 %d' % (len(old), dropped, added, len(kept)))


if __name__ == '__main__':
    main()
