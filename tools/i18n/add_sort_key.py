# -*- coding: utf-8 -*-
"""为数据表追加拼音排序键列（Sort Key）。

PKGj 固件端只有 UTF-8 字节比较，中文名直接排序不是 A→Z。这里为每张表
追加一列隐藏列 Sort Key，内容是名称的拼音全拼（小写、空格分隔），
固件端 `compare_natural()` 用它做「中文 A→Z + 数字自然序」排序。

规则：
  * 中文块用 pypinyin 转全拼（多音字取常用读音）
  * 连续的 ASCII 字母/数字整体保留（"MLB" -> "mlb"，"12" -> "12"）
  * 假名用 unidecode 转罗马字，其他符号丢弃
  * 名称只剩符号时该列为空，固件端会回退到原始名称

用法:
    python add_sort_key.py                    # 处理 assets/data 全部表
    python add_sort_key.py --dir <目录>        # 处理指定目录
    python add_sort_key.py --check            # 只检查不写入
"""
import argparse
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

COLUMN = 'Sort Key'
CJK_RE = re.compile(r'[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]+')
KANA_RE = re.compile(r'[\u3040-\u30ff\u31f0-\u31ff]')

try:
    from pypinyin import lazy_pinyin, Style
except ImportError:                                      # pragma: no cover
    print('[error] 缺少 pypinyin：pip install pypinyin unidecode', file=sys.stderr)
    raise

try:
    from unidecode import unidecode
except ImportError:                                      # pragma: no cover
    def unidecode(s):
        return s


def sort_key(name):
    """把名称转成可排序的 ASCII 键（拼音全拼）。"""
    if not name:
        return ''

    segments, last = [], 0
    for m in CJK_RE.finditer(name):
        if m.start() > last:
            segments.append((False, name[last:m.start()]))
        segments.append((True, m.group()))
        last = m.end()
    if last < len(name):
        segments.append((False, name[last:]))

    parts = []
    for is_cjk, seg in segments:
        if is_cjk:
            parts.extend(lazy_pinyin(seg, style=Style.NORMAL))
        else:
            if KANA_RE.search(seg):
                seg = unidecode(seg)
            parts.append(seg)

    key = unidecode(' '.join(parts)).lower()
    key = re.sub(r'[^a-z0-9]+', ' ', key)
    return re.sub(r'\s+', ' ', key).strip()


def process(path, write=True):
    raw = open(path, 'rb').read()
    if raw.startswith(b'\xef\xbb\xbf'):
        raw = raw[3:]
    text = raw.decode('utf-8')
    ends_nl = text.endswith('\n')
    lines = text.split('\n')
    if lines and lines[-1] == '':
        lines.pop()

    header = lines[0].split('\t')
    if 'Name' not in header:
        raise SystemExit('%s 缺少 Name 列' % path)
    ni = header.index('Name')

    if COLUMN in header:
        ki = header.index(COLUMN)
        new_header = header
    else:
        ki = len(header)
        new_header = header + [COLUMN]

    rows, empty = [], 0
    for line in lines[1:]:
        if line == '':
            continue
        f = line.split('\t')
        name = f[ni] if len(f) > ni else ''
        key = sort_key(name)
        if not key:
            empty += 1
        while len(f) < ki:
            f.append('')
        if len(f) == ki:
            f.append(key)
        else:
            f[ki] = key
        rows.append('\t'.join(f))

    body = '\n'.join(['\t'.join(new_header)] + rows) + ('\n' if ends_nl or True else '')
    if write:
        with open(path, 'w', encoding='utf-8', newline='\n') as fh:
            fh.write(body)
    return len(rows), empty


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dir', default=os.path.join(REPO, 'assets', 'data'))
    ap.add_argument('--check', action='store_true')
    args = ap.parse_args()

    bad = 0
    for fname in FILES:
        path = os.path.join(args.dir, fname)
        if not os.path.exists(path):
            print('[warn] 缺少 %s' % path)
            continue
        rows, empty = process(path, write=not args.check)
        print('%-24s 条目 %6d  空键 %3d %s' % (
            fname, rows, empty, '(仅检查)' if args.check else ''))
        bad += empty
    print('\n完成，空键合计 %d（这些条目排序时回退到原始名称）' % bad)


if __name__ == '__main__':
    main()
