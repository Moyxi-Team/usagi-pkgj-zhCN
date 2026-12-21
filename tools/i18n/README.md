# 数据表汉化工具链

把上游最新的四份数据表（PSV / PSV DLC / PSP / PSX）批量补上中文名，输出可直接打包进 VPK 的 `assets/data/*.tsv`。

**本工具链不做机翻。** 译名只来自三类可信来源，命中不了就保留原名并进缺口清单：

| 优先级 | 来源 | 数据文件 | 说明 |
| --- | --- | --- | --- |
| 1 | 命名库 | `data/names_db.tsv` | 从 NPS Browser 缓存里抽出的既有官方/社区中文名，按 TitleId、ContentId、英文名三种键索引 |
| 2 | 英文维基跨语言链接 | `data/wiki_zh.json` | 英文条目 → 中文条目标题 |
| 3 | Bangumi 游戏库 | `data/bgm_cand.json` | 只存候选，采纳前做数字/年份一致性 + 相似度 + 词覆盖率三重校验 |
| 4 | 保留原名 | `reports/gaps.tsv` | 待人工补录，补完并入命名库即可永久生效 |

## 目录

```
tools/i18n/
├── fetch_sources.py        下载上游最新四份 TSV 到 data/incoming/
├── localize.py             主管线：套用译名，输出 assets/data/*.tsv + 报告
├── collect_wiki.py         采集维基跨语言中文名（补 data/wiki_zh.json）
├── collect_bangumi.py      采集 Bangumi 候选（补 data/bgm_cand.json）
├── check_tsv.py            打包前校验（列数/编码/覆盖率）
├── requirements.txt
└── data/
    ├── names_db.tsv        命名库快照（kind/key/zh/note）
    ├── wiki_zh.json        维基中文名缓存
    └── bgm_cand.json       Bangumi 候选缓存
```

## 流程

```bash
pip install -r requirements.txt

cd tools/i18n
python fetch_sources.py        # 1. 拉最新原始数据 -> data/incoming/
python localize.py             # 2. 套译名 -> ../../assets/data/ + ../../reports/
python check_tsv.py            # 3. 打包前校验

# 命中不了的缺口，可选联网补名（需要网络，可重复运行，只增不减）
python collect_wiki.py
python collect_bangumi.py
python localize.py && python check_tsv.py
```

缺口清单在 `reports/gaps.tsv`，覆盖率在 `reports/coverage.json`。

## 人工补名

1. 打开 `reports/gaps.tsv`，挑出要补的条目。
2. 查证官方/社区通行译名（**不要机翻**）。
3. 追加到 `tools/i18n/data/names_db.tsv`，`kind` 取 `tid`（TitleId）、`cid`（ContentId）或 `en`（英文名归一后的小写形式），`note` 写来源。
4. 重跑 `localize.py`，该条目会立刻变成中文。

## 命令参数

```bash
python fetch_sources.py --base http://mirror.example/tsv/   # 换源
python localize.py --src data/incoming --out ../../assets/data
python check_tsv.py --min-ratio 90                          # 关键表中文覆盖率阈值
```

## 数据来源说明

- 原始数据表默认取固件内置的 NoPayStation 地址（与 `src/config.cpp` 的 `default_*_url` 一致）。
- 命名库由 NPS Browser 缓存（`nps.cache`，34,561 条记录，其中 6,142 条含中文）导出，覆盖 PSV/PSP/PSX 与部分 DLC。
- DLC 与 PSX 大量条目是欧美商店扩展包，社区无公认中文名，工具链会保留原名而不硬造。
