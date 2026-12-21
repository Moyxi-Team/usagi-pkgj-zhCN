# -*- coding: utf-8 -*-
"""下载上游数据源的最新四份 TSV 到 data/incoming/。

用法:
    python fetch_sources.py                    # 用内置 NoPayStation 地址
    python fetch_sources.py --base <URL前缀>    # 用镜像/自建源
    python fetch_sources.py --out ../work/in   # 自定义输出目录

默认地址与固件内置默认一致（见 src/config.cpp 的 default_*_url），
可用环境变量 PKGJ_TSV_BASE 覆盖。
"""
import argparse
import os
import sys
import urllib.request

DEFAULT_BASE = 'http://nopaystation.com/tsv/'

FILES = {
    'titles_psvgames.tsv': 'PSV_GAMES.tsv',
    'titles_psvdlcs.tsv': 'PSV_DLCS.tsv',
    'titles_pspgames.tsv': 'PSP_GAMES.tsv',
    'titles_psxgames.tsv': 'PSX_GAMES.tsv',
}

UA = {'User-Agent': 'usagi-pkgj-zhCN/1.0 (+https://github.com/Moyxi-Team/usagi-pkgj-zhCN)'}


def fetch(url, dest):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=120) as r:
        data = r.read()
    if len(data) < 1024:
        raise RuntimeError('返回内容过短，可能被拦截: %s (%d bytes)' % (url, len(data)))
    with open(dest, 'wb') as f:
        f.write(data)
    return len(data)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', default=os.environ.get('PKGJ_TSV_BASE', DEFAULT_BASE))
    ap.add_argument('--out', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'incoming'))
    args = ap.parse_args()

    if not args.base.endswith('/'):
        args.base += '/'
    os.makedirs(args.out, exist_ok=True)

    fail = 0
    for local, remote in FILES.items():
        url = args.base + remote
        dest = os.path.join(args.out, local)
        try:
            n = fetch(url, dest)
            print('[OK]   %-24s %10d bytes  <- %s' % (local, n, url))
        except Exception as e:
            fail += 1
            print('[FAIL] %-24s %s  (%s)' % (local, url, e))

    print('\n输出目录: %s' % os.path.abspath(args.out))
    if fail:
        print('有 %d 个文件下载失败，可加 --base 换镜像源后重试。' % fail)
        sys.exit(1)


if __name__ == '__main__':
    main()
