# Z30 灵活色彩白盒引擎与直出 `.YF4` 联合优化器（`whitebox/`）

本目录是完全独立于黑盒管线（根目录 `convert.py` + `z30_isp/`）的**纯 Python / NumPy 白盒灵活色彩（Flexible Color, `.NP3` Base `0x20`）转换引擎**——其前向色彩管线**直接从尼康工坊（Nikon NX Studio）灵活色彩引擎逆向分析还原**，无需安装或启动 NX Studio 即可离线高保真计算目标真值，支持：

1. **`.NP3` -> 1 KiB Nikon Z30 `.YF4` 直出编译**（`np3_to_yf4.py`）：跳过中间 `.cube` 采样/插值损耗，直接针对连续无噪白盒前向函数执行 **5 轮 `HS01 / MP01 / RG01` 交替块坐标联合优化**。
2. **`.NP3` -> 3D LUT `.cube` 导出**（`np3_to_cube.py`）：支持 `17³ / 33³ / 65³` 分辨率及目录批量转换，单张 `33³` 约 `0.3s`。

> **与仓库内黑盒管线的物理隔离**：本目录**不依赖** Nikon NX Studio（无需 `SaveProcess.exe`、无需 `Z30_HaldMaster_v2.NEF`）、**不 import** `z30_isp/` 中任何模块、**不改动** 黑盒入口与输出行为。黑盒管线保留在根目录，用于传统非灵活色彩基底（Standard / Vivid / Portrait 等）`.NP3` 或任意 `.cube` 输入。

> **许可协议说明**：本仓库（包括 `whitebox/` 与根目录 `z30_isp/`、`calibrate/`、`convert.py`）已统一采用 **[Z30 Direct-ISP 社区许可证 2.0（WLCL 2.0 条款，中文为准）](../LICENSE)**：分发须免费，公开修改版/移植版须同步提供对应源码，二次发布与站外宣传须显著署名并区分贡献（此前提交按 MIT-NC 已授予的权利不变）。

---

## 目录结构

```text
whitebox/
├── assets/
│   └── kaiji_fc_assets.npz   # 灵活色彩工作空间、静态查找表、ICC profile 与曲线常数（843 KiB）
├── whitebox_fc.py            # 纯 Python/NumPy 灵活色彩白盒管线（v5.0.0-phase5-nonfc）
├── nonfc_ops.py              # 非 FC 传统 Picture Control TLV 解析与 0x0b00 Hue 显式守卫
├── np3_to_yf4.py             # .NP3 -> 1 KiB .YF4 直出编译器（默认 5 轮交替联合优化）
├── np3_to_cube.py            # .NP3 -> .cube 3D LUT CLI（17^3 / 33^3 / 65^3，支持批量）
├── requirements.txt          # 仅依赖 numpy>=1.24
├── LICENSE                   # Z30 Direct-ISP Community License 2.0 (WLCL 2.0 Terms)
└── README.md                 # 本文档
```

---

## 白盒 vs 黑盒：架构与核心差异

| 维度 | 黑盒管线（根目录 `z30_isp/`） | 白盒管线（本目录 `whitebox/`） |
| :--- | :--- | :--- |
| **运行依赖** | Windows + Nikon NX Studio（`SaveProcess.exe`）+ `Z30_HaldMaster_v2.NEF` | **仅 Python 3.10+ 与 `numpy`**，跨平台、离线可批量并发 |
| **适用输入** | 所有 `.NP3`（含传统基底）与任意 `.cube` 3D LUT | **灵活色彩（Flexible Color, Base `0x20`）`.NP3`** |
| **目标真值来源** | 实拍/渲染 4,930 色块 Hald 色卡 -> 33³ `.cube` 拟合（含色域外推与空间滤镜邻块光晕） | 连续无噪白盒前向函数直接求值（无外推异常点、无 Clarity 邻块渗色） |
| **1 KiB `.YF4` 求解** | 单遍编译 + 量化后 32 扇区 `HS01` 精修 | 跳过 `.cube`，在真实硬件量化格式上做 **5 轮 `HS01 -> MP01 -> RG01` 交替联合优化** |
| **空间滤镜处理** | `0x0700 Clarity` / `0x1600 Mid-range Sharpening` 光晕会混入 Hald 色块均值 | 显式解析并报告 `active_spatial` 标签；纯点色路径不受空间滤镜渗色污染 |
| **单张耗时** | ~`8.0–8.6 s`（起 NX Studio 渲染 2,067 万像素 NEF + 拟合 + 编译） | `.cube` 仅 **`0.32 s`**；`--no-joint` 直出 `.YF4` **`2.47 s`**；5 轮联合直出 **`5.13 s`** |

