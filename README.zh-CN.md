# Usagi PKGj 简体中文版（下游分支）

> 上游项目：[coelhomarcus/usagi-pkgj](https://github.com/coelhomarcus/usagi-pkgj)
> 本仓库是它的 **简体中文下游（fork）**：跟随上游更新，只叠加界面汉化与中文游戏名数据表。

PS Vita 上用来浏览、下载 PKG 内容（游戏 / DLC / 主题 / PSP / PSX）的黑商店客户端，界面全中文，游戏列表直接显示中文名。

---

## 这个版本做了什么

| 项目 | 上游 | 本仓库 |
| --- | --- | --- |
| 界面语言 | 英文 | 简体中文（菜单、按钮、提示、对话框、错误信息） |
| 游戏名称 | 英文/原名 | 中文名优先，查不到保留原名（**不使用机翻**） |
| 数据表来源 | 在线刷新（网络下载） | 内置 `app0:data/*.tsv`，默认不联网覆盖 |
| 中文字体 | — | 运行时复用系统自带 `sa0:/data/font/cn0.pvf`，无需额外装字体 |
| 构建 | conan 依赖 | 增加 `DEPS_LOCAL` 开关，支持本地依赖编译 |

### 中文名数据表现状

| 数据表 | 条目数 | 含中文名 | 覆盖率 |
| --- | ---: | ---: | ---: |
| `titles_psvgames.tsv`（PSV 游戏） | 3,877 | 3,656 | **94.3%** |
| `titles_pspgames.tsv`（PSP 游戏） | 2,463 | 1,892 | **76.8%** |
| `titles_psxgames.tsv`（PS1 游戏） | 1,668 | 326 | 19.5% |
| `titles_psvdlcs.tsv`（PSV DLC） | 21,877 | 1,192 | 5.4% |

DLC 与 PSX 大量条目是欧美商店的季节包、皮肤包、扩展包，社区没有公认中文名，**保留原名而不是硬造或机翻**——这是本项目的硬规则。

---

## 译名从哪来

严格三级来源，全部可溯源，任何一条都不经过机器翻译：

1. **命名库**（`tools/i18n/data/names_db.tsv`）
   从 NPS Browser 缓存（`nps.cache`，34,561 条记录，其中 6,142 条自带中文名）导出，按 TitleId / ContentId / 英文名三种键索引。
2. **英文维基跨语言链接** → 中文维基条目标题。
3. **Bangumi 游戏库候选**，采纳前做三重校验：数字/年份必须一致、序列相似度、有效词覆盖率；不达标直接弃用。

三级都不命中 → 保留原名，并记录进 `reports/gaps.tsv` 等待人工补录。

---

## 安装

1. 从 [Releases](https://github.com/Moyxi-Team/usagi-pkgj-zhCN/releases) 下载最新 `UsagiPKGj_*.vpk`。
2. 用 VitaShell 传到 `ux0:` 或 `uma0:` 任意目录（推荐 `uma0:/工具/游戏工具/黑商店（PKGj）/`）。
3. 安装运行即可，首次进入会自动把内置中文数据表同步到设备缓存。

### 关于「刷新」

本版本默认 **`builtin_db 1`**：点「刷新」时先用 `app0:data/` 里的内置中文表覆盖设备缓存，不会去在线拉取英文表把中文名冲掉。

想要原始的在线英文数据，编辑 `ux0:/data/pkgj/config.txt`：

```
builtin_db 0
```

---

## 构建

需要 [VitaSDK](https://github.com/vitasdk/vdpm)（Linux / WSL）。Windows 下直接交叉链接会报 `Invalid relocation type 25!`，请在 WSL 里构建。

```bash
git clone https://github.com/Moyxi-Team/usagi-pkgj-zhCN.git usagi
cd usagi
mkdir -p build && cd build
cmake .. -DCMAKE_TOOLCHAIN_FILE=$(pwd)/../cross.cmake
ninja UsagiPKGJ.vpk        # 产物 UsagiPKGJ.vpk
```

细节与踩坑记录见 [docs/zhcn-build.md](docs/zhcn-build.md)。

---

## 数据包更新后怎么第一时间汉化

上游/NoPayStation 一放新数据表，按下面四步走，全程不需要机翻，也不需要手工点几千个条目：

```bash
cd tools/i18n
pip install -r requirements.txt

python fetch_sources.py     # ① 拉最新四份原始 TSV 到 data/incoming/
python localize.py          # ② 自动套用译名，产出 assets/data/*.tsv
python check_tsv.py         # ③ 校验（列数/编码/覆盖率），不通过就别打包

# ④ 有缺口时再联网补名（只增不减，可重复运行）
python collect_wiki.py
python collect_bangumi.py
python localize.py && python check_tsv.py
```

然后照常 `ninja UsagiPKGJ.vpk` 打包发布。

自动化的部分：

- **每周一自动巡检**（`.github/workflows/watch-upstream.yml`）——上游仓库或数据源有新提交就自动开 issue 提醒。
- **手动一键跑管线**（`.github/workflows/zh-data.yml`）——Actions 里点 `Run workflow`，自动跑 ①②③ 并把 `assets/data` 的变更提成 PR，人工审 diff 后合并。

完整流程、新增数据源、补名规则见 [docs/zhcn-update-workflow.md](docs/zhcn-update-workflow.md)。

---

## 与上游的差异

新增：

```
assets/data/titles_psvgames.tsv   内置中文数据表
assets/data/titles_psvdlcs.tsv
assets/data/titles_pspgames.tsv
assets/data/titles_psxgames.tsv
src/zh_glyphs.hpp                 中文字形表
tools/i18n/                       汉化工具链（本仓库自有）
docs/                             中文文档
reports/                          覆盖率与缺口报告（CI 产出）
```

修改：

```
src/db.cpp / db.hpp           内置数据库机制（builtin_db 同步、刷新时跳过在线下载）
src/config.cpp / config.hpp   builtin_db 配置项（默认开启）
src/pkgi.cpp                  界面文案汉化、builtin_db 生效
src/menu.cpp, gameview.cpp, browserview.cpp, configeditor.cpp,
src/download.cpp, downloader.cpp, bgld.cpp, customhandler.cpp,
src/gameview.cpp, gridview.cpp, logviewer.cpp, dialog.cpp,
src/install.cpp, update.cpp, vita.cpp, vitahttp.cpp,
src/coverplaceholder.hpp      界面字符串中文化
CMakeLists.txt / cross.cmake  DEPS_LOCAL 依赖开关、assets/data 打包、链接 pthread/stdc++
```

同步上游：

```bash
git remote add upstream https://github.com/coelhomarcus/usagi-pkgj.git   # 已配置可跳过
git fetch upstream && git merge upstream/master
```

汉化改动集中在字符串与 `assets/data`，冲突时以上游逻辑为准，重跑工具链生成数据表即可。

---

## 许可

跟随上游，见 [LICENSE](LICENSE)。本项目仅提供本地化补丁与名称数据，不包含任何游戏内容，也不提供下载源。
