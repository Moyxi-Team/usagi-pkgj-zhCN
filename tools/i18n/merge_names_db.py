#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把「日文标题 → 中文名」映射合并进命名库 tools/i18n/data/names_db.tsv。

键规则（与 localize.py 的匹配方式对齐，务必遵守）：
  * 本体条目          -> kind=tid，key=Title ID
  * DLC / 更新 / 主题 / 头像 -> kind=cid，key=Content ID
    （titles_psvdlcs.tsv 只认 Content ID 精确命中；用 Title ID 或英文名回退会把
      母游戏名或别家 DLC 名套到 DLC 上，因此 DLC 绝不写 tid 键）

输入：
  --dump  import_nps_cache.ps1 导出的 nps_dump.tsv
  --map   映射表，至少含 TitleId / Pkg / 中文名 三列（可另带「原日文名」列便于审计）

用法：
  python merge_names_db.py --dump nps_dump.tsv --map ../../docs/nps-jp-zh-20261222.tsv
  python merge_names_db.py --dump nps_dump.tsv --map xxx.tsv --dry-run
"""
import argparse
import csv
import os
import re
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DB = os.path.join(BASE, 'data', 'names_db.tsv')

CJK = re.compile(r'[\u4e00-\u9fff]')
KANA = re.compile(r'[\u3040-\u30ff]')
# 更新条目的 TitleName 带 "(1.01)" 版本尾巴，本体表里不该带，写库前剥掉
VER_SUFFIX = re.compile(r'\s*\(\d+(?:\.\d+)+\)\s*$')


def read_tsv(path, encoding='utf-8'):
    with open(path, encoding=encoding, newline='') as f:
        return list(csv.DictReader(f, delimiter='\t'))


def pick(row, *names):
    for n in names:
        if n in row and row[n]:
            return row[n].strip()
    return ''


def load_db(path):
    header = ['kind', 'key', 'zh', 'note']
    rows, index = [], {}
    if not os.path.exists(path):
        return header, rows, index
    with open(path, encoding='utf-8', newline='') as f:
        rd = csv.reader(f, delimiter='\t')
        header = next(rd, header)
        for r in rd:
            if not r:
                continue
            r = (r + [''] * len(header))[:len(header)]
            k = (r[0], r[1])
            if k in index:
                rows[index[k]] = r
            else:
                index[k] = len(rows)
                rows.append(r)
    return header, rows, index


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dump', required=True, help='import_nps_cache.ps1 导出的 nps_dump.tsv')
    ap.add_argument('--map', required=True, help='映射表：TitleId / Pkg / 中文名')
    ap.add_argument('--db', default=DEFAULT_DB, help='命名库路径，默认 tools/i18n/data/names_db.tsv')
    ap.add_argument('--note', default='nps-jp', help='写入 note 列的来源标记')
    ap.add_argument('--dry-run', action='store_true', help='只统计，不写库')
    args = ap.parse_args()

    dump = read_tsv(args.dump, 'utf-8')
    idx = {}
    for r in dump:
        idx[(pick(r, 'TitleId'), pick(r, 'pkg'))] = r

    mapping = read_tsv(args.map, 'utf-8-sig')
    header, rows, index = load_db(args.db)

    stat = {'cid': 0, 'tid': 0, 'updated': 0, 'appended': 0, 'skip_no_cid': 0, 'skip_no_match': 0,
            'skip_no_zh': 0}
    for m in mapping:
        tid, pkg = pick(m, 'TitleId'), pick(m, 'Pkg')
        zh = pick(m, '中文名', 'zh', 'Name')
        zh = VER_SUFFIX.sub('', zh).strip()
        if not zh or not CJK.search(zh):
            stat['skip_no_zh'] += 1
            continue
        d = idx.get((tid, pkg))
        if d is None:
            stat['skip_no_match'] += 1
            continue
        cid = pick(d, 'ContentId')
        is_content = any(d.get(k) == 'True' for k in ('IsDLC', 'IsTheme', 'IsAvatar', 'IsCompPack'))
        # 有 Content ID 的 DLC / 主题 / 头像 / 兼容包写 cid；本体与更新条目（Content ID 常为空）写 tid
        if is_content and cid:
            kind, key = 'cid', cid
        else:
            kind, key = 'tid', tid
        stat[kind] += 1
        row = [kind, key, zh, args.note]
        k = (kind, key)
        if k in index:
            rows[index[k]] = row
            stat['updated'] += 1
        else:
            index[k] = len(rows)
            rows.append(row)
            stat['appended'] += 1

    print('映射 %d 条：cid %d / tid %d；覆盖 %d，新增 %d；跳过（无 Content ID %d / 缓存无此条 %d / 无中文 %d）'
          % (len(mapping), stat['cid'], stat['tid'], stat['updated'], stat['appended'],
             stat['skip_no_cid'], stat['skip_no_match'], stat['skip_no_zh']))

    if args.dry_run:
        return 0

    with open(args.db, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\t'.join(header) + '\n')
        for r in rows:
            f.write('\t'.join(r) + '\n')
    print('命名库已写入 %s（%d 行）' % (args.db, len(rows)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
