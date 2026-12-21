# 数据包更新后的汉化流程

目标：上游数据表一更新，用最短路径产出新的中文版 VPK，**全程不出现机翻名称**。

## 总览

```
上游新数据表  →  ① fetch  →  ② localize  →  ③ check  →  ④ 补缺口（可选）  →  构建发布
                原始 TSV      套用译名        校验         联网补名
```

## 步骤

### ① 拉取最新原始数据表

```bash
cd tools/i18n
python fetch_sources.py
```

默认取 NoPayStation 官方地址（与 `src/config.cpp` 内置默认一致）：

| 本地文件 | 远端 |
| --- | --- |
| `titles_psvgames.tsv` | `PSV_GAMES.tsv` |
| `titles_psvdlcs.tsv` | `PSV_DLCS.tsv` |
| `titles_pspgames.tsv` | `PSP_GAMES.tsv` |
| `titles_psxgames.tsv` | `PSX_GAMES.tsv` |

需要换镜像：`python fetch_sources.py --base https://your.mirror/tsv/`
文件落到 `tools/i18n/data/incoming/`。

### ② 套用译名

```bash
python localize.py
```

按优先级逐条命中：命名库 → 维基跨语言 → Bangumi 严格校验 → 保留原名。

输出：

- `assets/data/*.tsv`（**只改 Name 列**，其他列原样保留）
- `reports/coverage.json`（各表覆盖率与来源分布）
- `reports/gaps.tsv`（未命中清单）

### ③ 校验

```bash
python check_tsv.py
```

必过项：UTF-8 无 BOM、列数与表头一致、Name 非空、Title ID 格式；PSV/PSP 游戏表中文覆盖率低于 90% 直接判失败——覆盖率异常通常意味着选错了数据源或译名库损坏。

### ④ 补缺口（可选，但要追求零缺口）

```bash
python collect_wiki.py      # 英文维基 → 中文条目标题
python collect_bangumi.py   # Bangumi 候选（只存候选，校验在 localize 里做）
python localize.py && python check_tsv.py
```

两个采集脚本都是**只增不减**的缓存写入，可以反复跑，断网重跑也不会丢已有结果。
DLC 表默认跳过采集：绝大多数是欧美扩展包，社区没有通行中文名，硬起名反而有害。

### ⑤ 构建发布

```bash
cd build && ninja UsagiPKGJ.vpk
```

按 `UsagiPKGj_v<版本>（黑商店封面网格版_中文名取自NPS_修正译名）.vpk` 命名后发 Release。

## 人工补名的三种情况

`reports/gaps.tsv` 拿到后，只对**确实存在通行中文名**的条目补：

1. **官方中文名**（港台/国行发行版名称）——最优。
2. **社区通行译名**（汉化组、论坛、维基长期使用的叫法）。
3. **系列归属明确但单作无译名**——保留原名，不要自造。

补充方式：往 `tools/i18n/data/names_db.tsv` 追加一行，`kind` 选 `tid` / `cid` / `en`，`note` 写来源，重跑 `localize.py` 即永久生效。

## 自动化

| 工作流 | 触发 | 行为 |
| --- | --- | --- |
| `watch-upstream.yml` | 每周一 02:00 / 手动 | 检查上游仓库与四个数据源地址有无更新，有则开 issue |
| `zh-data.yml` | 手动 / 数据源变化 | 跑 fetch → localize → check，把 `assets/data` 变更提成 PR |

`zh-data.yml` **不会自动合并**：数据表 diff 需要人工扫一眼，确认没有被错误数据源污染。

## 排错

| 现象 | 原因 | 处理 |
| --- | --- | --- |
| 覆盖率突然大跌 | 数据源换了格式或拉到了错误文件 | 检查 `data/incoming/*.tsv` 表头与行数 |
| 条目数比上次少很多 | 上游删减，或下载被截断 | 对比 `reports/coverage.json`，重跑 fetch |
| 大量名称变回英文 | `assets/data` 没被重新生成 | 确认 `localize.py --out` 指向 `assets/data` |
| 设备上列表空白 | VPK 里没打进 data 表 | `unzip -l UsagiPKGJ.vpk | grep data/` |
| 中文显示成方块 | 系统字体 `sa0:/data/font/cn0.pvf` 缺失 | 恢复系统字体，或检查 `src/zh_glyphs.hpp` 字形表 |
