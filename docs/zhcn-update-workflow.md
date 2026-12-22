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

### ⑥ 从本机 NPS Browser 缓存导入日文标题译名

本机 `nps.cache` 是设备端黑商店显示名的来源，日服条目的中文名以它为准。缓存里改好名字后，把结果同步成命名库增量，再重跑 `localize.py`，四表才会跟着更新。

```powershell
# Windows 侧；改缓存前后都必须关闭 NPS Browser 0.95.exe
powershell -ExecutionPolicy Bypass -File tools\i18n\import_nps_cache.ps1 `
    -Cache "D:\NPS0.95\nps.cache" -Out nps_dump.tsv
```

```bash
python merge_names_db.py --dump nps_dump.tsv --map ../docs/nps-jp-zh-20261222.tsv --dry-run
python merge_names_db.py --dump nps_dump.tsv --map ../docs/nps-jp-zh-20261222.tsv
python localize.py && python check_tsv.py
```

要点：

| 项 | 规则 |
| --- | --- |
| 键选择 | 本体写 `tid`（Title ID）；DLC / 更新 / 主题 / 头像一律写 `cid`（Content ID）。`titles_psvdlcs.tsv` 只认 Content ID 精确命中，写 `tid` 或让脚本按英文名回退会把母游戏名套到 DLC 上 |
| 映射表列 | 至少 `TitleId`、`Pkg`、`中文名` 三列；`Pkg` 用于与缓存条目一对一，避免同一 TitleId 下多条 DLC 串名 |
| 只改 Name | `localize.py` 按原行 `split('\t')` 保真替换，跑完用 `git diff --stat` 核对，除预期条目外不应有其他变化 |
| 缓存回写 | 缓存里有内存旧值，改文件前后都要确认 `NPS Browser 0.95.exe` 已退出，否则改动会被回写覆盖 |

已知限制：表里「已是中文」的行不会因为命名库更新而改写（`localize.py` 遇到中文名直接跳过）。要让旧译名被新译名覆盖，只能手工改那一行，或把该行 Name 复原为原名后重跑。

历史映射留档：`docs/nps-jp-zh-20261222.tsv`（1,566 条，列为 `TitleId` / `Pkg` / `原日文名` / `中文名`）。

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
| DLC 中文名没生效 | 命名库里写成了 `tid` 键，或 Content ID 与表内不一致 | 改成 `cid` 键；`grep <ContentID> assets/data/titles_psvdlcs.tsv` 核对是否同一条 |
| 繁体字混进简体表 | 没装 opencc，`localize.py` 提示"跳过繁简转换" | `pip install opencc-python-reimplemented` 后重跑 |
| 改完缓存又变回日文 | NPS Browser 仍在运行，退出时把内存旧缓存写回 | 关闭 `NPS Browser 0.95.exe` 后再改 `nps.cache` |

## 数据快照

| 日期 | 来源 | 命名库变更 | psvgames | psvdlcs | pspgames | psxgames |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-12-22 | NPS 缓存全量同步 + 日文标题精译 1,566 条 | +1,566（新增 50 / 覆盖 1,516） | 94.4% | 51.1% | 76.8% | 19.5% |

> 覆盖率按 `check_tsv.py` 统计口径；`titles_pspgames.tsv` 长期低于 90% 阈值，属既有缺口，非某次更新引入。
