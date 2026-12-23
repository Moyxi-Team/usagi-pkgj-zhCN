# -*- coding: utf-8 -*-
"""校验 assets/data 下四份 TSV 是否可安全打包进 VPK。

检查项:
    * 文件存在、UTF-8 无 BOM、LF 换行
    * 表头含 Title ID / Name
    * 每行列数与表头一致（错位会导致固件端解析崩溃）
    * Name 非空，Title ID 形如 PCSG00001（9 位）
    * 关键表（PSV 游戏 / PSP 游戏）中文覆盖率不低于阈值

用法:
    python check_tsv.py
    python check_tsv.py --dir ../../assets/data --min-ratio 90
"""
import argparse
import csv
import os
import re
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(BASE, '..', '..'))
FILES = [
    'titles_psvgames.tsv',
    'titles_psvdlcs.tsv',
    'titles_psvdemos.tsv',
    'titles_psvthemes.tsv',
    'titles_psmgames.tsv',
    'titles_pspgames.tsv',
    'titles_pspdlcs.tsv',
    'titles_psxgames.tsv',
]
RATIO_FILES = {'titles_psvgames.tsv', 'titles_pspgames.tsv'}

CJK = re.compile(r'[\u4e00-\u9fff]')
KANA = re.compile(r'[\u3040-\u30ff\u31f0-\u31ff]')
HANGUL = re.compile(r'[\uac00-\ud7af]')
TITLE_ID = re.compile(r'^[A-Z]{4}\d{5}$')


def is_zh(s):
    return bool(CJK.search(s)) and not KANA.search(s) and not HANGUL.search(s)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dir', default=os.path.join(REPO, 'assets', 'data'))
    ap.add_argument('--min-ratio', type=float, default=90.0)
    args = ap.parse_args()

    errors, warnings = [], []
    for fname in FILES:
        path = os.path.join(args.dir, fname)
        if not os.path.exists(path):
            errors.append('缺少文件 %s' % path)
            continue

        raw = open(path, 'rb').read()
        if raw.startswith(b'\xef\xbb\xbf'):
            errors.append('%s 含 BOM，固件端会读错第一列' % fname)
        if b'\r\n' in raw:
            warnings.append('%s 使用 CRLF 换行' % fname)

        with open(path, encoding='utf-8-sig', newline='') as f:
            rows = list(csv.reader(f, delimiter='\t'))
        header, data = rows[0], rows[1:]
        for col in ('Title ID', 'Name'):
            if col not in header:
                errors.append('%s 缺少列 %s' % (fname, col))

        ncols = len(header)
        bad = [i for i, r in enumerate(data, start=2) if len(r) != ncols]
        if bad:
            errors.append('%s 有 %d 行列数不等于表头（行号示例: %s）' % (fname, len(bad), bad[:5]))

        ni = header.index('Name') if 'Name' in header else None
        ti = header.index('Title ID') if 'Title ID' in header else None
        if ni is None:
            continue
        empty = sum(1 for r in data if len(r) > ni and not r[ni].strip())
        if empty:
            errors.append('%s 有 %d 条 Name 为空' % (fname, empty))

        if ti is not None:
            badid = [r[ti] for r in data if len(r) > ti and r[ti] and not TITLE_ID.match(r[ti])]
            if badid:
                warnings.append('%s 有 %d 个 Title ID 格式异常（示例: %s）' % (fname, len(badid), badid[:3]))

        zh = sum(1 for r in data if len(r) > ni and is_zh(r[ni]))
        ratio = zh / len(data) * 100 if data else 0
        line = '%-24s 条目 %6d  中文 %6d  %5.1f%%' % (fname, len(data), zh, ratio)
        if fname in RATIO_FILES and ratio < args.min_ratio:
            errors.append('%s 中文覆盖率 %.1f%% 低于阈值 %.0f%%' % (fname, ratio, args.min_ratio))
            line += '  < 低阈值'
        print(line)

    for w in warnings:
        print('[warn] %s' % w)
    if errors:
        print('')
        for e in errors:
            print('[error] %s' % e)
        sys.exit(1)
    print('\n校验通过。')


if __name__ == '__main__':
    main()
