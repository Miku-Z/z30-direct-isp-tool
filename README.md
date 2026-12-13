# Z30 Direct-ISP Converter

简体中文 | [English](#english)

离线将尼康灵活色彩 `.NP3`（Flexible Color）或 3D `.cube` 编译为 **1,024 字节** 的 Nikon Z30（EXPEED 6, C 1.20）硬件直出 `.YF4` 文件。

生成的文件包含 EXPEED 6 MIPU 四级寄存器表（`CMAT` 3×3 色彩矩阵、`param+0x64` 65/129 点 RGB 曲线、32 扇区 `HS01` 色度矩阵和 `Y2C_GAIN` 亮度色度增益），**已原生合入 [WonderLantern/wonder-lantern-z30](https://github.com/WonderLantern/wonder-lantern-z30/pull/71) 官方主干（PR #71）**。使用最新官方固件即可直接加载到 `Photo LUT` 槽位（`\Z30\LUT\LUT01.YF4`–`LUT16.YF4`），取景、视频与静图均由机内原厂 ISP 直接渲染，不占用 64 MiB 查表内存池。

> **与上游内置 `.NP3` 转换器的区别**：`wonder-lantern-z30` 官方 GUI 内置的 `np3_basis` 采用免 NX Studio 的 60 基向量线性叠加（零依赖、仅使用 `RG01 + HS01`），适合快捷直转；本工具采用 **NX Studio 原厂 4,930 色块真值采样 + 四级硬件（`CMAT + RG01 + HS01 + Y2C`）非线性联合优化**，产出的 1 KiB `.YF4` 与官方固件字节级通用，适合对强风格 `.NP3` 或 3D `.cube` 追求更高还原精度。

---

## 目录结构

```text
z30-direct-isp-tool/
├── input_np3/                     # 放入待转换的 .NP3 文件
├── nx_export/                     # 生成待导出的 .NEF 与侧车；NX Studio 导出的 TIFF 放回这里
├── input_cube/                    # 放入待转换的 .cube 文件
├── output_yf4/                    # 输出的 LUT01.YF4 ~ LUT16.YF4
├── run.bat                        # Windows 双击运行入口
├── convert.py                     # 命令行入口
├── requirements.txt               # 仅依赖 numpy
├── z30_isp/
│   ├── compiler.py                # EXPEED 6 Direct-ISP 硬件模型拟合与 .YF4 打包
│   ├── hald.py                    # 16-bit TIFF 色卡读取、3D LUT 重建与 ΔE2000 评估
│   └── nx_sidecar.py              # NX Studio .nksc 侧车生成
├── assets/
│   ├── Z30_HaldMaster_v2.NEF      # 4,930 色块 Z30 标准母色卡
│   ├── z30_std_v2_base.npz        # 预提取的 Z30 Standard 基准色块表
│   └── z30_hald_v2_template.nksc  # NX Studio 侧车模板
└── docs/
    └── images/
        └── z30-direct-isp-vs-nx-studio.jpg
```

---

## 使用方法

### 前置条件

- Python 3.10+，执行 `pip install -r requirements.txt` 安装 `numpy`。
- 转换 `.NP3` 需要本机安装 **Nikon NX Studio**，并从 [GitHub Releases](https://github.com/Miku-Z/z30-direct-isp-tool/releases) 下载母色卡 `Z30_HaldMaster_v2.NEF` 放到 `assets/Z30_HaldMaster_v2.NEF`；转换 `.cube` 不需要。
- 相机端刷入包含 [PR #71](https://github.com/WonderLantern/wonder-lantern-z30/pull/71) 的最新版 WonderLantern Z30 固件，优化校准设为 **标准（Standard）**，动态 D-Lighting 设为 **关闭**。

### 转换 `.NP3`

1. 将 `.NP3` 文件复制到 `input_np3/`（建议使用英文或拼音文件名，最多 16 个）。
2. 双击 `run.bat`（或运行 `python convert.py`），工具会将母色卡复制到 `nx_export/` 并生成对应的 `NKSC_PARAM/*.NEF.nksc` 侧车文件。
3. 打开 **NX Studio**，进入 `nx_export/`，按 `Ctrl+A` 全选后按 `Ctrl+E` 导出：
   - 格式：`TIFF (16 位)`
   - LZW 压缩：不勾选
   - 保存位置：与原文件相同的文件夹（`nx_export/`）
   - 不裁剪、不调整尺寸
4. 导出完成后，再次双击 `run.bat`（或运行 `python convert.py`），在 `output_yf4/` 生成 `LUT01.YF4`–`LUT16.YF4`。
5. 将 `output_yf4/` 中的 `.YF4` 复制到 SD 卡的 `\Z30\LUT\` 目录。

### 转换 `.cube`

将 `.cube` 文件复制到 `input_cube/`，双击 `run.bat` 或运行 `python convert.py`，即可直接在 `output_yf4/` 生成对应的 1 KiB `.YF4`。

### 命令行参数

```powershell
# 默认固定文件夹模式
python convert.py

# 指定起始槽位号（例如从 LUT11.YF4 开始）
python convert.py --start-slot 11

# 单文件转换
python convert.py film.cube -o output_yf4/LUT02.YF4 --title "FilmLook"
```

| 参数 | 说明 |
| :--- | :--- |
| `-o, --output <路径>` | 指定输出文件或输出目录 |
| `--slots` | 显式传入路径时按 `LUT01.YF4`–`LUT16.YF4` 命名 |
| `--start-slot <1..16>` | 起始槽位号（默认 `1`） |
| `--title <ASCII>` | 单文件模式下自定义机内标题（最多 31 字符） |
| `--save-cube` | 编译 `.TIF` 时同时保存中间 33³ `.cube` 文件 |

---

## 实拍对比

2026-12-11 在 Nikon Z30（C 1.20）实机正常曝光下拍摄了 4 份不同风格的灵活色彩 `.NP3` 配方（编译器 v3）。每行左侧为机内 1 KiB Direct-ISP 直出 JPEG，右侧为同次快门拍摄的 NEF 在 NX Studio 中套用原始 `.NP3` 导出的 16-bit TIFF。

![Z30 1 KiB Direct-ISP 与 NX Studio 实拍对比](docs/images/z30-direct-isp-vs-nx-studio.jpg)

色差在 `900×600` 缩图上按零位移同帧像素计算（CIE ΔE2000），全图统计如下：

| 配方 | 样张 | CIE ΔE2000 均值 | CIE ΔE2000 中位数 | P95 ΔE2000 | RGB MAE | 均值偏移 `(L*, a*, b*)` |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| `Hidamari_Haruka` | `DSC_8317` | 3.51 | 3.35 | 6.69 | 0.0254 | `(-0.19, -1.10, -2.76)` |
| `Japanesque_Arashida` | `DSC_8318` | 3.92 | 3.26 | 9.45 | 0.0200 | `(+0.49, -2.35, +0.07)` |
| `Yuragi_Hinami` | `DSC_8320` | 4.12 | 3.47 | 8.51 | 0.0244 | `(+1.65, -1.79, +1.10)` |
| `VitalityFilm_Pmango` | `DSC_8319` | 4.42 | 4.01 | 8.60 | 0.0272 | `(+1.38, -0.25, -0.19)` |

实测说明：

- 4 份风格差异较大的配方（含自定义 257 点曲线、强色彩分级与高饱和风格）全图 ΔE2000 均值收敛在 `3.51`–`4.42`（四款均值 `3.99`，中位数 `3.26`–`4.01`），RGB 平均绝对误差在 `0.0200`–`0.0272`（相比早期初版均值 `4.60`、最差 `5.59`，跨风格一致性显著提升）。
- `VitalityFilm_Pmango` 的色相偏移已基本归零（`a* = -0.25, b* = -0.19`），`Yuragi_Hinami` 与 `Japanesque_Arashida` 仍存在轻度亮度或偏绿残差（`ΔL* ≈ +0.5 ~ +1.6`, `Δa* ≈ -1.8 ~ -2.4`）。
- 4 份配方均未出现色带断层或暗部绿雾溢出，原始 NEF 数据不受影响。

---

## 与 NX Studio 的处理差异

| 环节 | Z30 Direct-ISP（本工具） | NX Studio 灵活色彩 |
| :--- | :--- | :--- |
| 处理路径 | 在 Z30 默认 Standard 管线中覆盖 `CMAT`、`param+0x64`（取景 65 点 / 拍照 129 点 RGB 曲线）、32 扇区 `HS01` 与 `Y2C_GAIN`，交由机内原厂 ISP 处理取景、视频与照片 JPEG。 | 在桌面端 RAW 显影管线中对 NEF 原生执行完整 `.NP3` 配方。 |
| 基础调整与曲线 | 通过 4,930 色块色卡采样建立 3D 映射后，再对下游 `B16_0` / `A6_0` 做离线非线性拟合。压暗类配方在中间调可能略亮于参考。 | 原生执行反差、高光、阴影、白色、黑色、饱和度与自定义曲线。 |
| 八色混色与三段调色 | 由 32 扇区 `HS01` 与分通道 `RGB65` + `Y2C_GAIN` 联合近似。受限于固定硬件级数，强局部色相/亮度交互可能存在 `ΔE2000 ≈ 4–6` 残差。 | 在原生混色与三段调色阶段独立执行。 |
| 锐化与清晰度 | 沿用相机端 Standard 优化校准的锐化与清晰度设置，不解析 `.NP3` 内的锐化/中等锐化/清晰度滑块。 | 原生执行配方内的锐化、中等锐化与清晰度参数。 |
| 原始文件 | 原始 NEF 传感器数据完整保留，后期仍可在 NX Studio 中重新套用原始 `.NP3`。 | 可随时修改参数并重新显影。 |

---

## 参考项目

本项目基于以下开源项目的研究成果实现：

- **[WonderLantern/wonder-lantern-z30](https://github.com/WonderLantern/wonder-lantern-z30)**：Nikon Z30 EXPEED 6 MIPU 寄存器分析、`MP01`/`HS01`/`.YF4` 文件结构及机内 `Photo LUT` 槽位框架。
- **[JKWTCN/z7ii-extensions](https://github.com/JKWTCN/z7ii-extensions)**：EXPEED 6 `param+0x64`（65/129 点 RGB 曲线）接口发现与尼康灵活色彩 `.NP3` 硬件适配思路。

---

## English

Offline converter that compiles Nikon Flexible Color `.NP3` presets or 3D `.cube` LUTs into **1,024-byte** Direct-ISP `.YF4` files for Nikon Z30 (EXPEED 6, firmware C 1.20).

Each output file stores all four EXPEED 6 MIPU hardware stages (`CMAT` 3×3 matrix, `param+0x64` 65/129-point RGB curves, 32-sector `HS01` chroma matrix, and `Y2C_GAIN` luminance-dependent chroma curve). **1 KiB Direct-ISP support has been merged into upstream [WonderLantern/wonder-lantern-z30](https://github.com/WonderLantern/wonder-lantern-z30/pull/71) (`main`, PR #71)**—copy generated `.YF4` files to `\Z30\LUT\LUT01.YF4`–`LUT16.YF4` on any recent official build to run directly on the camera ISP without leasing the 64 MiB LUT memory pool.

> **Comparison with upstream's built-in `.NP3` importer**: `wonder-lantern-z30`'s built-in `np3_basis` uses a zero-dependency 60-control linear basis (`RG01 + HS01`, no NX Studio needed) for fast one-click conversion. This tool uses **NX Studio 4,930-patch ground-truth sampling + full 4-stage (`CMAT + RG01 + HS01 + Y2C`) nonlinear joint optimization** and outputs the exact same 1 KiB `.YF4` format for higher accuracy on strongly stylized `.NP3` recipes and arbitrary 3D `.cube` LUTs.

### Requirements

- Python 3.10+ with `numpy` (`pip install -r requirements.txt`).
- When converting `.NP3` files: **Nikon NX Studio** installed locally, plus `Z30_HaldMaster_v2.NEF` downloaded from [GitHub Releases](https://github.com/Miku-Z/z30-direct-isp-tool/releases) and placed at `assets/Z30_HaldMaster_v2.NEF` (not needed for `.cube` files).
- Camera running a WonderLantern Z30 build with [PR #71](https://github.com/WonderLantern/wonder-lantern-z30/pull/71), Picture Control set to **Standard**, Active D-Lighting set to **Off**.

### Workflow

#### Converting `.NP3` presets

1. Copy up to 16 `.NP3` files into `input_np3/` (use ASCII filenames).
2. Run `run.bat` or `python convert.py` to copy the master Hald NEF into `nx_export/` and generate matching `NKSC_PARAM/*.NEF.nksc` sidecars.
3. Open `nx_export/` in **NX Studio**, press `Ctrl+A` then `Ctrl+E`, and export as **16-bit uncompressed TIFF** (disable LZW compression, no cropping or resizing) back into `nx_export/`.
4. Run `run.bat` or `python convert.py` again to compile `LUT01.YF4`–`LUT16.YF4` into `output_yf4/`.
5. Copy the generated `.YF4` files to `\Z30\LUT\` on the camera SD card.

#### Converting `.cube` LUTs

Place `.cube` files into `input_cube/` and run `run.bat` or `python convert.py`. Outputs appear in `output_yf4/`.

### Camera comparison

Four Flexible Color `.NP3` presets were tested at normal exposure on a Nikon Z30 (C 1.20) on December 11, 2026 (compiler v3). The [comparison plate above](#实拍对比) shows the camera 1 KiB Direct-ISP JPEG on the left and the same exposure's NEF developed in NX Studio with the original `.NP3` on the right.

CIE ΔE2000 was computed at `900×600` with zero spatial shift on matched `RAW+JPEG` captures:

| Preset | Frame | Mean ΔE2000 | Median ΔE2000 | P95 ΔE2000 | RGB MAE | Mean bias `(L*, a*, b*)` |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| `Hidamari_Haruka` | `DSC_8317` | 3.51 | 3.35 | 6.69 | 0.0254 | `(-0.19, -1.10, -2.76)` |
| `Japanesque_Arashida` | `DSC_8318` | 3.92 | 3.26 | 9.45 | 0.0200 | `(+0.49, -2.35, +0.07)` |
| `Yuragi_Hinami` | `DSC_8320` | 4.12 | 3.47 | 8.51 | 0.0244 | `(+1.65, -1.79, +1.10)` |
| `VitalityFilm_Pmango` | `DSC_8319` | 4.42 | 4.01 | 8.60 | 0.0272 | `(+1.38, -0.25, -0.19)` |

Notes:

- Across all four diverse presets (including a 257-point custom curve, heavy color grading, and high-saturation styles), full-frame mean ΔE2000 converges to `3.51`–`4.42` (overall mean `3.99`, median `3.26`–`4.01`), with RGB MAE `0.0200`–`0.0272` (down from v1 overall mean `4.60` and worst-case `5.59`).
- `VitalityFilm_Pmango` chroma bias is nearly zero (`a* = -0.25, b* = -0.19`); `Yuragi_Hinami` and `Japanesque_Arashida` retain a mild luma/green residual (`ΔL* ≈ +0.5 to +1.6`, `Δa* ≈ -1.8 to -2.4`).
- Raw NEF sensor data is preserved unchanged and can still be developed with the original `.NP3` in NX Studio.

### References

- **[WonderLantern/wonder-lantern-z30](https://github.com/WonderLantern/wonder-lantern-z30)**: EXPEED 6 MIPU register research on Nikon Z30, `MP01`/`HS01`/`.YF4` binary format, and `Photo LUT` slot infrastructure.
- **[JKWTCN/z7ii-extensions](https://github.com/JKWTCN/z7ii-extensions)**: Discovery of the EXPEED 6 `param+0x64` (65/129-point RGB curve) interface and Flexible Color `.NP3` hardware adaptation concepts.
