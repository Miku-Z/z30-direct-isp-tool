<div align="center">

# 📜 版本演进与标定里程碑（Changelog）

<p>
  <a href="README.md">← 返回中文首页</a> ·
  <a href="README.en.md">English README</a> ·
  <a href="docs/ARCHITECTURE.md">EXPEED 6 硬件原理</a> ·
  <a href="calibrate/README.md">5 分钟标定指南</a>
</p>

</div>

---

本文件记录 **Z30 Direct-ISP Converter** 从初版原型到 **全系 EXPEED 6 通用工具箱** 的核心里程碑、硬件标定突破与真机 $\Delta E_{2000}$ 收敛历程。

---

## 🚀 v6.0 — 全系 EXPEED 6 通用化与 5 分钟跨机身标定（2026-12-28）

> **核心提交**：`e0dc26d`

### 统一 EXPEED 6 硬件层与 32 扇区对齐
- **黑盒编译器同步 PR #142 硬件模型**：`z30_isp/compiler.py` 的 `HSL_HUE_TO_HW` 升级为 EXPEED 6 二补数镜像四主轴 `(8, 24, 0, 16)`，`HSL_PHASE_OFFSET` 修正为 `0.0`；引入 `_hsl_sector_index()`（BT.601 → 未归一化 BT.709 2×2 变换 + 象限 L1 比值），与白盒引擎完全对齐。
- **可插拔机身标定档案**：新增 `profiles/z30.json` 与 `z30_isp/body_profile.py`；白盒（`whitebox/np3_to_yf4.py`）、黑盒（`z30_isp/compiler.py`）与统一入口（`convert.py`）全部支持 `--body-profile <path-or-z30>` 透传，默认保持 Z30 向后兼容。

### `calibrate/` 跨机身 5 分钟标定套件
- **`calibrate/generate_probes.py`**：一键生成 1,024 B 硬件探针 `B03.YF4`（`CAL_CMAT_GAMMA`）与 `B04.YF4`（`CAL_HS01_Y2C`），与 Z30 实机探针逐字节一致。
- **`calibrate/calibrate_body.py`**：纯 NumPy + Pillow（零 SciPy），采用 **Stage 1（`STD + B03 + B04` 联合 LM 反演 `b16_33 / a6_33 / hsl_ef_gain`）+ Stage 2（精细搜索与 32 扇区映射校验）**。在 Z30 实拍 3 张色卡图（4,913 色块）上 8.3 秒完成反演：`B03 = 0.85`、`B04 = 0.67`、`270°` 青绿段 `0.56`（新补码映射 `0.67` vs 旧逆序 `1.72`）。
- **`convert.py` 统一分流与测试套件**：新增 `--engine auto|whitebox|nx` 自动分流与 `tests/test_expeed6_tool.py`（10 项单元测试全通过）。

---

## 🎯 白盒灵活色彩引擎与 PR #142 32 扇区修复（2026-12-20 ~ 2026-12-24）

