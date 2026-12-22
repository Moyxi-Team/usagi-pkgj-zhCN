# -*- coding: utf-8 -*-
"""为 Usagi PKGj 四份数据表批量生成中文名（绝不机翻）。

译名来源优先级（逐条递减，命中即停）:
    1. 命名库 data/names_db.tsv —— TitleId / ContentId / 英文名 精确命中
       （命名库来自 NPS Browser 缓存中已有的官方/社区中文名）
    2. data/wiki_zh.json —— 英文维基条目 → 中文维基条目标题
    3. data/bgm_cand.json —— Bangumi 游戏库候选，做严格校验后采纳
    4. 都不命中 —— 保留原名，并写入 reports/gaps.tsv 待人工补录

只改 Name 列，其余列原样保留。

用法:
    python localize.py                         # 读写默认路径
    python localize.py --src ../work/in --out ../../assets/data
"""
import argparse
import collections
import csv
import difflib
import json
import os
import re
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(BASE, '..', '..'))

try:
    import opencc
    _cc = opencc.OpenCC('t2s')
    to_simplified = _cc.convert
except Exception:                                        # 没装 opencc 也能跑
    to_simplified = lambda s: s
    print('[warn] 未安装 opencc，跳过繁简转换（pip install opencc）', file=sys.stderr)

CJK = re.compile(r'[\u4e00-\u9fff]')
KANA = re.compile(r'[\u3040-\u30ff\u31f0-\u31ff]')
HANGUL = re.compile(r'[\uac00-\ud7af]')
NUM = re.compile(r'\d+')
TRIM_TAIL = re.compile(
    r'\s*[\(\（](Limited Edition|Demo|Trial|Bundle|PS Vita|PSP|Minis|PS one Classic|PS1|PS2 Classic|PS3)[\)\）]\s*$',
    re.I)
TRIM_SUFFIX = re.compile(r'\s*-\s*(Minis|PSP|PS Vita)\s*$', re.I)
# PSV/PSX 表常带地区/语言标记：(KOR) (DEU) (ENG) (French) (German store) (For PS3)
REGION_SUFFIX = re.compile(
    r'\s*[\(\（]\s*(?:KOR|DEU|ENG|JPN|USA|EUR|CHN|TWN|HKG|'
    r'French|German|Spanish|Italian|Russian|Dutch|Portuguese|Korean|Chinese|Japanese|English|'
    r'For PS3|For PS4|PS one Classic|PSOne Classic|PS3|PS4|PSP|PS Vita)[^)\）]*[\)\）]\s*$',
    re.I)
REGION_TAIL = re.compile(r'\s*[-–]\s*(?:Europe|Japan|USA|Asia|Korea|China)\s*(?:Version|Edition)?\s*$', re.I)
VERSION = re.compile(r'\s*[\(（]\s*\d+(\.\d+)*\s*[\)）]\s*$')
TRADEMARK = re.compile(r'[\u2122\u00ae\u00a9]')

FILES = ['titles_psvgames.tsv', 'titles_psvdlcs.tsv', 'titles_pspgames.tsv', 'titles_psxgames.tsv']


def is_zh(s):
    return bool(CJK.search(s)) and not KANA.search(s) and not HANGUL.search(s)


def clean(s):
    s = s.replace('\u3000', ' ').replace('\xa0', ' ')
    s = TRADEMARK.sub('', s)
    s = VERSION.sub('', s)
    return re.sub(r'\s+', ' ', s).strip()


def clean_query(s):
    s = clean(s)
    s = TRIM_TAIL.sub('', s)
    s = TRIM_SUFFIX.sub('', s)
    for _ in range(3):
        before = s
        s = REGION_SUFFIX.sub('', s)
        s = REGION_TAIL.sub('', s)
        if s == before:
            break
    return re.sub(r'\s+', ' ', s).strip()


