<div align="center">

# 🔬 EXPEED 6 Direct-ISP 硬件架构与算法原理

[![EXPEED 6 MIPU](https://img.shields.io/badge/Pipeline-CMAT%20%E2%86%92%20RG01%20%E2%86%92%20B16%2FA6%20%E2%86%92%20HS01%20%E2%86%92%20Y2C-6C5CE7?style=flat-square)](#1-expeed-6-mipu-前向硅片模型)
[![Binary Layout](https://img.shields.io/badge/.YF4%20Layout-1%2C024%20Bytes-00B894?style=flat-square)](#5-1024-字节-yf4-二进制布局)
[![PR #142](https://img.shields.io/badge/HS01%2032--Sector-Two's%20Complement%20Verified-0984E3?style=flat-square)](#1-expeed-6-mipu-前向硅片模型)

<p>
  <a href="../README.md">← 返回中文首页</a> ·
  <a href="../README.en.md">English README</a> ·
  <a href="../calibrate/README.md">5 分钟标定指南</a> ·
  <a href="../whitebox/README.md">白盒引擎详解</a> ·
  <a href="../CHANGELOG.md">版本演进</a>
</p>

</div>

---

本文档记录 **Nikon EXPEED 6 MIPU** 色彩管线的实机标定模型、1 KiB `.YF4` 二进制结构、机身标定档案规范（`profiles/*.json`），以及 Z30 实拍基准数据。

---

## 1. EXPEED 6 MIPU 前向硅片模型

```mermaid
flowchart LR
    IN["线性输入 RGB<br/>c_lin"] --> S1["1. CMAT (Q10)<br/>3×3 线性色彩矩阵"]
    S1 --> S2["2. RG01 (12-bit)<br/>65/129 点三通道曲线"]
    S2 --> S3["3. 只读 ROM 曲线<br/>B16_0 (亮度) + A6_0 (Q11 色度)"]
    S3 --> S4["4. HS01 (Q8)<br/>32 扇区 YCbCr 矩阵"]
    S4 --> S5["5. Y2C_GAIN (Q10)<br/>按 Y_raw 查表 5 锚点"]
    S5 --> OUT["sRGB 输出<br/>取景 / 视频 / JPEG"]

    style S1 fill:#e8f8f5,stroke:#00b894
    style S2 fill:#e8f8f5,stroke:#00b894
    style S3 fill:#fef9e7,stroke:#f1c40f
    style S4 fill:#ebf5fb,stroke:#0984e3
    style S5 fill:#f4ecf7,stroke:#6c5ce7
```

在 Z30 C 1.20 固件的 Standard 管线中，像素依次经过 **4 级可编程硬件表** 与 **2 张下游只读 ROM 曲线**（`B16_0 @ 0x116C8164`、`A6_0 @ 0x116C869C`）：

1. **早期 3×3 线性色彩矩阵（`CMAT`, Q10 定点）**
   $$\mathbf{c}_{\text{cm}} = \operatorname{clip}\!\left(\mathbf{M}_{\text{cmat}} \cdot \mathbf{c}_{\text{lin}},\; 0,\; 1\right), \quad \sum_j M_{ij} = 1$$
2. **三通道 12-bit 非线性 RGB 曲线（`param+0x64` / `RG01`）**
   取景与视频走 65 点硬件表，拍照走 129 点插值表：
   $$o_c = \mathrm{RGB65}_c\!\left(c_{\text{cm},c}^{1/2.2}\right), \quad c \in \{R, G, B\}$$
3. **BT.601 YCbCr + 下游只读 ROM 表（`B16_0` 与 `A6_0`）**
   $$Y_{\text{raw}} = 0.299\,o_R + 0.587\,o_G + 0.114\,o_B$$
   $$Y_{\text{post}} = \mathrm{B16\_0}(Y_{\text{raw}}), \qquad (C_b, C_r) = \mathrm{A6\_0}(Y_{\text{raw}}) \cdot (C_{b,\text{raw}}, C_{r,\text{raw}})$$
   - `B16_0` 输入/输出缩放比严格为 `1.00 / 1.00`；
   - `A6_0` ROM 表为精确 **Q11 定点格式（`raw / 2048`）**，峰值色度增益 `3.4843`。
4. **32 扇区 YCbCr 色相/饱和度/明度矩阵（`HS01`, Q8 定点，PR #142 验证）**
   将 BT.601 色差 $(C_b, C_r)$ 经 2×2 矩阵变换为未归一化 BT.709 色差轴：
   $$C_b^{709} = 1.890188\,C_b + 0.212685\,C_r, \qquad C_r^{709} = 0.118188\,C_b + 1.614685\,C_r$$
   按每象限 L1 比值 $|C_r^{709}| / (|C_b^{709}| + |C_r^{709}|)$ 在 32 扇区间线性插值 $(A, B, E, F)$；相位偏移 `HSL_PHASE_OFFSET = 0.0`，四主轴按硬件二补数镜像映射到 `(8, 24, 0, 16)`：
   $$Y' = Y_{\text{post}} + g_{EF}\,(E \cdot C_b + F \cdot C_r), \quad g_{EF} = 1.18\text{（Z30 默认）}$$
   $$C'_b = A \cdot C_b + B \cdot C_r, \qquad C'_r = -B \cdot C_b + A \cdot C_r$$
   硬件 ARM 汇编 `ssat r2, #12, r2` 确认 $(E, F)$ 安全不溢出范围为 `[-475, +475]`（Q8 约 `±1.85`）。
5. **5 锚点亮度-色度缩放（`Y2C_GAIN`, Q10 定点）**
   探针证实 `Y2C` 的查表自变量是进入 `B16_0` 之前的 **`Y_raw`**（而非 `Y_post`）：
   $$(C''_b, C''_r) = \mathrm{Y2C}(Y_{\text{raw}}) \cdot (C'_b, C'_r)$$

---

## 2. 离线前向仿真（Offline Simulation）

由于 `(B16_0, A6_0)` 单调可逆，可从任意原厂 `Standard` 图代数反解进入 MIPU 之前的线性输入信号 $\mathbf{c}_{\text{lin}}$：

$$\mathbf{c}_{\text{std}} \xrightarrow{\;\mathrm{BT.601}\;} (Y_p, C_{bp}, C_{rp}) \xrightarrow{\;\mathrm{B16\_0}^{-1},\; \mathrm{A6\_0}^{-1}\;} (Y_r, C_{br}, C_{rr}) \xrightarrow{\;\mathrm{RGB}^{2.2}\;} \mathbf{c}_{\text{lin}}$$

将解包后的 1 KiB `.YF4` 参数代入前向模型，即可在不上机的情况下高精度预测真机输出（4 款测试预设离线均值 `3.14` vs 实拍均值 `3.24`）。

---

## 3. 黑盒色卡重建与底座对齐（`z30_isp/hald.py`）

- **白框光晕剔除**：`Z30_HaldMaster_v2.NEF` 含 4,930 色块（`85×58`），剔除死黑/死白截断块（`≤ 0.004` 或 `≥ 0.996`）与受白框负清晰度光晕污染的底部 `extra17` 条带（`4913..4929`）。
- **3D 共轭梯度平滑重建**：在有效色块上求解 $21^3$ 拉普拉斯平滑残差网格，重采样为 $33^3$ `.cube`（10% 留出交叉验证误差 `0.28–0.49 ΔE2000`）。
- **机内→NX 底座亮度对齐（`Z30_CAM_TO_NX_Y17`）**：使用独立中性灰样本标定的 17 节点纯标量亮度曲线，补偿 Z30 机内 Standard 相对 NX Studio Standard 固有的 `+0.65 ~ +0.78 L*` 偏亮且零色相偏移。

---

## 4. 全色域逆向采样与 CIE $L^*$ 联合优化（`z30_isp/compiler.py`）

- **100% 无裁切后级逆向采样**：在最终 sRGB `[0.015, 0.985]³` 均匀撒 $15^3 = 3{,}375$ 点，再经 `invert_stock_to_pre_lin()` 反解至前级线性空间，彻底解决前级采样在高 `A6_0` 增益下丢失 93% 样本的问题。
- **CIEDE2000 加权 Levenberg-Marquardt**：联合优化 110 维连续参数（`6` 个 CMAT 非对角元 + `3×33` 单调 RGB 曲线 + `5` 个 Y2C 锚点），并施加前级与后级**双中性灰轴锁定**防暗部偏色。
- **CIE $L^*$ 空间 3 步 Gauss-Newton `HS01` 求解**：在 `LM ↔ HS01` 交替迭代中，先求色度矩阵 $(A_{32}, B_{32})$，再针对非线性雅可比 $\partial L^* / \partial Y$ 做 3 步 Gauss-Newton 最小化感知明度残差。

---

## 5. 1,024 字节 `.YF4` 二进制布局

| 字节偏移 | 大小 | 魔数 | 内容说明 |
| :--- | :---: | :---: | :--- |
| `0x000`–`0x05F` | `96 B` | `ZYF4` | 文件头（版本、SHA-256 摘要、32 字节 ASCII 机内标题） |
| `0x060`–`0x0EF` | `144 B` | `MP01` | 标志位（`VALID \| DIRECT_ISP \| RGB65`）、`CMAT` 9×`int16` (Q10)、回退 17 点曲线、`Y2C_GAIN` 5×`uint16` (Q10) |
| `0x0F0`–`0x1F7` | `264 B` | `HS01` | 32 扇区 × 4 (`A, B, E, F`) `int16` (Q8)，按 EXPEED 6 补码硬件索引排列 |
| `0x200`–`0x38F` | `400 B` | `RG01` | 3 通道 × 65 点 `uint16`（12-bit `0..4095`，单调非递减），写入 `param+0x64` |

---

## 6. 机身标定档案规范（`profiles/*.json`）

由 `z30_isp/body_profile.py` 统一加载与校验，白盒与黑盒引擎共同消费：

| 字段 | 说明 |
| :--- | :--- |
| `schema_version` / `camera` / `profile_id` / `isp` | 档案元数据（`schema_version: 1`、`isp: "EXPEED 6"`） |
| `b16_33` | 33 点下游亮度 S 曲线（锚定 `0.0` / `1.0`，单调递增） |
| `a6_33` | 33 点亮度色度增益曲线（正值、平滑） |
| `y_scale_in` / `y_scale_out` | 亮度输入/输出缩放比（Z30 为 `1.0 / 1.0`） |
| `hsl_hue_to_hw` | 32 扇区二补数硬件索引表 `[8, 25, ..., 9]` |
| `hsl_ef_gain` / `hsl_phase_offset` / `hsl_max_norm` | HS01 明度耦合增益（Z30 `1.18`）、相位偏移 `0.0`、Q8 半径上限 `1.5` |
| `hsl_bt709_matrix` | BT.601 → 未归一化 BT.709 2×2 色差矩阵 `[[1.890188, 0.212685], [0.118188, 1.614685]]` |
| `calibration_metrics`（可选） | `calibrate_body.py` 写入的 B03/B04 前后 ΔE2000 与 270° 扇区校验报告 |

---

## 7. Z30 真机实拍完整基准（v5）

同源 `DSC_8343.NEF` 机内润色直出（`1392×928` 全图 32 万采样像素，空间相关性 `r = 0.9965–0.9985`）：

![Z30 Direct-ISP v4 与 v5 及 NX Studio 三栏演进对比](images/z30-direct-isp-v4-vs-v5-vs-nx.jpg)

### 4 款典型风格预设演进

| 配方 | 样张 | `v3` 均值 | `v4` 均值 | `v5` 预测 | **`v5` 实拍均值** | **`v5` 中位数** | `v5` P95 | RGB MAE | 均值偏移 `(L*, a*, b*)` |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `Hidamari_Haruka` | `DSC_8351` | 3.51 | 4.21 | 2.65 | **2.78** | **2.57** | 5.05 | 0.0190 | `(+0.59, -1.72, -1.87)` |
| `Japanesque_Arashida` | `DSC_8350` | 3.92 | 4.22 | 3.17 | **3.14** | **2.87** | 6.56 | 0.0194 | `(+1.25, -1.45, -0.31)` |
| `Yuragi_Hinami` | `DSC_8348` | 4.12 | 4.31 | 2.94 | **3.15** | **2.95** | 6.03 | 0.0247 | `(+2.41, -0.63, +1.63)` |
| `VitalityFilm_Pmango` | `DSC_8349` | 4.42 | 5.07 | 3.79 | **3.92** | **3.40** | 7.75 | 0.0282 | `(+1.83, +1.98, -1.82)` |
| **4 预设均值** | — | **3.99** | **4.45** | **3.14** | **3.24** | **2.95** | **6.35** | **0.0228** | `(+1.52, -0.46, -0.59)` |

### 5 款未见 `.NP3` 盲测实拍

| 配方 | 样张 | Mean $\Delta E_{2000}$ | 中位数 | P95 | RGB MAE | 均值偏移 `(L*, a*, b*)` |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| `clrportrait tsakai` | `DSC_8353` | **1.54** | **1.36** | 3.28 | 0.0085 | `(+0.52, -0.32, +1.02)` |
| `cloudy forest y2` | `DSC_8352` | **1.75** | **1.61** | 3.42 | 0.0104 | `(-0.09, -0.56, -0.47)` |
| `textured docmntry` | `DSC_8355` | **1.92** | **1.72** | 3.97 | 0.0116 | `(+0.56, -0.42, -0.74)` |
| `warmdimlight lu` | `DSC_8356` | **2.49** | **2.40** | 4.33 | 0.0167 | `(-1.00, -1.64, -1.34)` |
| `sunkissedcool` | `DSC_8354` | 3.89 | 3.58 | 7.62 | 0.0348 | `(+3.73, +1.73, +2.19)` |
| **5 预设均值** | — | **2.32** | **2.14** | **4.53** | **0.0164** | — |

---

## 8. 与 NX Studio 的物理边界差异

| 环节 | Direct-ISP 1 KiB（本工具） | NX Studio 原生显影 |
| :--- | :--- | :--- |
| **点对点色彩与影调** | 由 `CMAT + RG01 + HS01 + Y2C` 四级硬件联合拟合，零内存开销实时生效于取景、视频与 JPEG | 桌面端软件管线原生执行完整配方 |
| **2D 空间邻域算子** | 沿用机内 Standard 锐化/清晰度设置，不模拟负 `clarity` 或局部 `fc_highlights/shadows` 邻域光晕 | 原生执行清晰度与局部高光阴影 |
| **原始 RAW 数据** | 原始 NEF 100% 原厂无损保留，后期随时可回 NX Studio 重套 | 随时无损修改参数 |