> **相关提交**：`43ea85f` / 上游 **[WonderLantern/wonder-lantern-z30#142](https://github.com/WonderLantern/wonder-lantern-z30/pull/142)**（已合并）

- **新增 `whitebox/` 免 NX Studio 灵活色彩引擎**：从尼康工坊（Nikon NX Studio）灵活色彩引擎逆向还原的纯 Python/NumPy 管线，支持 5 轮 `RG01 + MP01 + HS01` 交替联合优化直出 1 KiB `.YF4`（约 5s）或 3D `.cube`（约 0.3s）。
- **修复暗部偏色与黑点锚定**：补齐趾部中性灰约束与黑点锚定，消除强非对角 `CMAT` 导致的极暗部染色问题。
- **修复 EXPEED 6 32 扇区 `HS01` 映射**：实机探针证实硬件采用二补数镜像四主轴 `(8, 24, 0, 16)` 与 BT.709u L1 扇区索引，彻底消除 `S15 → S16` 青绿跳天蓝断层，并合入上游主干 PR #142。

---

## 📊 早期黑盒编译器真机演进总览（v1 → v5）

所有真机数据均在 **Nikon Z30（C 1.20）** 上使用同一组 4 款灵活色彩 `.NP3` 配方（`Hidamari_Haruka`、`Japanesque_Arashida`、`Yuragi_Hinami`、`VitalityFilm_Pmango`）零位移对比 NX Studio 16-bit TIFF：

![Z30 Direct-ISP v4 与 v5 及 NX Studio 三栏对比](docs/images/z30-direct-isp-v4-vs-v5-vs-nx.jpg)

| 版本 | 日期 | Commit / Tag | `Hidamari` | `Japanesque` | `Yuragi` | `Vitality` | **4 预设均值** | 关键突破 |
| :--- | :---: | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **v1** | 2026-12-11 | `00426d6` (`v1.0`) | 2.45 | 5.42 | 5.59 | 4.92 | **4.60** | 首次打通 1 KiB 四级 Direct-ISP 硬件闭环 |
| **v2** | 2026-12-11 | *(内部迭代)* | 3.30 | 3.84 | 4.60 | 4.02 | **3.94** | 全色域统计加权与 `HS01` 联合迭代 |
| **v3** | 2026-12-11 | `06ce67f` (`v3.0`) | 3.51 | 3.92 | 4.12 | 4.42 | **3.99** | CIEDE2000 加权 LM + 前后级中性灰双锁；合入上游 **PR #71** |
| **v4** | 2026-12-13 | *(实验已回退)* | 4.21 | 4.22 | 4.31 | 5.07 | **4.45** | 探针发现 `A6_0` 为 Q11，暴露前级采样丢点 93% 问题 |
| **v5** | 2026-12-13 | `57ba6c4` (`v5.0`) | **2.78** | **3.14** | **3.15** | **3.92** | **3.24** | 100% 后级逆向采样 + CIE $L^*$ `HS01` + 去白框光晕与底座对齐；5 款盲测均值 **`2.32`** |

<details>
<summary><b>📝 展开 v1–v5 详细研发记录</b></summary>

### v5.0 — 精确硅片标定与全色域逆向编译（2026-12-13，`57ba6c4`）
- 确认 `A6_0` 为精确 Q11（`/ 2048`）、`B16_0` 缩放比 `1.00 / 1.00`、`HSL_EF_GAIN = 1.18`、`Y2C_GAIN` 按 `y_raw` 查表。
- 新增 `invert_stock_to_pre_lin()` 后级逆向采样，训练样本存活率从 `7%` 提升至 `100%`。
- 将 `HS01 (E, F)` 升级为 CIE $L^*$ 空间 3 步 Gauss-Newton 迭代，硬件安全限幅放宽至 `±475` Q8。
- 剔除色卡底部受白框负清晰度光晕污染的 `extra17` 条带，并引入 17 节点纯标量亮度底座对齐曲线 `Z30_CAM_TO_NX_Y17`。

### v4 — 单级硬件探针标定与踩坑复盘（2026-12-13，未合并）
- 利用机内 `NEF (RAW) 处理` 零位移特性构造 4 组正交探针剥离出 EXPEED 6 硅片真实定标参数；定位并复盘前级撒点裁切导致退步的根因，直接催生 v5。

### 上游固件合入里程碑（2026-12-13，`dd637e0`）
- 1,024 字节 Direct-ISP 格式通过 **[WonderLantern/wonder-lantern-z30#71](https://github.com/WonderLantern/wonder-lantern-z30/pull/71)** 正式合入官方主干。

### v3.0 — CIEDE2000 感知优化与模块化重构（2026-12-11，`06ce67f`）
- 引入 CIEDE2000 感知权重与双中性灰轴锁定，拆分为 `z30_isp/` 模块包与固定文件夹工作流。

### v1.0 — 独立 1 KiB Direct-ISP 转换器初版（2026-12-11，`00426d6`）
- 首次实现不占用 64 MiB LUT 内存池、仅用 1,024 字节驱动 Z30 原厂 ISP 实时渲染取景、视频与静图。

</details>
