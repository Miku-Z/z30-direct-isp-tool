# Z30 Direct-ISP Converter

将尼康云创 `.NP3`（Flexible Color）或 3D `.cube` 离线编译为 **1,024 字节** 的 Nikon Z30（EXPEED 6, C 1.20）硬件直出 `.YF4` 文件。

输出文件使用 EXPEED 6 MIPU 硬件管线（`CMAT` + `param+0x64` 65/129 点 RGB 曲线 + 32 扇区 `HS01` + `Y2C_GAIN`），配合支持 `RG01` Direct-ISP 补丁的固件在机内直接运行，不占用 64 MiB LUT 内存池。

---

## 目录结构

```text
z30-direct-isp-tool/
├── input_np3/                  # 1. 待转换的 .NP3 放这里
├── nx_export/                  # 2. 自动生成的待导出 .NEF；NX Studio 导出的 TIFF 也放这里
├── input_cube/                 #    （可选）现成的 .cube 文件放这里
├── output_yf4/                 # 3. 最终生成的 LUT01.YF4 ~ LUT16.YF4
├── run.bat                     # Windows 双击入口
├── convert.py                  # 命令行入口
├── requirements.txt            # 仅依赖 numpy
├── z30_isp/                    # 核心模块
│   ├── compiler.py             # EXPEED 6 Direct-ISP 硬件参数求解与 .YF4 打包
│   ├── hald.py                 # 16-bit TIFF 色卡读取、3D LUT 拟合与 ΔE2000 评估
│   └── nx_sidecar.py           # NX Studio .nksc 侧车生成
└── assets/
    ├── Z30_HaldMaster_v2.NEF   # 4,930 色块 Z30 标准母色卡
    ├── z30_std_v2_base.npz     # 预提取的 Z30 Standard 基准色块表
    └── z30_hald_v2_template.nksc
```

---

## 使用方法

### 依赖
- Python 3.10+，`pip install -r requirements.txt`（仅需 `numpy`）
- 转换 `.NP3` 需要本机安装 **Nikon NX Studio**（转换 `.cube` 不需要）
- 相机端优化校准请设为 **`标准 [SD]`**，动态 D-Lighting 设为 **关闭**

### 转换 `.NP3`（固定文件夹流程）

1. 把要转换的 `.NP3` 文件放进 `input_np3/`（建议文件名用英文或拼音，最多 16 个）；
2. 双击 `run.bat`（或运行 `python convert.py`），工具会把母色卡复制进 `nx_export/` 并自动生成对应的 `.nksc` 侧车文件；
3. 打开 **NX Studio**，进入 `nx_export/` → `Ctrl+A` 全选 → `Ctrl+E` 导出：
   - 格式：`TIFF (16 位)`
   - LZW 压缩：不勾选
   - 保存位置：与原文件相同的文件夹（`nx_export/`）
4. 导出完成后，再次双击 `run.bat`（或运行 `python convert.py`），自动在 `output_yf4/` 生成 `LUT01.YF4 ~ LUT16.YF4`；
5. 将 `output_yf4/` 里的 `.YF4` 复制到相机 SD 卡的 `\Z30\LUT\` 目录。

### 转换 `.cube`

把 `.cube` 文件放进 `input_cube/`，双击 `run.bat` 即可直接在 `output_yf4/` 生成对应的 1 KiB `.YF4`。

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
| `--slots` | 显式传路径时按 `LUT01..16.YF4` 命名 |
| `--start-slot <1..16>` | 起始槽位号（默认 `1`） |
| `--title <ASCII>` | 单文件模式自定义机内标题（≤31 字符） |
| `--save-cube` | 编译 `.TIF` 时同时保存中间 `33³` `.cube` 文件 |

---

## 真机实测（Nikon Z30 C 1.20 vs NX Studio）

同次快门 `RAW+JPEG` 零位移对比（机内 1 KiB Direct-ISP JPG vs 同帧 NEF 经 NX Studio 官方导出 16-bit TIFF）：

| 配方 | CIE ΔE2000 均值 | CIE ΔE2000 中位数 | RGB MAE |
| :--- | :---: | :---: | :---: |
| `Hidamari_Haruka`（正常曝光 `DSC_8305`） | 2.45 | 2.00 | 0.0116 |
| `Hidamari_Haruka`（暗光 `DSC_8307`） | 2.81 | 2.52 | 0.0170 |
| `VitalityFilm_Pmango`（暗光 `DSC_8309`） | 3.29 | 3.22 | 0.0255 |
| `Yuragi_Hinami`（极暗光 `DSC_8310`） | 5.20 | 3.44 | 0.0246 |
| `Japanesque_Arashida`（极暗光 `DSC_8308`） | 5.42 | 5.50 | 0.0183 |

---

## 参考项目

本项目基于以下开源项目的研究成果实现：

- **[WonderLantern/wonder-lantern-z30](https://github.com/WonderLantern/wonder-lantern-z30)**：Nikon Z30 EXPEED 6 MIPU 寄存器分析、`MP01`/`HS01`/`.YF4` 文件结构及机内 `Photo LUT` 槽位架构。
- **[JKWTCN/z7ii-extensions](https://github.com/JKWTCN/z7ii-extensions)**：EXPEED 6 `param+0x64`（65/129 点 RGB 曲线）接口发现与尼康灵活色彩 `.NP3` 硬件适配思路。
