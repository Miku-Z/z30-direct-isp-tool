# Z30 Direct-ISP Converter

简体中文 | [English](#english)

离线将尼康灵活色彩 `.NP3`（Flexible Color）或 3D `.cube` 编译为 **1,024 字节** 的 Nikon Z30（EXPEED 6, C 1.20）硬件直出 `.YF4` 文件。

生成的文件包含 EXPEED 6 MIPU 寄存器表（`CMAT` 3×3 色彩矩阵、`param+0x64` 65/129 点 RGB 曲线、32 扇区 `HS01` 色度矩阵和 `Y2C_GAIN` 亮度色度增益），配合支持 `RG01` Direct-ISP 补丁的 WonderLantern Z30 固件加载到 `Photo LUT` 槽位（`\Z30\LUT\LUT01.YF4`–`LUT16.YF4`），不占用 64 MiB 查表内存池。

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
- 转换 `.NP3` 需要本机安装 **Nikon NX Studio**；转换 `.cube` 不需要。
- 相机端将优化校准设为 **标准（Standard）**，动态 D-Lighting 设为 **关闭**。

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

2026-12-11 在 Nikon Z30（C 1.20）实机拍摄了 4 份不同风格的灵活色彩 `.NP3` 配方。每行左侧为机内 1 KiB Direct-ISP 直出 JPEG，右侧为同次快门拍摄的 NEF 在 NX Studio 中套用原始 `.NP3` 导出的 16-bit TIFF。

![Z30 1 KiB Direct-ISP 与 NX Studio 实拍对比](docs/images/z30-direct-isp-vs-nx-studio.jpg)

色差在 `900×600` 缩图上按零位移同帧像素计算（CIE ΔE2000），全图统计如下：

| 配方 | 样张 | 曝光条件 | CIE ΔE2000 均值 | CIE ΔE2000 中位数 | 平滑区 ΔE2000 中位数 | RGB MAE |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: |
| `Hidamari_Haruka` | `DSC_8305` | 正常曝光 | 2.45 | 2.00 | 2.08 | 0.0116 |
| `VitalityFilm_Pmango` | `DSC_8312` | 正常曝光 | 4.92 | 4.28 | 4.08 | 0.0417 |
| `Yuragi_Hinami` | `DSC_8311` | 正常曝光 | 5.59 | 5.18 | 4.95 | 0.0331 |
| `Japanesque_Arashida` | `DSC_8308` | 暗光 | 5.42 | 5.50 | 5.46 | 0.0183 |

实测说明：

- 仅 `Hidamari_Haruka` 达到 `ΔE2000 = 2.45`（中位 `2.00`）；其余 3 份偏压暗或强风格配方的全图均值在 `4.92`–`5.59`。
- 在 `VitalityFilm_Pmango` 与 `Yuragi_Hinami` 的正常曝光样本中，机内直出在中间调比 NX Studio 略亮约 `+0.04`–`+0.06`（约 0.15–0.25 EV），并伴随轻微偏青绿（`G/B` 偏高约 `+0.03`–`+0.04`）。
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

Each output file stores EXPEED 6 MIPU hardware tables (`CMAT` 3×3 matrix, `param+0x64` 65/129-point RGB curves, 32-sector `HS01` chroma matrix, and `Y2C_GAIN` luminance-dependent chroma curve). Used with a WonderLantern Z30 firmware build that supports `RG01` Direct-ISP slots (`\Z30\LUT\LUT01.YF4`–`LUT16.YF4`), it runs directly on the camera ISP without leasing the 64 MiB LUT memory pool.

### Requirements

- Python 3.10+ with `numpy` (`pip install -r requirements.txt`).
- **Nikon NX Studio** installed locally when converting `.NP3` files (not needed for `.cube` files).
- Camera Picture Control set to **Standard**, Active D-Lighting set to **Off**.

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

Four Flexible Color `.NP3` presets were tested on a Nikon Z30 (C 1.20) on December 11, 2026. The [comparison plate above](#实拍对比) shows the camera 1 KiB Direct-ISP JPEG on the left and the same exposure's NEF developed in NX Studio with the original `.NP3` on the right.

CIE ΔE2000 was computed at `900×600` with zero spatial shift on matched `RAW+JPEG` captures:

| Preset | Frame | Exposure | Mean ΔE2000 | Median ΔE2000 | Flat-area median ΔE2000 | RGB MAE |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: |
| `Hidamari_Haruka` | `DSC_8305` | Normal | 2.45 | 2.00 | 2.08 | 0.0116 |
| `VitalityFilm_Pmango` | `DSC_8312` | Normal | 4.92 | 4.28 | 4.08 | 0.0417 |
| `Yuragi_Hinami` | `DSC_8311` | Normal | 5.59 | 5.18 | 4.95 | 0.0331 |
| `Japanesque_Arashida` | `DSC_8308` | Underexposed | 5.42 | 5.50 | 5.46 | 0.0183 |

Notes:

- Only `Hidamari_Haruka` measured `ΔE2000 = 2.45` (median `2.00`); the other three higher-contrast or darker presets currently measure `4.92`–`5.59`.
- In normal-exposure shots of `VitalityFilm_Pmango` and `Yuragi_Hinami`, midtones render slightly brighter (`+0.04`–`+0.06`, ~0.15–0.25 EV) with a mild cyan-green shift (`+0.03`–`+0.04` in G/B) compared with NX Studio.
- Raw NEF sensor data is preserved unchanged and can still be developed with the original `.NP3` in NX Studio.

### References

- **[WonderLantern/wonder-lantern-z30](https://github.com/WonderLantern/wonder-lantern-z30)**: EXPEED 6 MIPU register research on Nikon Z30, `MP01`/`HS01`/`.YF4` binary format, and `Photo LUT` slot infrastructure.
- **[JKWTCN/z7ii-extensions](https://github.com/JKWTCN/z7ii-extensions)**: Discovery of the EXPEED 6 `param+0x64` (65/129-point RGB curve) interface and Flexible Color `.NP3` hardware adaptation concepts.