---

## 白盒算法管线详解

### 1. 前向色彩引擎（`whitebox_fc.py`）

整体按以下 5 级确定性纯点色变换执行，静态常数统一存储在 `assets/kaiji_fc_assets.npz`：

1. **`.NP3` 解析与曲线重建**：
   - 解析灵活色彩 TLV 载荷：41 项灵活色彩参数（含 4 项色调标量 + 对比度/饱和度、8 色 Color Blender `0x1F00`、3 区 Color Grading `0x2000`）与可选自定义色调曲线 Type-2（`0x0002`, 578 字节单调三次 Hermite 样条）。
   - 标量量化采用四舍五入（round-half-away-from-zero），高光/阴影/白电平/黑电平按 257 点粗曲线生成并以 16× 分段线性上采样至 4,096 点。
   - **区序反转注意**：NP3 文件 `0x2000` 存储顺序为 `Highlights, MidTones, Shadows`，内部计算槽位顺序为 `Shadows, MidTones, Highlights`，解析时自动反转；`0x1F00` / `0x2000` 单字节值均为 `byte - 128`。
2. **工作空间映射**：将 Z30 `Standard` sRGB 输入映射至灵活色彩工作空间（可选 `--cam2nx` 仅用于兼容历史 NX-Standard 资产，默认关闭）。
3. **65³ RGB→Lab CLUT 合成**：基于色调缓冲、8 色 Color Blender 查找表与静力整形参数合成 65×65×65 Lab16 查表网格。
4. **3 区 Color Grading 形变与四面体插值**：在 Lab16 65³ 网格上按定点舍入规则（round-to-nearest-even）做四面体插值。
5. **ICC D50 Lab16 → sRGB 输出**：默认采用 `d50_matrix` 路径（兼顾色域外平滑），亦提供 `--cml-mode cml10_exact` 逐比特精确模式（仅 `np3_to_cube.py` CLI 开放）。

### 2. 非 FC 传统记录解析与显式守卫（`nonfc_ops.py`）

`.NP3` v3.10 文件同时携带传统 Picture Control 记录（`0x0600` 锐化、`0x0700` 清晰度、`0x1400` 快速锐化、`0x1600` 中间调锐化、`0x0b00` 色相等）。`nonfc_ops.py` 负责：

- **解析与审计**：将所有非 FC 两字节记录 `[raw, scale]` 解码为 `(raw - 128) / scale`（`0xFF` 为未设置），并在输出摘要中报告 `active_spatial_tags`。
- **空间滤镜隔离**：`0x0700 Clarity`（大半径高通）与 `0x1600 Mid-range Sharpening`（中半径带通）属于空间邻域滤波，无法装入纯点色 3D LUT 或 1 KiB `.YF4` 硬件块，白盒点色路径不把近似空间模型混入色表。
- **`0x0b00 Hue` 显式拦截**：这是 FC Base `0x20` 上唯一活跃的传统点色算子（观测到的主流灵活色彩预设均为 `0xFF04` 未设置）。一旦遇到手动修改了 `0x0b00 Hue` 的 `.NP3`，白盒会主动抛出 `NotImplementedError` 拦截，避免静默输出偏色。
- **`--disable-nonfc` 回退开关**：可显式关闭 Phase 5 非 FC 解析与守卫，退回纯 Phase 4 基线行为。

### 3. `.NP3` → 1 KiB `.YF4` 交替联合优化器（`np3_to_yf4.py`）