def norm(s):
    s = clean_query(s).lower()
    s = re.sub(r'^(psv|psp|psx|ps1|ps3|ps vita)\s+', '', s)
    s = re.sub(r'[^\w\u3040-\u30ff\u4e00-\u9fff]+', ' ', s)
    return re.sub(r'\s+', ' ', s).strip()


# ---------------------------------------------------------------- 命名库
def load_names_db(path):
    """返回 (best_tid, best_cid, zh_by_en)；命名库按 kind/key 索引。"""
    best_tid, best_cid, zh_by_en = {}, {}, {}
    if not os.path.exists(path):
        print('[warn] 未找到命名库 %s，将只用维基/Bangumi 补名' % path, file=sys.stderr)
        return best_tid, best_cid, zh_by_en
    with open(path, encoding='utf-8') as f:
        rd = csv.DictReader(f, delimiter='\t')
        for r in rd:
            key, val = r['key'].strip(), to_simplified(r['zh'].strip())
            if not key or not is_zh(val):
                continue
            kind = r['kind'].strip()
            if kind == 'tid':
                best_tid[key] = val
            elif kind == 'cid':
                best_cid[key] = val
            else:
                zh_by_en[key] = val
    return best_tid, best_cid, zh_by_en


# ---------------------------------------------------------------- Bangumi 校验
def judge(query, cands):
    """严格校验 Bangumi 候选：数字/年份必须一致，相似度与词覆盖率达标才采纳。"""
    nq = norm(query)
    if not nq:
        return None
    qnums = set(NUM.findall(nq))
    best = None
    for c in cands:
        zh = (c.get('name_cn') or '').strip()
        nm = (c.get('name') or '').strip()
        if not zh or not is_zh(zh):
            continue
        nn = norm(nm)
        if zh.replace(' ', '') == nm.replace(' ', ''):
            continue                                     # 中文名与原名相同，等于没译
        if qnums and not qnums.issubset(set(NUM.findall(nn))):
            continue                                     # 序号/年份不符，拒绝
        sim = difflib.SequenceMatcher(None, nq, nn).ratio()
        toks = [t for t in nq.split() if len(t) > 2]
        cov = (sum(1 for t in toks if t in nn) / len(toks)) if toks else 1.0
        if nq == nn:
            score = 1.0
        elif nq in nn or nn in nq:
            score = 0.92
        elif sim >= 0.62 and cov >= 0.8:
            score = sim
        else:
            continue
        if best is None or score > best[0]:
            best = (score, to_simplified(zh))
    return best[1] if best else None


