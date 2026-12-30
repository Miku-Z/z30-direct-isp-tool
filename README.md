<div align="center">

# 🎨 Z30 Direct-ISP Converter

**全系 Nikon EXPEED 6 离线 1 KiB 硬件直出色彩工具箱**

[![EXPEED 6](https://img.shields.io/badge/Nikon-EXPEED%206-F7C600?style=for-the-badge&logoColor=111111)](#支持机型与跨机身标定)
[![Output Size](https://img.shields.io/badge/.YF4%20Size-1%2C024%20Bytes-00B894?style=for-the-badge)](#工作原理一览)
[![Zero NX Studio](https://img.shields.io/badge/Flexible%20Color-0%20依赖%20NX%20Studio-0984E3?style=for-the-badge)](#30-秒快速上手)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](#环境准备)
[![PR #71 & #142](https://img.shields.io/badge/Upstream-PR%20%2371%20%26%20%23142%20Merged-6C5CE7?style=for-the-badge)](https://github.com/WonderLantern/wonder-lantern-z30)
[![License](https://img.shields.io/badge/License-WLCL%202.0%20Terms-E17055?style=for-the-badge)](LICENSE)

<p>
  <b>简体中文</b> ·
  <a href="README.en.md">English</a> ·
  <a href="calibrate/README.md">5 分钟跨机身标定</a> ·
  <a href="whitebox/README.md">白盒算法详解</a> ·
  <a href="docs/ARCHITECTURE.md">EXPEED 6 硬件原理</a> ·
  <a href="CHANGELOG.md">版本演进</a>
</p>

</div>

---

将 **尼康灵活色彩 `.NP3`**（Flexible Color）、**传统 `.NP3`** 或 **任意 3D `.cube` LUT** 编译为仅 **1,024 字节** 的 EXPEED 6 原生硬件寄存器文件（`.YF4`）。放入 SD 卡后，由机内原厂 ISP 直接渲染 **取景、视频与静图 JPEG**，**不占用 64 MiB 3D LUT 内存池**，且原始 NEF 100% 无损保留。

> [!TIP]
> **已原生合入官方固件**：1 KiB Direct-ISP 格式（[PR #71](https://github.com/WonderLantern/wonder-lantern-z30/pull/71)）与 EXPEED 6 32 扇区 `HS01` 补码硬件修复（[PR #142](https://github.com/WonderLantern/wonder-lantern-z30/pull/142)）均已合并至 [WonderLantern/wonder-lantern-z30](https://github.com/WonderLantern/wonder-lantern-z30) 主干，生成的 `.YF4` 可直接放进最新官方固件使用。

---

## ✨ 三大核心能力

| 模块 | 适用文件 | 是否需要 NX Studio | 特点与速度 |
| :--- | :--- | :---: | :--- |
| 🟢 **白盒主力引擎** (`whitebox/`) | 尼康灵活色彩 `.NP3` (`0310 / 0x20`) | **不需要** | 从尼康工坊（NX Studio）灵活色彩引擎逆向还原的纯 Python/NumPy 管线，5 轮 `RG01+MP01+HS01` 联合优化，单张约 **5 秒** |
| 🔵 **黑盒全兼容引擎** (`z30_isp/`) | 任意 `.cube` / 导出 TIFF / 老版 `.NP3` | `.cube` 不需要<br>老 `.NP3` 需要 | 3D LUT / 4,930 色卡采样 + 4 级硬件（`CMAT + RG01 + HS01 + Y2C`）非线性联合优化 |
| 🟠 **跨机身 5 分钟标定** (`calibrate/`) | Z30 / Z50 / Zfc / Z5 / Z6 / Z7 等 | **不需要** | 两枚 1 KiB 探针 + 三张色卡实拍图，**10 秒**联合反演生成 `profiles/<camera>.json` |

```mermaid
flowchart LR
    A["输入文件<br/>.NP3 / .cube"] --> B{"convert.py<br/>--engine auto"}
    B -->|"Flexible Color 0310"| C["🟢 白盒引擎（工坊逆向还原）<br/>whitebox/np3_to_yf4.py<br/>0 依赖 NX Studio"]
    B -->|"传统 .NP3"| D["🔵 黑盒 NX 引擎<br/>z30_isp/compiler.py<br/>4,930 色卡采样"]
    B -->|"3D .cube LUT"| E["🔵 3D LUT 直编<br/>z30_isp/compiler.py"]
    P["🟠 机身标定档案<br/>profiles/z30.json 等"] -.->|"--body-profile"| C
    P -.->|"--body-profile"| D
    P -.->|"--body-profile"| E
    C --> F["⚡ 1,024 B .YF4<br/>CMAT → RG01 → HS01 → Y2C"]
    D --> F
    E --> F
    F --> G["📷 EXPEED 6 机内原厂 ISP<br/>取景 · 视频 · 静图零开销直出"]

    style C fill:#e8f8f5,stroke:#00b894,color:#0b5345
    style D fill:#ebf5fb,stroke:#0984e3,color:#1b4f72
    style E fill:#ebf5fb,stroke:#0984e3,color:#1b4f72
    style P fill:#fef5e7,stroke:#e67e22,color:#7e5109
    style F fill:#f4ecf7,stroke:#6c5ce7,color:#4a235a
    style G fill:#fef9e7,stroke:#f1c40f,color:#7d6608
```

---

## 🚀 30 秒快速上手

### 环境准备

```powershell
pip install -r requirements.txt
```

> [!NOTE]
> 编译 `.NP3` / `.cube` **仅需 `numpy`**；`Pillow` 仅在运行 `calibrate/` 跨机身标定时用于读取 JPG/PNG/TIF 色卡图。

### 方式一：批量文件夹一键转换（推荐新手）

1. 将待转换的 `.NP3` 放入 `input_np3/`，或将 `.cube` 放入 `input_cube/`（建议英文/拼音文件名，最多 16 个）。
2. 双击 **`run.bat`**，或在终端执行：
   ```powershell
   python convert.py
   ```
3. 将 `output_yf4/` 中生成的 `LUT01.YF4`–`LUT16.YF4` 复制到 SD 卡的 `\Z30\LUT\` 目录。

### 方式二：命令行单文件转换

```powershell
# 自动分流转换（Flexible Color .NP3 自动走白盒，无需 NX Studio）
python convert.py "Film.NP3" -o output_yf4/LUT01.YF4 --title "FilmLook"

# 转换 3D .cube LUT
python convert.py "Kodak2383.cube" -o output_yf4/LUT02.YF4 --title "K2383"

# 指定其他已标定的 EXPEED 6 机身档案（如 Z50 / Zfc / Z6）
python convert.py "Film.NP3" -o output_yf4/LUT03.YF4 --body-profile profiles/z50.json
```

> [!IMPORTANT]
> **相机端必设项**：刷入最新版 WonderLantern 固件，将机内 **优化校准** 设为 **标准（Standard）**，并将 **动态 D-Lighting (ADL)** 设为 **关闭**，否则机内色调映射会叠加偏移。

---

## 🛠️ 常用命令行速查

| 参数 | 说明 |
| :--- | :--- |
| `-o, --output <路径>` | 指定输出 `.YF4` 文件路径或输出目录 |
| `--engine auto\|whitebox\|nx` | `.NP3` 编译引擎（默认 `auto`：灵活色彩走白盒，老版走 NX；`.cube` 始终直编） |
| `--body-profile <路径或id>` | 指定 EXPEED 6 机身档案（默认 `profiles/z30.json`，如 `z30`、`profiles/z50.json`） |
| `--start-slot <1..16>` | 批量模式起始槽位号（默认 `1`，输出 `LUT01.YF4` 起） |
| `--title <ASCII>` | 单文件自定义机内显示名称（最多 31 字符） |
| `--save-cube` | 编译 `.NP3` / `.TIF` 时同时保存中间 $33^3$ `.cube` |
| `--manual-nx` / `--keep-tif` | 老版 `.NP3` 强制手动 NX Studio 导出 / 保留中间 16-bit TIFF |

<details>
<summary><b>📌 单独调用白盒 / 黑盒脚本（点击展开）</b></summary>

```powershell
# 白盒引擎直出 .YF4 或 .cube
python whitebox/np3_to_yf4.py my_fc.NP3 -o out.YF4 --body-profile profiles/z30.json
python whitebox/np3_to_cube.py my_fc.NP3 -o out.cube --size 33

# 黑盒引擎直出 .YF4
python z30_isp/compiler.py film.cube -o out.YF4 --body-profile profiles/z30.json
```

</details>

---

## 📷 支持机型与跨机身标定

默认内置经真机标定验证的 **[profiles/z30.json](profiles/z30.json)**（Nikon Z30, C 1.20）。如果你使用 **Z50 / Zfc / Z5 / Z6 / Z6 II / Z7 / Z7 II** 等其他 EXPEED 6 机身，只需 **5 分钟** 即可完成自标定：

```powershell
# 1. 生成两枚 1,024 B 硬件探针 B03.YF4 / B04.YF4
python calibrate/generate_probes.py --out-dir probes

# 2. 相机固定曝光/白平衡/关闭 ADL，拍 STD / B03 / B04 三张色卡图后反演
python calibrate/calibrate_body.py --std STD.JPG --b03 B03.JPG --b04 B04.JPG ^
  --out profiles/z50.json --camera "Nikon Z50"
```

在 Nikon Z30 真机 3 张实拍图（4,913 色块）上的实测标定成绩（纯 NumPy 耗时 **8.3 秒**）：

| 验证探针 | 指标 | 实拍反演结果 | 说明 |
| :--- | :--- | :---: | :--- |
| **`B03.YF4`** (`CAL_CMAT_GAMMA`) | Mean / P95 $\Delta E_{2000}$ | **`0.85` / `2.32`** | 约束机身 `B16_33` / `A6_33` 下游曲线 |
| **`B04.YF4`** (`CAL_HS01_Y2C`) | Mean / P95 $\Delta E_{2000}$ | **`0.67` / `1.62`** | 联合反演 `hsl_ef_gain` 与 `Y2C` 响应 |
| **270° 青绿-天蓝段** (`n=262`) | Mean $\Delta E_{2000}$ | **`0.56`** | 新补码映射 `0.67` vs 旧逆序映射 `1.72` |

👉 完整拍摄检查清单与排错说明见 **[calibrate/README.md](calibrate/README.md)**。

---

## 🖼️ Z30 真机实拍效果对比

同源 RAW（`DSC_8343.NEF`，机内润色零像素位移）：左侧为 **Z30 1 KiB Direct-ISP 机内直出 JPEG**，右侧为 **NX Studio 原厂 16-bit 参考**。

![Z30 1 KiB Direct-ISP 与 NX Studio 实拍对比](docs/images/z30-direct-isp-vs-nx-studio.jpg)

| 测试集 | 样本数 | 机内直出均值 $\Delta E_{2000}$ | 中位数 | RGB MAE | 详情 |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **4 款典型风格预设** | 4 | **`3.24`** | **`2.95`** | `0.0228` | 离线仿真 `3.14`，误差紧贴单像素硬件边界 |
| **5 款未见预设盲测** | 5 | **`2.32`** | **`2.14`** | `0.0164` | 3 款低于 `2.0`，最低 `1.54` (`clrportrait`) |

<details>
<summary><b>📊 查看 5 款盲测实拍对比图与详细数据（点击展开）</b></summary>

![Z30 1 KiB Direct-ISP 五款新预设盲测对比](docs/images/z30-direct-isp-v5-blind-test.jpg)

完整分预设指标、v1→v5 演进对比图与 NX Studio 差异表，请查看 **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)**。

</details>

---

## 📂 项目结构与文档导航

<details>
<summary><b>📁 点击展开完整目录结构</b></summary>

```text
z30-direct-isp-tool/
├── README.md                 # 中文首页（本文件）
├── README.en.md              # English README
├── CHANGELOG.md              # 版本演进与真机标定里程碑
├── convert.py                # 统一 CLI 入口（--engine auto|whitebox|nx + --body-profile）
├── run.bat                   # Windows 双击批量转换入口
├── requirements.txt          # numpy + Pillow
├── profiles/
│   └── z30.json              # 内置 Z30 EXPEED 6 机身标定档案
├── whitebox/                 # [白盒主力] 0 依赖 NX Studio 灵活色彩引擎（社区许可 2.0）
│   ├── README.md             # 白盒算法详解与基准
│   ├── np3_to_yf4.py         # .NP3 -> 1 KiB .YF4 直出编译器
│   ├── np3_to_cube.py        # .NP3 -> 3D .cube LUT
│   └── whitebox_fc.py        # 灵活色彩白盒前向管线
├── z30_isp/                  # [黑盒 + 公共硬件层] EXPEED 6 统一编译器（社区许可 2.0）
│   ├── body_profile.py       # 机身档案加载 / 校验 / ResolvedBody 解析
│   ├── compiler.py           # EXPEED 6 前向模型、LM/GN 联合优化与 .YF4 打包
│   ├── hald.py               # 色卡读取、3D LUT 重建与 ΔE2000 评估
│   └── nx_sidecar.py         # NX Studio .nksc 侧车生成
├── calibrate/                # [跨机身标定套件] 5 分钟自标定
│   ├── README.md             # 拍摄清单与标定教程
│   ├── generate_probes.py    # 生成 B03.YF4 / B04.YF4 标准探针
│   └── calibrate_body.py     # 纯 NumPy 联合反演 b16_33 / a6_33 / hsl_ef_gain
├── docs/
│   ├── ARCHITECTURE.md       # EXPEED 6 硅片模型、.YF4 二进制布局与完整基准
│   └── images/               # 真机对比图
├── tests/
│   └── test_expeed6_tool.py  # 自动化回归与端到端标定测试（10/10）
└── input_np3/ input_cube/ nx_export/ output_yf4/
```

</details>

- 📖 **[whitebox/README.md](whitebox/README.md)** — 白盒灵活色彩复现管线、黑点锚定、32 扇区修复与基准数据
- 🧭 **[calibrate/README.md](calibrate/README.md)** — 全系 EXPEED 6 机身 5 分钟标定教程与拍摄检查清单
- 🔬 **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)** — EXPEED 6 MIPU 硬件数学模型、1 KiB `.YF4` 布局与 `profiles/*.json` 规范
- 📜 **[CHANGELOG.md](CHANGELOG.md)** — 从 v1 到全系 EXPEED 6 通用版的完整演进日志

---

## 🤝 致谢与协议

- **[WonderLantern/wonder-lantern-z30](https://github.com/WonderLantern/wonder-lantern-z30)**：Z30 EXPEED 6 MIPU 寄存器逆向、`.YF4` 槽位框架与官方固件主干。
- **[JKWTCN/z7ii-extensions](https://github.com/JKWTCN/z7ii-extensions)**：`param+0x64`（65/129 点 RGB 曲线）接口发现与灵活色彩适配思路。
- **[NumPy](https://github.com/numpy/numpy)**（BSD-3-Clause）与 **[Pillow](https://python-pillow.org/)**。

> [!IMPORTANT]
> 本仓库全项目（含 `convert.py`、`z30_isp/`、`whitebox/`、`calibrate/`、机身标定档案 `profiles/` 及文档样张）统一采用 **[Z30 Direct-ISP 社区许可证 2.0（对齐 WLCL 2.0 条款，中文为准）](LICENSE)** 开源：
> - **免费分发与商拍豁免**：软件、修改版/跨语言移植与预编译 `.YF4`/LUT 预设包只能免费分发，禁止收费、设付费墙、付费群售卖或收费代转；摄影师使用生成预设进行个人或商业摄影/视频创作完全允许，作品无须署名。
> - **修改版强制开源**：公开分发修改版或移植版（含桌面/手机 App 或打包整合包）时，必须自分发开始免费提供与所发版本完全对应的源码，不得只发二进制包或挂过期旧分支。
> - **显著署名与禁止冒领**：项目首页、README 开头、发布页、下载页及站外图文/演示视频/下载群公告均须显著注明基于 `Miku-Z/z30-direct-isp-tool` 二次开发与非官方身份（不得仅藏在页脚/折叠区/关于页），并如实区分上游实现与自身新增，禁止冒领为自主研发。
>
> > **二改署名示例**：本版本基于 [z30-direct-isp-tool](https://github.com/Miku-Z/z30-direct-isp-tool) 二次开发，并非原作者官方发布。
>
> 此前以 MIT / MIT-NC 发布的旧版本已授予权利不变；本项目为独立开源工具，与尼康公司（Nikon Corporation）无任何关联。