不同于“先算 `.cube` 再单遍编译 `.YF4`”，`np3_to_yf4.py` 一次性构建 65³ Lab CLUT 后封装为连续无噪的 `WhiteboxDirectEvaluator`，直接在真实 EXPEED 6 硬件量化格式上做交替块坐标精修（默认 **5 轮外循环**，可通过 `--joint-cycles 1..6` 调整或 `--no-joint` 回退单遍）：

| 块顺序 | 硬件区块 | 参数与约束 |
| :---: | :--- | :--- |
| Block 1 | **`HS01`** | 32 扇区 Q8 `(a, b, e, f)`，在当前 `MP01 + RG01` 固定前提下精修 |
| Block 2 | **`MP01`** | 3×3 色彩矩阵 `m3x3`（行和 = 1024）+ 5 点 `y2c_5`，在当前 `HS01 + RG01` 固定前提下精修 |
| Block 3 | **`RG01`** | 3×65 单调 Q12 通道曲线，在当前 `MP01 + HS01` 固定前提下精修 |

每次候选更新都先**回吸到真实硬件定点 Q 格式**，再用实际硬件前向模型 `b16_forward_rgb65_hsl()` 在内部训练探针集（5,888 随机色 + 灰阶）上评分，**仅当加权 ΔE2000 严格下降（`>= 0.02%`）且未触发 P95 / 灰阶回退保护门时才提交**。最终指标在独立留出验证集（2,816 探针）上报告。

---

## 实测基准数据

### 1. 白盒模块与无头 NX Studio 16-bit TIFF 对拍

- **核心模块回归**：ID268 12/12 `0-LSB`、Z30 侧车 9/9 CLUT `0-LSB`、色调缓冲 s-buffer 9/9 字节一致、混号曲线 7/7 `0-LSB`。
- **9 预设 16-bit TIFF 全图对拍（`Z30_HaldMaster_v2.NEF`, 20,668,416 像素；其中未裁切 12,103,959 像素）**：
  - 无强 Clarity 预设（`Hidamari_Haruka`、`Japanesque_Arashida`、`textured docmntry`、`clrportrait tsakai`）：未裁切均值 ΔE2000 **`0.37–0.53`**，中位 **`0.09–0.19`**。
  - 含强空间滤镜 `0x0700 Clarity` 预设（`sunkissedcool` 等）：未裁切均值 `1.08–1.83`。对 4 个高差预设做消融验证（在 NX 侧移除 `0x0700` 与 `0x1600` 空间滤镜后），未裁切均值直接降至 **`0.030–0.035 ΔE2000`**。

### 2. 11 预设 1 KiB `.YF4` 拟合：5 轮联合优化 vs 单遍基线

| 模式 | Hald-11 平均 ΔE2000 | Hald-11 P95 | 未裁切均值 | Grid-11 均值 |
| :--- | :---: | :---: | :---: | :---: |
| 单遍基线（`--no-joint`） | `2.4145` | `6.1191` | `1.8102` | `1.9634` |
| **5 轮联合优化（默认）** | **`2.2949`** | **`5.8588`** | **`1.6801`** | **`1.8422`** |

### 3. 本仓库现场冒烟实测（`VitalityFilm Pmango.NP3`）

```text
[OK] whitebox_fc.py --selftest -> selftest_ok: true (version=5.0.0-phase5-nonfc)
[OK] joint (5 cycles, nonfc=on)       -> 1024B | time=5.13s (clut=0.26s) | holdout w_mean=1.472, P95=3.422, gray=0.920
[OK] single-pass (--no-joint, off)    -> 1024B | time=2.47s (clut=0.26s) | holdout w_mean=1.585, P95=3.669, gray=1.076
[OK] np3_to_cube.py --size 33         -> 970,388B (33^3, 0.32s)
```

### 4. 与黑盒 `.YF4` 的直接对比（`Yuragi Hinami` / `VitalityFilm_Pmango`）

