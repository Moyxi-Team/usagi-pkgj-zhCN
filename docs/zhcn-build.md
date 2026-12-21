# 构建说明（VitaSDK / WSL）

## 环境

| 项 | 要求 |
| --- | --- |
| 工具链 | [VitaSDK](https://github.com/vitasdk/vdpm)（arm-vita-eabi） |
| 依赖 | fmt、Boost(headers)、cereal、libzip、imgui、vitasqlite、libpng16、jpeg、z |
| 构建系统 | CMake ≥ 3.20 + Ninja |
| 系统 | Linux 或 WSL2（**不要**用 Windows 原生 vitasdk 交叉编译，见下） |

## 标准构建

```bash
mkdir -p build && cd build
cmake .. -DCMAKE_TOOLCHAIN_FILE=$(pwd)/../cross.cmake
ninja UsagiPKGJ.vpk
```

产物：`build/UsagiPKGJ.vpk`

## 已知坑

### 1. Windows 原生交叉链接失败

Windows 版 vitasdk 生成 ELF 时会报：

```
Invalid relocation type 25!
```

原因是 GNU ld 对 PAX 相对重定位处理不同。改用 WSL/Linux 下的 vitasdk 即正常。

### 2. 依赖缺失时用 `DEPS_LOCAL`

没有 conan 环境、或依赖装在本地目录时，把 `deps_local.cmake` 放到仓库根（已被 `.gitignore` 排除），然后：

```bash
cmake .. -DCMAKE_TOOLCHAIN_FILE=$(pwd)/../cross.cmake -DDEPS_LOCAL=ON
```

`deps_local.cmake` 里按需声明 `fmt::fmt`、`Boost::headers`、`cereal::cereal`、`libzip::zip`、`imgui::imgui`、`vitasqlite::vitasqlite` 等 imported target，模板见仓库根 `deps_local.cmake.sample`。

### 3. 必须链接 `pthread` / `stdc++` / `png16`

`cross.cmake` 里已加：

- `png` → `png16`（新版 libpng 的 target 名）
- `stdc++`：C++ 异常与标准库符号
- `pthread`：workerpool 用到

去掉会报大量 undefined reference。

### 4. 数据表必须打进 VPK

`cross.cmake` 的 `vita_create_vpk()` 里显式列出：

```
${CMAKE_CURRENT_SOURCE_DIR}/assets/data/titles_psvgames.tsv data/titles_psvgames.tsv
${CMAKE_CURRENT_SOURCE_DIR}/assets/data/titles_psvdlcs.tsv  data/titles_psvdlcs.tsv
${CMAKE_CURRENT_SOURCE_DIR}/assets/data/titles_pspgames.tsv data/titles_pspgames.tsv
${CMAKE_CURRENT_SOURCE_DIR}/assets/data/titles_psxgames.tsv data/titles_psxgames.tsv
```

漏了其中之一，运行时读 `app0:data/xxx.tsv` 会拿到空表（列表空白但不报错）。

## 验证

```bash
# VPK 内应能看到四份数据表
unzip -l UsagiPKGJ.vpk | grep data/
```

## 中文字体

不打包字体。运行时从 `sa0:/data/font/cn0.pvf`（系统固件自带中文点阵/矢量字体）加载字形，`src/zh_glyphs.hpp` 提供界面用到的常用字重映射。若设备删过字体文件导致中文显示为方块，恢复系统字体即可。
