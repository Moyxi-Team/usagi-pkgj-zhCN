# -*- coding: utf-8 -*-
"""采集 Bangumi 游戏库候选名，只存候选，校验在 localize.py 里离线做。

输入 reports/gaps.tsv，输出 data/bgm_cand.json: {查询名: [{name, name_cn, id}, ...]}

用法:
    python collect_bangumi.py
"""
import argparse
import json
import os
import re
import threading
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

BASE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(BASE, '..', '..'))
UA = {'User-Agent': 'usagi-pkgj-zhCN/1.0 (game-title-lookup)'}
KANA = re.compile(r'[\u3040-\u30ff]')
TRADEMARK = re.compile(r'[\u2122\u00ae\u00a9]')
VERSION = re.compile(r'\s*[\(（]\s*\d+(\.\d+)*\s*[\)）]\s*$')
TRIM_TAIL = re.compile(r'\s*[\(\（](Limited Edition|Demo|Trial|PS Vita|PSP|Minis|PS one Classic|PS1|PS2 Classic|PS3)[\)\）]\s*$', re.I)
TRIM_SUFFIX = re.compile(r'\s*-\s*(Minis|PSP|PS Vita)\s*$', re.I)

SKIP_FILES = {'titles_psvdlcs.tsv'}

lock = threading.Lock()


def clean(q):
    q = TRADEMARK.sub('', q)
    q = VERSION.sub('', q)
    q = TRIM_TAIL.sub('', q)
    q = TRIM_SUFFIX.sub('', q)
    return re.sub(r'\s+', ' ', q).strip()


def search(q):
    url = 'https://api.bgm.tv/search/subject/%s?type=4&responseGroup=small&max_results=8' % urllib.parse.quote(q)
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers=UA)
            return json.loads(urllib.request.urlopen(req, timeout=20).read().decode('utf-8'))
        except Exception as e:
            time.sleep(4 + attempt * 5 if '429' in str(e) else 1.5)
    return {}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--gaps', default=os.path.join(REPO, 'reports', 'gaps.tsv'))
    ap.add_argument('--out', default=os.path.join(BASE, 'data', 'bgm_cand.json'))
    args = ap.parse_args()

    if not os.path.exists(args.gaps):
        raise SystemExit('未找到 %s，请先运行 localize.py 生成缺口清单' % args.gaps)

    cand = json.load(open(args.out, encoding='utf-8')) if os.path.exists(args.out) else {}
    queries, seen = [], set()
    with open(args.gaps, encoding='utf-8') as f:
        next(f, None)
        for line in f:
            parts = line.rstrip('\n').split('\t')
            if len(parts) < 4 or parts[0] in SKIP_FILES:
                continue
            q = clean(parts[3])
            if not q or q.lower() in seen or KANA.search(q) or q in cand:
                continue
            seen.add(q.lower())
            queries.append(q)

    print('待采集: %d（已有缓存 %d）' % (len(queries), len(cand)), flush=True)
    done = [0]

    def work(q):
        d = search(q)
        lst = [{'name': x.get('name') or '', 'name_cn': x.get('name_cn') or '', 'id': x.get('id')}
               for x in (d.get('list') or [])[:8]]
        with lock:
            cand[q] = lst
            done[0] += 1
            if done[0] % 100 == 0:
                print(' ... %d' % done[0], flush=True)
                json.dump(cand, open(args.out, 'w', encoding='utf-8'), ensure_ascii=False)
        time.sleep(0.3)

    with ThreadPoolExecutor(max_workers=3) as ex:
        list(ex.map(work, queries))

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    json.dump(cand, open(args.out, 'w', encoding='utf-8'), ensure_ascii=False)
    print('完成，缓存条目: %d' % len(cand))


if __name__ == '__main__':
    main()
