# Z30 Direct-ISP Converter（全系 EXPEED 6 通用版）

简体中文 | [English](#english) | [版本演进 (Changelog)](CHANGELOG.md)

离线将尼康灵活色彩 `.NP3`（Flexible Color）、传统 `.NP3` 或 3D `.cube` 编译为 **1,024 字节** 的 Nikon EXPEED 6 硬件直出 `.YF4` 文件（Z30 已实机验证，支持通过机身标定档案扩展至 Z50 / Zfc / Z5 / Z6 / Z6 II / Z7 / Z7 II 等 EXPEED 6 机身）。

生成的文件包含 EXPEED 6 MIPU 四级寄存器表（`CMAT` 3×3 色彩矩阵、`param+0x64` 65/129 点 RGB 曲线、32 扇区 `HS01` 色度矩阵和 `Y2C_GAIN` 亮度色度增益），**已原生合入 [WonderLantern/wonder-lantern-z30](https://github.com/WonderLantern/wonder-lantern-z30/pull/71) 官方主干（PR #71）**。使用最新官方固件即可直接加载到 `Photo LUT` 槽位（`\Z30\LUT\LUT01.YF4`–`LUT16.YF4`），取景、视频与静图均由机内原厂 ISP 直接渲染，不占用 64 MiB 查表内存池。

## 三大能力

1. **白盒免工坊 `.NP3 -> 1 KiB .YF4`（主力）**：统一入口 `convert.py --engine auto` 自动识别 Flexible Color（`0310 / 0x20`）`.NP3`，直接走 [`whitebox/`](whitebox/README.md) 纯 Python/NumPy 复现管线，**0 依赖 NX Studio**，对连续无噪目标执行 5 轮 `HS01/MP01/RG01` 交替联合优化直出 `.YF4`（约 5s）或 `.cube`（约 0.3s）。
2. **黑盒 / `.cube` 转换（全兼容）**：根目录 `convert.py` + `z30_isp/` 支持任意 3D `.cube`、导出 TIFF 与传统非 Flexible Color `.NP3`（通过 NX Studio 4,930 色块母色卡或手动导出 TIFF 工作流），同样编译为 1 KiB `.YF4`。
3. **跨机身 5 分钟标定套件**：[`calibrate/`](calibrate/README.md) 提供两枚 1,024 B 硬件探针（`B03.YF4` / `B04.YF4`）与自标定脚本，只需拍摄 `STD` / `B03` / `B04` 三张 Hald 色卡图，即可反演任意 EXPEED 6 机身的 `b16_33`、`a6_33` 与 `hsl_ef_gain`，输出标准 `profiles/<camera>.json` 并自动用于白盒与黑盒编译（详见 [calibrate/README.md](calibrate/README.md)）。

> **白盒 / 黑盒统一硬件层**：`profiles/z30.json` 为内置 Z30 默认标定档案，包含 33 点 `b16_33`/`a6_33`、32 扇区 `hsl_hue_to_hw`、`hsl_ef_gain`、`hsl_phase_offset`、`hsl_max_norm` 与 BT.709 2×2 色彩差矩阵。`whitebox/np3_to_yf4.py`、`z30_isp/compiler.py` 与 `convert.py` 均支持 `--body-profile <path-or-z30>` 透传；不传时沿用 Z30 默认值，保持完全向后兼容。
>
> **与上游内置 `.NP3` 转换器的区别**：`wonder-lantern-z30` 官方 GUI 内置的 `np3_basis` 采用免 NX Studio 的 60 基向量线性叠加（零依赖、仅使用 `RG01 + HS01`），适合快捷直转；本工具的白盒引擎对灵活色彩 `.NP3` 提供免外部软件的连续直出联合优化，黑盒引擎采用 **NX Studio 4,930 色块采样 + 硬件探针标定的 EXPEED 6 管线模型 + 四级硬件（`CMAT + RG01 + HS01 + Y2C`）非线性联合优化**，产出的 1 KiB `.YF4` 均与官方固件字节级通用。

---

## 目录结构

```text
z30-direct-isp-tool/
├── README.md                      # 项目总览（中文 + English）
├── CHANGELOG.md                   # 版本演进与标定日志
├── LICENSE                        # MIT License
├── run.bat                        # Windows 双击运行入口
├── convert.py                     # 统一 CLI 入口（--engine auto|whitebox|nx + --body-profile）
├── requirements.txt               # numpy + Pillow（标定套件读取 JPG/PNG/TIF）
├── input_np3/                     # 放入待转换的 .NP3 文件（保留 .gitkeep）
├── nx_export/                     # 传统 .NP3 的 NX Studio 侧车/TIFF 工作目录（保留 .gitkeep）
├── input_cube/                    # 放入待转换的 .cube 文件（保留 .gitkeep）
├── output_yf4/                    # 输出的 LUT01.YF4 ~ LUT16.YF4（保留 .gitkeep）
├── profiles/
│   └── z30.json                   # 内置 Z30 EXPEED 6 默认机身硬件标定档案
├── calibrate/                     # [跨机身标定套件] 两枚探针 + 5 分钟自标定
│   ├── README.md                  # Z30/Z50/Zfc/Z5/Z6 拍摄设置与 5 分钟标定教程
│   ├── __init__.py                # 标定套件包初始化
│   ├── generate_probes.py         # 生成 1,024 B B03.YF4 / B04.YF4 标准探针
│   └── calibrate_body.py          # 纯 NumPy+PIL 反演 b16_33 / a6_33 / hsl_ef_gain
├── z30_isp/                       # [黑盒 + 公共硬件层] 统一 EXPEED 6 编译器
│   ├── __init__.py                # 包导出
│   ├── body_profile.py            # 机身档案加载/保存/格式校验与 ResolvedBody 解析
│   ├── compiler.py                # EXPEED 6 Direct-ISP 前向模型、联合优化求解器与 .YF4 打包
│   ├── hald.py                    # 16-bit TIFF 色卡读取、3D LUT 重建、底座亮度对齐与 ΔE2000 评估
│   └── nx_sidecar.py              # NX Studio .nksc 侧车生成
├── whitebox/                      # [白盒 · 主力] 纯 Python/NumPy 灵活色彩引擎（0 依赖 NX Studio）
│   ├── README.md                  # 白盒算法详细技术说明、基准与用法
│   ├── LICENSE                    # MIT Non-Commercial License (MIT-NC)
│   ├── requirements.txt           # 仅依赖 numpy>=1.24
│   ├── whitebox_fc.py             # 灵活色彩白盒管线（v5.0.0-phase5-nonfc）
│   ├── nonfc_ops.py               # 非 FC TLV 解析与 0x0b00 Hue 显式守卫
│   ├── np3_to_yf4.py              # .NP3 -> 1 KiB .YF4 直出编译器（5 轮交替联合优化）
│   ├── np3_to_cube.py             # .NP3 -> .cube 3D LUT CLI（17^3 / 33^3 / 65^3）
│   └── assets/
│       └── kaiji_fc_assets.npz    # 工作空间与 CLUT 静态常数表（843 KiB）
├── assets/
│   ├── Z30_HaldMaster_v2.NEF      # 4,930 色块 Z30 标准母色卡
│   ├── z30_std_v2_base.npz        # 预提取的 Z30 Standard 基准色块表
│   └── z30_hald_v2_template.nksc  # NX Studio 侧车模板
├── tests/
│   └── test_expeed6_tool.py       # 纯 unittest 回归与合成色卡端到端标定测试
├── docs/
│   └── images/
│       ├── z30-direct-isp-v4-vs-v5-vs-nx.jpg
│       ├── z30-direct-isp-v5-blind-test.jpg
│       └── z30-direct-isp-vs-nx-studio.jpg
└── .gitignore                     # Git 忽略规则
```

---

## 使用方法

### 前置条件

- Python 3.10+，执行 `pip install -r requirements.txt` 安装 `numpy` 与 `Pillow`（`Pillow` 仅标定套件读取 JPG/PNG/TIF 时使用；编译本身仅需 `numpy`）。
- **白盒主力管线（Flexible Color `0310 / 0x20` `.NP3`）** 与 `.cube` 转换**不需要 NX Studio**。
- 只有传统非 Flexible Color `.NP3` 走黑盒 NX Studio 工作流时才需要本机安装 **Nikon NX Studio**，并从 [GitHub Releases](https://github.com/Miku-Z/z30-direct-isp-tool/releases) 下载母色卡 `Z30_HaldMaster_v2.NEF` 放到 `assets/Z30_HaldMaster_v2.NEF`。
- 相机端刷入包含 [PR #71](https://github.com/WonderLantern/wonder-lantern-z30/pull/71) 的最新版 WonderLantern 固件，优化校准设为 **标准（Standard）**，动态 D-Lighting 设为 **关闭**。

### 转换 `.NP3`（统一入口自动分流）

`convert.py --engine auto`（默认）会检查 `.NP3` 的 `0x0300` 基底 id：`0x20`（Flexible Color / `0310`）直接走白盒免工坊编译；老版非 FC `.NP3` 走 NX Studio 黑盒工作流。

- **Flexible Color `.NP3`（白盒主力，推荐）**：
  1. 将 `.NP3` 文件复制到 `input_np3/`（建议使用英文或拼音文件名，最多 16 个）。
  2. 双击 `run.bat` 或运行 `python convert.py`，白盒引擎直接对连续目标执行 5 轮 `RG01+MP01+HS01` 交替联合优化，在 `output_yf4/` 生成 `LUT01.YF4`–`LUT16.YF4`（单张约 5 秒，无 NX Studio 依赖）。
  3. 将 `output_yf4/` 中的 `.YF4` 复制到 SD 卡的 `\Z30\LUT\` 目录。
- **老版非 FC `.NP3`（黑盒 NX Studio）**：
  - 一键无头模式（Windows 已安装 NX Studio 自动启用）：自动调用 `SaveProcess.exe` 导出 16-bit 无压缩色卡 TIFF 并编译（单张约 8–10 秒，自动清理临时 TIFF）。
  - 手动回退模式（未检测到 `SaveProcess.exe` 或传入 `--manual-nx`）：首次运行在 `nx_export/` 生成 `.NEF` 与侧车；在 NX Studio 中 `Ctrl+A` → `Ctrl+E` 导出 16-bit 无压缩 TIFF 回同一文件夹；再次运行 `run.bat` 完成编译。
- **强制指定引擎**：`--engine whitebox` 或 `--engine nx` 可覆盖自动分流。对自定义机身（如标定后的 Z50 / Z6）追加 `--body-profile profiles/z50.json`。

### 转换 `.cube`

将 `.cube` 文件复制到 `input_cube/`，双击 `run.bat` 或运行 `python convert.py`（或直接用 `python z30_isp/compiler.py`），即可直接在 `output_yf4/` 生成对应的 1 KiB `.YF4`。

### 跨机身 5 分钟标定

需要为 Z50 / Zfc / Z5 / Z6 等 EXPEED 6 机身生成专属档案时：

```powershell
# 1) 生成两枚 1,024 B 标定探针 B03.YF4 / B04.YF4
python calibrate/generate_probes.py --out-dir probes

# 2) 按 calibrate/README.md 的拍摄设置，拍 STD / B03 / B04 三张色卡图后运行：
python calibrate/calibrate_body.py --std STD.JPG --b03 B03.JPG --b04 B04.JPG ^
  --out profiles/z50.json --camera "Nikon Z50"

# 3) 用该机身档案编译
python convert.py my_look.NP3 -o output_yf4/LUT01.YF4 --body-profile profiles/z50.json
```

详细拍摄设置（标准优化校准、固定白平衡、关闭 ADL、固定曝光、三脚架保留白色定位框）与报告字段说明见 [calibrate/README.md](calibrate/README.md)。

### 命令行参数

```powershell
# 默认固定文件夹模式（auto：FC .NP3 -> whitebox，老 NP3 -> NX，.cube -> 新编译器）
python convert.py

# 指定起始槽位号（例如从 LUT11.YF4 开始）
python convert.py --start-slot 11

# 单文件转换（支持 .NP3 或 .cube）
python convert.py my_look.NP3 -o output_yf4/LUT01.YF4 --title "MyLook"
python convert.py film.cube -o output_yf4/LUT02.YF4 --title "FilmLook"

# 使用自定义机身标定档案
python convert.py my_look.NP3 -o output_yf4/LUT03.YF4 --body-profile profiles/z50.json
```

| 参数 | 说明 |
| :--- | :--- |
| `-o, --output <路径>` | 指定输出文件或输出目录 |
| `--engine auto\|whitebox\|nx` | `.NP3` 引擎选择（默认 `auto`：FC `0310/0x20` → `whitebox` 免 NX，老非 FC → `nx`；`.cube` 始终直接走最新编译器） |
| `--body-profile <path-or-z30>` | 透传 EXPEED 6 机身标定档案（JSON 路径或内置 id，如 `profiles/z50.json`、`z30`）给白盒与黑盒编译器 |
| `--slots` | 显式传入路径时按 `LUT01.YF4`–`LUT16.YF4` 命名 |
| `--start-slot <1..16>` | 起始槽位号（默认 `1`） |
| `--title <ASCII>` | 单文件模式下自定义机内标题（最多 31 字符） |
| `--save-cube` | 编译 `.NP3` / `.TIF` 时同时保存中间 33³ `.cube` 文件 |
| `--nx-saveprocess <路径>` | 手动指定本机 NX Studio 的 `SaveProcess.exe` 路径 |
| `--manual-nx` | 强制使用手动 `nx_export/` 模式（不自动调用无头导出） |
| `--keep-tif` | 保留无头导出的中间 16-bit TIFF 到 `nx_export/` |

白盒与黑盒编译器亦可单独调用：

```powershell
python whitebox/np3_to_yf4.py my_fc.NP3 -o out.YF4 --body-profile profiles/z50.json
python z30_isp/compiler.py film.cube -o out.YF4 --body-profile profiles/z50.json
```

---

## 核心算法与 EXPEED 6 硬件建模原理（v5）

Z30（EXPEED 6）原厂固件不包含 EXPEED 7 的灵活色彩（`0310`）渲染代码，但 MIPU 硬件管线暴露了 4 级可编程色彩寄存器。本工具的核心思路是：**先用 NX Studio 原厂引擎采集 `.NP3` 的 3D 色彩真值，再通过精确标定后的 EXPEED 6 硬件前向模型，做全色域非线性联合逆向编译，把任意 3D 色彩变换压缩进 1,024 字节的硬件寄存器表**。

```text
[.NP3 配方] ──(NX Studio 原厂引擎 + 4,930 色卡)──▶ [33³ 目标 3D LUT]
                                                          │
                                       (v5 全色域逆向采样 + LM/GN 联合优化)
                                                          ▼
[1 KiB .YF4] ──▶ Z30 MIPU 硬件管线：CMAT ──▶ RGB65 ──▶ (B16_0 / A6_0) ──▶ HS01 ──▶ Y2C ──▶ JPEG / 取景 / 视频
```

### 1. EXPEED 6 MIPU 硅片前向模型与单级硬件标定

在 Z30 C 1.20 固件的 Standard 管线中，像素从早期线性 RGB 进入 MIPU 后，依次经过 **4 级可写硬件表** 与 **2 张下游只读 ROM 曲线**（`B16_0 @ 0x116C8164`、`A6_0 @ 0x116C869C`）：

1. **早期 3×3 线性色彩矩阵（`CMAT`, Q10 定点）**：
   $$\mathbf{c}_{\text{cm}} = \operatorname{clip}\!\left(\mathbf{M}_{\text{cmat}} \cdot \mathbf{c}_{\text{lin}},\; 0,\; 1\right), \quad \text{每行归一化满足 } \sum_j M_{ij} = 1$$
2. **三通道 12-bit 非线性 RGB 曲线（`param+0x64` / `RG01`）**：
   取景与视频走 65 点硬件表，拍照走 129 点插值表：
   $$o_c = \mathrm{RGB65}_c\!\left(c_{\text{cm},c}^{1/2.2}\right), \quad c \in \{R, G, B\}$$
3. **BT.601 YCbCr 转换 + 原厂只读下游表（`B16_0` 亮度 S 曲线、`A6_0` 亮度色度增益）**：
   $$Y_{\text{raw}} = 0.299\,o_R + 0.587\,o_G + 0.114\,o_B$$
   $$Y_{\text{post}} = \mathrm{B16\_0}(Y_{\text{raw}}), \qquad (C_b, C_r) = \mathrm{A6\_0}(Y_{\text{raw}}) \cdot (C_{b,\text{raw}}, C_{r,\text{raw}})$$
   通过 4 组正交单级探针 `.YF4` 在 Z30 机内润色（`NEF (RAW) Processing`，0 像素偏移）实测标定，确认了此前固件逆向中的关键硬件定标真值：
   - **`B16_0` 输入/输出缩放比严格为 `1.00 / 1.00`**（全量程 `0.06..0.64` 拟合误差 `0.001`）；
   - **`A6_0` ROM 表为精确的 Q11 定点格式（`raw / 2048`）**，即按 `4096` 归一化的整整 `2.00×`（峰值色度增益 `3.4843`）。
4. **32 扇区 YCbCr 色相/饱和度/明度矩阵（`HS01`, Q8 定点）**：
   将 BT.601 色差 $(C_b, C_r)$ 经精确 2×2 变换为未归一化 BT.709 色差轴（`B - Y_709 = 1.890188·Cb + 0.212685·Cr`，`R - Y_709 = 0.118188·Cb + 1.614685·Cr`），按每象限 L1 比值 $|C_r^{709}| / (|C_b^{709}| + |C_r^{709}|)$ 在 32 个硬件扇区之间线性插值出 $(A, B, E, F)$；相位偏移 `HSL_PHASE_OFFSET = 0.0`，硬件四主轴按二补数镜像映射到 `(8, 24, 0, 16)`（Q0 正向、Q1/Q3 反转）：
   $$Y' = Y_{\text{post}} + g_{EF}\,(E \cdot C_b + F \cdot C_r), \quad g_{EF} = 1.18$$
   $$C'_b = A \cdot C_b + B \cdot C_r, \qquad C'_r = -B \cdot C_b + A \cdot C_r$$
   硬件 ARM 汇编 `ssat r2, #12, r2` 实测确认 $(E, F)$ 的安全不溢出范围为 `[-475, +475]`（Q8 约 `±1.85`）。`hsl_hue_to_hw`、`hsl_ef_gain`、`hsl_phase_offset`、`hsl_max_norm` 与 BT.709 矩阵均来自 `profiles/<camera>.json`，替换机身档案后前向模拟、反演与联合优化自动切换到该机身硬件参数。
5. **5 锚点亮度-色度缩放（`Y2C_GAIN`, Q10 定点）与最终 YCbCr→sRGB**：
   单级探针证实 `Y2C` 的查表自变量是 **进入 `B16_0` 之前的 `Y_raw`**（而非 `Y_post`）：
   $$(C''_b, C''_r) = \mathrm{Y2C}(Y_{\text{raw}}) \cdot (C'_b, C'_r)$$

### 2. 离线前向仿真（Offline Simulation）

由于 `(B16_0, A6_0)` 均为单调可逆表，基于 Z30 原厂 `Standard (OFF)` 直出图（或 NEF 内嵌 Standard 预览图），可通过 `invert_stock_to_pre_lin()` 代数反解得到进入 MIPU 之前的线性输入信号 $\mathbf{c}_{\text{lin}}$：

$$\mathbf{c}_{\text{std}} \xrightarrow{\;\mathrm{BT.601}\;} (Y_p, C_{bp}, C_{rp}) \xrightarrow{\;\mathrm{B16\_0}^{-1},\; \mathrm{A6\_0}^{-1}\;} (Y_r, C_{br}, C_{rr}) \xrightarrow{\;\mathrm{RGB}^{2.2}\;} \mathbf{c}_{\text{lin}}$$

再将编译后的 1 KiB `.YF4`（解包出量化后的 `CMAT / RG01 / HS01 / Y2C`）代入 `b16_forward_rgb65_hsl()`，即可在离线环境下直接仿真机内输出并与 NX Studio 参考 TIFF 做色差评估。

### 3. 色卡重建与机内底座亮度对齐（`hald.py`）

- **白框空间光晕剔除与截断过滤**：`Z30_HaldMaster_v2.NEF` 含 4,930 个色块（`85×58`）。v5 剔除了 `X_base` 死黑/死白截断块（`≤ 0.004` 或 `≥ 0.996`），并移除了紧贴纯白定位边框、在负清晰度（如 `clarity = -4`）下会渗入最高 `+2.46 L*` 白框光晕的底部 `extra17` 条带（编号 `4913..4929`）。
- **3D 拉普拉斯平滑共轭梯度重建**：在有效色块上通过 Conjugate Gradient 求解 $21^3$ 残差网格（带二阶拉普拉斯平滑与一阶梯度正则），重采样为标准 $33^3$ `.cube`。10% 留出交叉验证平均误差为 `0.28–0.49 ΔE2000`。
- **机内 Standard → NX Studio Standard 纯标量底座对齐（`Z30_CAM_TO_NX_Y17`）**：实测表明即使关闭 ADL，Z30 机内原厂 Standard JPEG 仍比 NX Studio Standard 基准系统性偏亮约 `+0.65 ~ +0.78 L*`。v5 在色卡重建阶段引入了从独立参考场景中性灰像素（`max(RGB) - min(RGB) < 0.06`）标定的 17 节点**纯标量亮度曲线**（只缩放亮度、保持 $R:G:B$ 比例，零色相偏移），用于补偿底座亮度差。

### 4. 全色域逆向采样与 CIE $L^*$ 交替联合优化（`compiler.py`）

- **100% 无裁切后级逆向采样**：早期版本在 `A6_0` 放大之前的 `rgb_pre` 空间均匀撒点并剔除超界样本，在真实 Q11 `A6_0`（峰值 `3.48×`）下高达 **94.4%** 的中高饱和训练样本会被静默裁掉。v5 改为直接在最终 sRGB 空间 `[0.015, 0.985]³` 均匀撒 $15^3 = 3{,}375$ 个点，再用 `invert_stock_to_pre_lin()` 精确反解为 `rgb_pre_lin`，实现 **100% 全色域样本存活**。
- **CIEDE2000 感知加权 Levenberg-Marquardt（LM）**：对 110 维连续参数（`6` 个 CMAT 非对角元 + `3×33` 个单调 RGB 曲线控制点 + `5` 个 Y2C 锚点）按目标 CIE Lab 的 $(1/S_L, 1/S_C, 1/S_H)$ 感知权重和摄影色彩统计权重 `photo_weight` 做阻尼最小二乘优化，同时施加**前级（无 HS01）与后级（含 HS01）双中性灰轴锁定**，防止 `RG01` 依赖 `HS01` 互相抵消而引发暗部色偏。
- **CIE $L^*$ 空间 3 步 Gauss-Newton `HS01` 求解器**：在 `LM ↔ HS01` 3 轮交替迭代中，先在 YCbCr 色度平面带周期平滑正则求闭式解 $(A_{32}, B_{32})$，随后固定旋转后的 $(C'_b, C'_r)$，针对最终 sRGB→CIE $L^*$ 的非线性雅可比 $\partial L^* / \partial Y$ 执行 **3 步 Gauss-Newton 迭代**直接最小化感知明度残差，解决传统 BT.601 $Y'$ 拟合忽略高饱和 Helmholtz-Kohlrausch 亮度偏移的问题。

### 5. 1,024 字节 `.YF4` 二进制布局

| 字节偏移 | 大小 | 魔数 | 内容说明 |
| :--- | :---: | :---: | :--- |
| `0x000`–`0x05F` | `96 B` | `ZYF4` | 文件头（版本、SHA-256 校验摘要、32 字节 ASCII 机内预设名） |
| `0x060`–`0x0EF` | `144 B` | `MP01` | 标志位（`VALID \| DIRECT_ISP \| RGB65`）、`CMAT` 9×`int16` (Q10)、回退 17 点曲线、`Y2C_GAIN` 5×`uint16` (Q10) |
| `0x0F0`–`0x1F7` | `264 B` | `HS01` | 32 扇区 × 4 (`A, B, E, F`) `int16` (Q8)，按 EXPEED 6 四象限硬件索引排列 |
| `0x200`–`0x38F` | `400 B` | `RG01` | 3 通道 × 65 点 `uint16`（12-bit `0..4095`，单调非递减），写入 `param+0x64` |

### 6. 全系 EXPEED 6 机身档案（`profiles/*.json`）

`profiles/z30.json` 是内置的 Z30 默认标定档案，由 `z30_isp/body_profile.py` 统一加载与校验：

| 字段 | 说明 |
| :--- | :--- |
| `schema_version` / `camera` / `profile_id` / `isp` | 档案元数据（`schema_version: 1`、`isp: "EXPEED 6"`） |
| `b16_33` | 33 点下拉亮度 S 曲线（锚定 `0.0`/`1.0`，单调递增） |
| `a6_33` | 33 点亮度色度增益曲线（正值、平滑） |
| `y_scale_in` / `y_scale_out` | 亮度输入/输出缩放比（Z30 为 `1.0 / 1.0`） |
| `hsl_hue_to_hw` | 32 扇区二补数硬件索引表 `[8, 25, ..., 9]` |
| `hsl_ef_gain` / `hsl_phase_offset` / `hsl_max_norm` | HS01 明度耦合增益（Z30 `1.18`）、相位偏移 `0.0`、Q8 半径上限 `1.5` |
| `hsl_bt709_matrix` | BT.601 → 未归一化 BT.709 色差的 2×2 矩阵 `[[1.890188, 0.212685], [0.118188, 1.614685]]` |
| `calibration_metrics`（标定输出附加） | B03/B04 拟合前后 Mean/P95/Max ΔE2000、旧反码表 vs 新二补数表对照与 270° 青绿带误差 |

`whitebox/np3_to_yf4.py`、`z30_isp/compiler.py` 与 `convert.py` 均接受可选 `body_profile` / `--body-profile <path-or-z30>`；不传时默认使用 Z30 参数，行为与旧版完全一致。`calibrate/calibrate_body.py` 可为任意 EXPEED 6 机身生成同格式档案。

---

## 实拍对比（v5）

2026-12-13 在 Nikon Z30（C 1.20）实机上使用同一张原始 RAW（`DSC_8343.NEF`）通过机内润色直出 4 份不同风格的灵活色彩 `.NP3` 配方（编译器 **v5**），并与 NX Studio 原厂 16-bit TIFF 逐像素对齐（0 像素偏移，空间相关性 `r = 0.9965–0.9985`）。每行左侧为机内 1 KiB Direct-ISP 直出 JPEG，右侧为 NX Studio 原厂参考。

![Z30 1 KiB Direct-ISP v5 与 NX Studio 实拍对比](docs/images/z30-direct-isp-vs-nx-studio.jpg)

同源 RAW（`DSC_8343.NEF`）下 **v4 实拍 → v5 实拍 → NX Studio 原厂** 三栏演进对比（直观对比偏亮与偏绿修复效果）：

![Z30 Direct-ISP v4 与 v5 及 NX Studio 三栏演进对比](docs/images/z30-direct-isp-v4-vs-v5-vs-nx.jpg)

在 `1392×928`（4×4 无位移盒滤波，全图 32 万采样像素）上的 CIE ΔE2000 实测统计如下：

| 配方 | 样张 | `v3` 实拍均值 | `v4` 实拍均值 | `v5` 离线预测 | **`v5` 实拍均值** | **`v5` 中位数** | `v5` P95 | RGB MAE | 均值偏移 `(L*, a*, b*)` |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `Hidamari_Haruka` | `DSC_8351` | 3.51 | 4.21 | 2.65 | **2.78** | **2.57** | 5.05 | 0.0190 | `(+0.59, -1.72, -1.87)` |
| `Japanesque_Arashida` | `DSC_8350` | 3.92 | 4.22 | 3.17 | **3.14** | **2.87** | 6.56 | 0.0194 | `(+1.25, -1.45, -0.31)` |
| `Yuragi_Hinami` | `DSC_8348` | 4.12 | 4.31 | 2.94 | **3.15** | **2.95** | 6.03 | 0.0247 | `(+2.41, -0.63, +1.63)` |
| `VitalityFilm_Pmango` | `DSC_8349` | 4.42 | 5.07 | 3.79 | **3.92** | **3.40** | 7.75 | 0.0282 | `(+1.83, +1.98, -1.82)` |
| **4 预设均值** | — | **3.99** | **4.45** | **3.14** | **3.24** | **2.95** | **6.35** | **0.0228** | `(+1.52, -0.46, -0.59)` |

演进说明：

- **版本演进**：4 预设实拍均值从 v1 `4.60` → v3 `3.99` → v5 `3.24`（中位数 `2.95`，RGB MAE 均值 `0.0228`），详见 [CHANGELOG.md](CHANGELOG.md)。
- **离线仿真对比**：4 预设离线仿真均值 `3.14`，实拍均值 `3.24`。
- **单像素硬件物理边界**：不含负清晰度空间算子的 `Hidamari_Haruka` 实拍为 `2.78`（亮度差 `+0.59 L*`）；`Yuragi_Hinami` 与 `VitalityFilm_Pmango` 在原始 `.NP3` 中带有 `clarity = -4` 与局部 `fc_highlights/fc_shadows` 2D 空间邻域算子，属于单像素点对点 LUT 的固有边界。
- 4 份配方均无色带断层或暗部色雾溢出，原始 NEF 数据保持 100% 原厂无损。

### 5 款新 `.NP3` 盲测实拍（v5 一键无头编译）

另选取 5 款未参与调试过程的尼康云创 `.NP3` 配方，经本工具一键无头编译后，在同源 `DSC_8343.NEF` 上机内直出对比（0 像素偏移，空间相关性 `r = 0.9943–0.9996`）：

![Z30 1 KiB Direct-ISP v5 五款新预设盲测对比](docs/images/z30-direct-isp-v5-blind-test.jpg)

| 配方 | 样张 | CIE ΔE2000 均值 | 中位数 | P95 | RGB MAE | 均值偏移 `(L*, a*, b*)` |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| `clrportrait tsakai` | `DSC_8353` | **1.54** | **1.36** | 3.28 | 0.0085 | `(+0.52, -0.32, +1.02)` |
| `cloudy forest y2` | `DSC_8352` | **1.75** | **1.61** | 3.42 | 0.0104 | `(-0.09, -0.56, -0.47)` |
| `textured docmntry` | `DSC_8355` | **1.92** | **1.72** | 3.97 | 0.0116 | `(+0.56, -0.42, -0.74)` |
| `warmdimlight lu` | `DSC_8356` | **2.49** | **2.40** | 4.33 | 0.0167 | `(-1.00, -1.64, -1.34)` |
| `sunkissedcool` | `DSC_8354` | 3.89 | 3.58 | 7.62 | 0.0348 | `(+3.73, +1.73, +2.19)` |
| **5 预设均值** | — | **2.32** | **2.14** | **4.53** | **0.0164** | — |

---

## 与 NX Studio 的处理差异

| 环节 | Z30 Direct-ISP（本工具） | NX Studio 灵活色彩 |
| :--- | :--- | :--- |
| 处理路径 | 在 Z30 默认 Standard 管线中覆盖 `CMAT`、`param+0x64`（取景 65 点 / 拍照 129 点 RGB 曲线）、32 扇区 `HS01` 与 `Y2C_GAIN`，交由机内原厂 ISP 处理取景、视频与照片 JPEG。 | 在桌面端 RAW 显影管线中对 NEF 原生执行完整 `.NP3` 配方。 |
| 基础调整与曲线 | 通过 4,930 色块采样重建 3D 映射，完成机内/NX 底座对齐后对下游 `B16_0` / `A6_0` 做全色域非线性联合逆向编译。 | 原生执行反差、高光、阴影、白色、黑色、饱和度与自定义曲线。 |
| 八色混色与三段调色 | 由 32 扇区 `HS01`（含 CIE $L^*$ 空间 `E/F` 求解）与 `CMAT` + `RGB65` + `Y2C_GAIN` 联合拟合。 | 在原生混色与三段调色阶段独立执行。 |
| 锐化与清晰度 | 沿用相机端 Standard 优化校准的锐化与清晰度设置，不模拟 2D 空间邻域算子（如负 `clarity`）。 | 原生执行配方内的锐化、中等锐化与清晰度参数。 |
| 原始文件 | 原始 NEF 传感器数据完整保留，后期仍可在 NX Studio 中重新套用原始 `.NP3`。 | 可随时修改参数并重新显影。 |

---

## 参考项目与依赖

本项目基于以下开源项目与社区研究成果实现：

- **[WonderLantern/wonder-lantern-z30](https://github.com/WonderLantern/wonder-lantern-z30)**（MIT）：Nikon Z30 EXPEED 6 MIPU 寄存器分析、`MP01`/`HS01`/`.YF4` 文件结构及机内 `Photo LUT` 槽位框架。
- **[JKWTCN/z7ii-extensions](https://github.com/JKWTCN/z7ii-extensions)**：EXPEED 6 `param+0x64`（65/129 点 RGB 曲线）接口发现与尼康灵活色彩 `.NP3` 硬件适配思路。
- **[NumPy](https://github.com/numpy/numpy)**（BSD-3-Clause）：本工具唯一的第三方 Python 数值计算依赖。
- **[ssssota/nikon-flexible-color-picture-control](https://github.com/ssssota/nikon-flexible-color-picture-control)** / **[Pinksert/Nikon-Picture-Control-NCP-Analysis](https://github.com/Pinksert/Nikon-Picture-Control-NCP-Analysis)**：用于分析 `.NP3` 内部标签字段（如 `clarity`、`fc_highlights`、`fc_shadows`）以定位 2D 空间算子边界（未引入其代码）。

---

## 开源协议

本项目采用 **[MIT License](LICENSE)** 开源（与上游 [WonderLantern/wonder-lantern-z30](https://github.com/WonderLantern/wonder-lantern-z30) 一致，详见 [LICENSE](LICENSE)）。

> 本项目为独立开源工具，与尼康公司（Nikon Corporation）无任何关联；Nikon、EXPEED、NX Studio 等名称均为尼康公司注册商标。

---

## English

Offline converter that compiles Nikon Flexible Color `.NP3` presets, legacy `.NP3` files, or 3D `.cube` LUTs into **1,024-byte** Direct-ISP `.YF4` files for Nikon EXPEED 6 bodies (Z30 verified on hardware; extensible to Z50 / Zfc / Z5 / Z6 / Z6 II / Z7 / Z7 II via body calibration profiles).

Each output file stores all four EXPEED 6 MIPU hardware stages (`CMAT` 3×3 matrix, `param+0x64` 65/129-point RGB curves, 32-sector `HS01` chroma matrix, and `Y2C_GAIN` luminance-dependent chroma curve). **1 KiB Direct-ISP support has been merged into upstream [WonderLantern/wonder-lantern-z30](https://github.com/WonderLantern/wonder-lantern-z30/pull/71) (`main`, PR #71)**—copy generated `.YF4` files to `\Z30\LUT\LUT01.YF4`–`LUT16.YF4` on any recent official build to run directly on the camera ISP without leasing the 64 MiB LUT memory pool.

### Three Core Capabilities

1. **White-box Flexible Color `.NP3 -> 1 KiB .YF4` (primary)**: `convert.py --engine auto` detects Flexible Color (`0310 / 0x20`) `.NP3` files and runs [`whitebox/`](whitebox/README.md) directly with **zero dependency on NX Studio** (5-round `HS01/MP01/RG01` alternating joint optimization, ~5s per `.YF4`).
2. **Black-box / `.cube` conversion (full compatibility)**: `convert.py` + `z30_isp/` compile arbitrary 3D `.cube` LUTs, exported TIFFs, and legacy non-Flexible-Color `.NP3` files through the NX Studio 4,930-patch Hald workflow.
3. **Cross-body 5-minute calibration suite**: [`calibrate/`](calibrate/README.md) ships two 1,024-byte hardware probes (`B03.YF4` / `B04.YF4`) and `calibrate_body.py`, recovering any EXPEED 6 body's `b16_33`, `a6_33`, and `hsl_ef_gain` from three Hald captures (`STD` / `B03` / `B04`) into a standard `profiles/<camera>.json`.

> **Unified body hardware layer**: `profiles/z30.json` stores the verified Z30 defaults (`b16_33`, `a6_33`, 32-sector two's-complement `hsl_hue_to_hw`, `hsl_ef_gain`, `hsl_phase_offset`, `hsl_max_norm`, BT.709 2×2 chroma matrix). `whitebox/np3_to_yf4.py`, `z30_isp/compiler.py`, and `convert.py` all accept `--body-profile <path-or-z30>`; omitting it preserves the exact previous Z30 behavior.
>
> **Comparison with upstream's built-in `.NP3` importer**: `wonder-lantern-z30`'s built-in `np3_basis` uses a zero-dependency 60-control linear basis (`RG01 + HS01`, no NX Studio needed) for fast one-click conversion. This tool provides a continuous white-box joint compiler for Flexible Color `.NP3` plus a black-box **NX Studio 4,930-patch ground-truth sampling + probe-calibrated EXPEED 6 silicon modeling + full 4-stage (`CMAT + RG01 + HS01 + Y2C`) nonlinear joint optimization** path, outputting the exact same 1 KiB `.YF4` format with **3.24 mean / 2.95 median ΔE2000** across 4 diverse Flexible Color presets on real Z30 hardware.

### Algorithm Overview

1. **Calibrated EXPEED 6 MIPU Forward Model**: Verified on real Z30 hardware using orthogonal single-stage probe `.YF4` files via zero-shift in-camera `NEF (RAW) Processing`:
   - `CMAT` (3×3 linear RGB matrix, Q10) → `param+0x64` (`RGB65` 12-bit curves) → downstream stock ROM `B16_0` (`ys = 1.00`) & `A6_0` (**exact Q11 `/ 2048`**, `2.00×` Q12 scaling) → 32-sector `HS01` (`HSL_EF_GAIN = 1.18`, `±475` Q8 hardware bounds) → 5-anchor `Y2C_GAIN` indexed by pre-`B16_0` **`y_raw`**.
   - **EXPEED 6 32-sector HSL model**: BT.601 chroma is converted to unnormalized BT.709 colour-difference axes via the 2×2 matrix `[[1.890188, 0.212685], [0.118188, 1.614685]]`, indexed by each quadrant's L1 ratio with `HSL_PHASE_OFFSET = 0.0`; the four cardinal axes map through the hardware two's-complement table to `(8, 24, 0, 16)`.
   - Offline hardware simulation via algebraic inversion of stock `(B16_0, A6_0)` (`invert_stock_to_pre_lin()`) allows evaluating compiled `.YF4` files before shooting (`3.14` simulated vs `3.24` measured across the 4 test presets).
2. **Clean Hald Lattice & Camera-to-NX Base Alignment (`hald.py`)**:
   - Filters clipped patches and drops bottom-row `extra17` (`4913..4929`) to eliminate white-border spatial halo under negative Clarity, reconstructing a smooth $21^3 \rightarrow 33^3$ 3D LUT via Conjugate Gradient (`0.28–0.49` holdout ΔE2000).
   - Applies a 17-knot scalar luma-only curve (`Z30_CAM_TO_NX_Y17`, zero hue shift) learned from neutral grey pixels to align Z30 in-camera Standard base luminance to NX Studio Standard.
3. **Full-Gamut Inverse Sampling & CIE $L^*$ Alternating Optimization (`compiler.py`)**:
   - Samples $15^3 = 3{,}375$ unclipped points uniformly in post-stock sRGB `[0.015, 0.985]³` and algebraically inverts `(B16_0, A6_0)` (**100% gamut survival**, up from `7%` under forward pre-`A6` sampling).
   - Alternates **CIEDE2000-weighted Levenberg-Marquardt** (110 parameters with pre- and post-`HS01` neutral axis locking) with a **3-step Gauss-Newton `HS01 (E, F)` solver** directly minimizing nonlinear CIE $L^*$ residuals.
4. **Cross-Body Calibration (`calibrate/`)**: `generate_probes.py` writes the verified B03 (`CAL_CMAT_GAMMA`) and B04 (`CAL_HS01_Y2C`) probes; `calibrate_body.py` (NumPy + Pillow only, no SciPy) filters clipped patches, fits 33-point `b16_33`/`a6_33` with an anchored monotone Levenberg-Marquardt solver, performs a 1D search for `hsl_ef_gain` over `0.5..2.0`, compares the new two's-complement table against the legacy inverse table, and reports 270° cyan-green band error in `calibration_metrics`.

### Requirements

- Python 3.10+ with `numpy` (and `Pillow` only for `calibrate/` image loading): `pip install -r requirements.txt`.
- White-box Flexible Color `.NP3` and `.cube` conversion need **no NX Studio**. Legacy non-FC `.NP3` files need **Nikon NX Studio** installed locally, plus `Z30_HaldMaster_v2.NEF` downloaded from [GitHub Releases](https://github.com/Miku-Z/z30-direct-isp-tool/releases) and placed at `assets/Z30_HaldMaster_v2.NEF`.
- Camera running a WonderLantern build with [PR #71](https://github.com/WonderLantern/wonder-lantern-z30/pull/71), Picture Control set to **Standard**, Active D-Lighting set to **Off**.

### Workflow

#### Converting `.NP3` presets

1. Copy up to 16 `.NP3` files into `input_np3/` (prefer ASCII filenames).
2. Run `run.bat` or `python convert.py`. With the default `--engine auto`, Flexible Color (`0310 / 0x20`) `.NP3` files are compiled directly by the white-box engine (no NX Studio); legacy non-FC `.NP3` files use headless `SaveProcess.exe` when NX Studio is found, or the manual `nx_export/` TIFF workflow (`--manual-nx`). Outputs are `LUT01.YF4`–`LUT16.YF4` in `output_yf4/`.
3. Copy the generated `.YF4` files to `\Z30\LUT\` on the camera SD card. Use `--body-profile profiles/z50.json` for a calibrated non-Z30 body.

#### Calibrating another EXPEED 6 body

```powershell
python calibrate/generate_probes.py --out-dir probes
python calibrate/calibrate_body.py --std STD.JPG --b03 B03.JPG --b04 B04.JPG ^
  --out profiles/z50.json --camera "Nikon Z50"
python convert.py my_look.NP3 -o output_yf4/LUT01.YF4 --body-profile profiles/z50.json
```

See [calibrate/README.md](calibrate/README.md) for the complete 5-minute shooting checklist.

#### Converting `.cube` LUTs

Place `.cube` files into `input_cube/` and run `run.bat` or `python convert.py`. Outputs appear in `output_yf4/`.

### Camera comparison (v5)

Four Flexible Color `.NP3` presets were evaluated on a Nikon Z30 (C 1.20) on December 13, 2026 (compiler **v5**) using zero-shift in-camera NEF processing from the same RAW (`DSC_8343.NEF`, spatial correlation `r = 0.9965–0.9985`). The [comparison plate above](#实拍对比v5) shows the camera 1 KiB Direct-ISP JPEG on the left and the NX Studio 16-bit TIFF reference on the right:

| Preset | Frame | v3 Mean | v4 Mean | v5 Predicted | **v5 Mean ΔE2000** | **v5 Median** | v5 P95 | RGB MAE | Mean bias `(L*, a*, b*)` |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `Hidamari_Haruka` | `DSC_8351` | 3.51 | 4.21 | 2.65 | **2.78** | **2.57** | 5.05 | 0.0190 | `(+0.59, -1.72, -1.87)` |
| `Japanesque_Arashida` | `DSC_8350` | 3.92 | 4.22 | 3.17 | **3.14** | **2.87** | 6.56 | 0.0194 | `(+1.25, -1.45, -0.31)` |
| `Yuragi_Hinami` | `DSC_8348` | 4.12 | 4.31 | 2.94 | **3.15** | **2.95** | 6.03 | 0.0247 | `(+2.41, -0.63, +1.63)` |
| `VitalityFilm_Pmango` | `DSC_8349` | 4.42 | 5.07 | 3.79 | **3.92** | **3.40** | 7.75 | 0.0282 | `(+1.83, +1.98, -1.82)` |
| **4-preset mean** | — | **3.99** | **4.45** | **3.14** | **3.24** | **2.95** | **6.35** | **0.0228** | `(+1.52, -0.46, -0.59)` |

#### 5 Unseen `.NP3` Blind Test (v5 One-Click Headless)

Five additional Nikon Imaging Cloud `.NP3` presets (never used during calibration) were compiled via one-click headless mode and evaluated on the same `DSC_8343.NEF` (`r = 0.9943–0.9996`; see [comparison plate above](#5-款新-np3-盲测实拍v5-一键无头编译)):

| Preset | Frame | Mean ΔE2000 | Median | P95 | RGB MAE | Mean bias `(L*, a*, b*)` |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| `clrportrait tsakai` | `DSC_8353` | **1.54** | **1.36** | 3.28 | 0.0085 | `(+0.52, -0.32, +1.02)` |
| `cloudy forest y2` | `DSC_8352` | **1.75** | **1.61** | 3.42 | 0.0104 | `(-0.09, -0.56, -0.47)` |
| `textured docmntry` | `DSC_8355` | **1.92** | **1.72** | 3.97 | 0.0116 | `(+0.56, -0.42, -0.74)` |
| `warmdimlight lu` | `DSC_8356` | **2.49** | **2.40** | 4.33 | 0.0167 | `(-1.00, -1.64, -1.34)` |
| `sunkissedcool` | `DSC_8354` | 3.89 | 3.58 | 7.62 | 0.0348 | `(+3.73, +1.73, +2.19)` |
| **5-preset mean** | — | **2.32** | **2.14** | **4.53** | **0.0164** | — |

### References & Dependencies

- **[WonderLantern/wonder-lantern-z30](https://github.com/WonderLantern/wonder-lantern-z30)** (MIT): EXPEED 6 MIPU register research on Nikon Z30, `MP01`/`HS01`/`.YF4` binary format, and `Photo LUT` slot infrastructure.
- **[JKWTCN/z7ii-extensions](https://github.com/JKWTCN/z7ii-extensions)**: Discovery of the EXPEED 6 `param+0x64` (65/129-point RGB curve) interface and Flexible Color `.NP3` hardware adaptation concepts.
- **[NumPy](https://github.com/numpy/numpy)** (BSD-3-Clause): Sole third-party Python runtime dependency.
- **[ssssota/nikon-flexible-color-picture-control](https://github.com/ssssota/nikon-flexible-color-picture-control)** / **[Pinksert/Nikon-Picture-Control-NCP-Analysis](https://github.com/Pinksert/Nikon-Picture-Control-NCP-Analysis)**: Referenced for inspecting `.NP3` tag fields (`clarity`, `fc_highlights`, `fc_shadows`) during error analysis (no code imported).

### License

Released under the **[MIT License](LICENSE)** (matching upstream [WonderLantern/wonder-lantern-z30](https://github.com/WonderLantern/wonder-lantern-z30)). This project is unaffiliated with Nikon Corporation.