# ---------------------------------------------------------------- 主流程
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', default=os.path.join(BASE, 'data', 'incoming'), help='最新原始 TSV 目录')
    ap.add_argument('--out', default=os.path.join(REPO, 'assets', 'data'), help='输出 TSV 目录')
    ap.add_argument('--reports', default=os.path.join(REPO, 'reports'), help='报告目录')
    args = ap.parse_args()

    best_tid, best_cid, zh_by_en = load_names_db(os.path.join(BASE, 'data', 'names_db.tsv'))

    wiki = {}
    p = os.path.join(BASE, 'data', 'wiki_zh.json')
    if os.path.exists(p):
        wiki = {k: v['zh'] if isinstance(v, dict) else v for k, v in json.load(open(p, encoding='utf-8')).items()}
    # 归一化索引：容忍原文与列表里的写法差异（大小写、括号版本标记、标点）
    wiki_norm = {}
    for k, v in wiki.items():
        nk = norm(k)
        if nk and nk not in wiki_norm:
            wiki_norm[nk] = v

    bgm = {}
    p = os.path.join(BASE, 'data', 'bgm_cand.json')
    if os.path.exists(p):
        bgm = json.load(open(p, encoding='utf-8'))

    os.makedirs(args.out, exist_ok=True)
    os.makedirs(args.reports, exist_ok=True)

    coverage = {}
    gaps = []
    for fname in FILES:
        src = os.path.join(args.src, fname)
        if not os.path.exists(src):
            print('[skip] 缺少 %s' % src, file=sys.stderr)
            continue
        # 按原始行保真处理：只替换 Name 字段，其余列与既有转义字符一律不动
        with open(src, encoding='utf-8-sig', newline='') as fh:
            text = fh.read()
        ends_nl = text.endswith('\n')
        lines = text.split('\n')
        header = lines[0].split('\t')
        rows = [ln.split('\t') for ln in lines[1:] if ln]
        ti = header.index('Title ID')
        ci = header.index('Content ID') if 'Content ID' in header else None
        ni = header.index('Name')
        oi = header.index('Original Name') if 'Original Name' in header else None

        stat = collections.Counter()
        for row in rows:
            if len(row) <= ni:
                continue
            old = row[ni]
            if is_zh(clean(old)):
                stat['已是中文'] += 1
                continue
            query = clean_query(old)
            new = None

            # 1) 命名库
            # DLC 表只认 Content ID 精确命中（否则会把母游戏名/别家 DLC 名套到 DLC 上）；
            # 游戏表先按 Title ID 命中本体中文名，再退到英文名归一匹配。
            hit = None
            if fname == 'titles_psvdlcs.tsv':
                if ci is not None and row[ci]:
                    hit = best_cid.get(row[ci])
            else:
                if ti is not None and row[ti]:
                    hit = best_tid.get(row[ti])
                if not hit:
                    for s in ([row[oi]] if oi is not None and row[oi] else []) + [old, query]:
                        w = zh_by_en.get(norm(s))
                        if w:
                            hit = w
                            break
            if hit:
                new, stat['命名库'] = hit, stat['命名库'] + 1
            else:
                # 2) 维基跨语言
                w = wiki.get(query) or wiki.get(clean(old))
                if not w:
                    # 归一化兜底：原名数字必须在译名里出现，防止张冠李戴
                    nq = norm(query)
                    cand = wiki_norm.get(nq)
                    if cand:
                        qn = set(NUM.findall(nq))
                        qn = {n for n in qn if n not in ('0', '1')}
                        if not qn or any(n in cand for n in qn):
                            w = cand
                if w:
                    new, stat['维基跨语言'] = to_simplified(w), stat['维基跨语言'] + 1
                else:
                    # 3) Bangumi 严格校验
                    z = judge(query, bgm.get(query) or [])
                    if z:
                        new, stat['Bangumi'] = z, stat['Bangumi'] + 1

            if new:
                row[ni] = new
            else:
                stat['保留原名'] += 1
                gaps.append([fname, row[ti] if ti is not None else '', row[ci] if ci is not None and row[ci] else '', query])

        dest = os.path.join(args.out, fname)
        with open(dest, 'w', encoding='utf-8', newline='') as fh:
            body = '\n'.join(['\t'.join(header)] + ['\t'.join(r) for r in rows])
            fh.write(body + ('\n' if ends_nl else ''))

        total = len(rows) - stat['保留原名']
        coverage[fname] = {
            'entries': len(rows),
            'translated': total,
            'ratio': round(total / len(rows) * 100, 1) if rows else 0,
            'detail': dict(stat),
        }
        print('%-24s 条目 %6d  中文 %6d (%.1f%%)  %s' % (
            fname, len(rows), total, coverage[fname]['ratio'],
            ' '.join('%s=%d' % (k, v) for k, v in stat.most_common())))

    with open(os.path.join(args.reports, 'coverage.json'), 'w', encoding='utf-8') as f:
        json.dump(coverage, f, ensure_ascii=False, indent=2)

    gap_path = os.path.join(args.reports, 'gaps.tsv')
    with open(gap_path, 'w', encoding='utf-8', newline='') as f:
        w = csv.writer(f, delimiter='\t', lineterminator='\n')
        w.writerow(['file', 'title_id', 'content_id', 'name'])
        w.writerows(gaps)

    print('\n待补名缺口 %d 条 -> %s' % (len(gaps), gap_path))
    print('覆盖率报告 -> %s' % os.path.join(args.reports, 'coverage.json'))


if __name__ == '__main__':
    main()