| 指标 | `Yuragi Hinami` | `VitalityFilm_Pmango` |
| :--- | :---: | :---: |
| **黑盒全流程耗时** | `7.98 s` | `8.64 s` |
| **白盒 `.cube` + `.YF4` 耗时** | `3.19 s`（`.cube` `0.54 s`） | `3.40 s` |
| **白盒直出 Joint `.YF4` 耗时** | **`5.42 s`** | **`6.47 s`** |
| **1 KiB `.YF4` 拟合（以黑盒 `.cube` 为基准：BB vs WB_Joint）** | `1.57` vs `1.76` | `2.51` vs **`1.99`** |

> 在 `VitalityFilm_Pmango` 这类带强绿/青色偏的预设上，黑盒实拍色卡在极限纯绿角点 `[0, 255, 0]` 缺乏样本，外推产生 `32.9 ΔE` 异常点拉偏拟合；白盒连续无噪前向模型避免了此类外推误差。

### 5. Z30 真机实拍参考（重型预设，全 4,913 色块口径 vs NX Studio）

| 预设 | 白盒 V1p 真机 ΔE2000（Mean / Med / P95） | 黑盒 v7-rc1 真机 ΔE2000（Mean / Med / P95） |
| :--- | :---: | :---: |
| `Nostalgic Negative` (`DSC_0051`) | `3.28 / 2.75 / 7.54` | — |
| `24Look_24Frames` (`DSC_0052` vs `DSC_0020`) | `4.90 / 3.92 / 13.10` | `6.04 / 3.90 / 19.66` |
| `AirGreen_Gunji` (`DSC_0053` vs `DSC_0022`) | `7.21 / 4.18 / 24.35` | `6.38 / 3.94 / 21.55` |

---

## 安装与使用

### 安装依赖

```bash
pip install -r whitebox/requirements.txt
```

### 1. `.NP3` 直出 Z30 1 KiB `.YF4`（推荐）

```bash
# 默认：5 轮 HS01 / MP01 / RG01 交替联合优化 + Phase 5 非 FC 解析与守卫
python whitebox/np3_to_yf4.py "preset.NP3" -o "output.YF4"

# 自定义机内标题（最多 32 字节 ASCII）或批量输出到目录
python whitebox/np3_to_yf4.py preset1.NP3 preset2.NP3 --out-dir "./out_yf4"

# 调整外循环轮数（1..6，默认 5）
python whitebox/np3_to_yf4.py "preset.NP3" -o "output.YF4" --joint-cycles 5

# 快速单遍模式（关闭联合优化）
python whitebox/np3_to_yf4.py "preset.NP3" -o "output.YF4" --no-joint

# 关闭 Phase 5 非 FC 解析与守卫（回退 Phase 4 行为）
python whitebox/np3_to_yf4.py "preset.NP3" -o "output.YF4" --disable-nonfc
```

### 2. `.NP3` 导出 `.cube` 3D LUT（`17³ / 33³ / 65³`）

```bash
# 单文件（默认 33^3，输出在源 .NP3 同目录）
python whitebox/np3_to_cube.py "preset.NP3"

# 指定输出路径与 65^3 高精度格点
python whitebox/np3_to_cube.py "preset.NP3" -o "output_65.cube" --size 65

# 批量转换整个目录
python whitebox/np3_to_cube.py "./presets/" -o "./luts/" --size 33
```

### 3. 自检

```bash
python whitebox/whitebox_fc.py --selftest
```

---

## 已知适用边界

1. **仅支持灵活色彩（Flexible Color, Base `0x20`）**：传统非灵活色彩基底（Standard / Vivid / Portrait / Flat 等）的 `.NP3` 会被显式拒绝，请使用根目录黑盒管线。
2. **非默认 `0x0b00 Hue` 滑块**：若预设主动调整了传统 Hue 滑块（非 `0xFF04` 未设置），默认模式会抛出 `NotImplementedError` 拦截。
3. **空间滤波（`0x0700 Clarity` / `0x1600 Mid-range Sharpening` / `0x0600 Sharpening`）**：属于邻域卷积算子，Z30 的 1 KiB `.YF4` 与 3D `.cube` 硬件结构本身不支持空间滤波；CLI 会在输出中提示 `active_spatial=...`。
