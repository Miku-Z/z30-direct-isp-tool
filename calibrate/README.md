<div align="center">

# 🧭 EXPEED 6 跨机身 5 分钟自标定套件

[![Zero SciPy](https://img.shields.io/badge/Deps-NumPy%20%2B%20Pillow-00B894?style=flat-square)](#一准备两枚硬件探针)
[![Runtime](https://img.shields.io/badge/Solve%20Time-~10%20Seconds-0984E3?style=flat-square)](#三一键联合反演标定)
[![Verified](https://img.shields.io/badge/Z30%20Real%20Shots-B03%200.85%20%7C%20B04%200.67-6C5CE7?style=flat-square)](#三一键联合反演标定)

<p>
  <a href="../README.md">← 返回中文首页</a> ·
  <a href="../README.en.md">English README</a> ·
  <a href="../docs/ARCHITECTURE.md">EXPEED 6 硬件原理</a>
</p>

</div>

---

本套件用于给任意 **Nikon EXPEED 6** 机身（Z30 / Z50 / Zfc / Z5 / Z6 / Z6 II / Z7 / Z7 II 等）快速生成专属硬件标定档案 `profiles/<camera>.json`。完成后，白盒与黑盒编译器只需加上 `--body-profile profiles/<camera>.json` 即可自动适配新机身，**无需修改一行代码**。

> [!TIP]
> **零 SciPy / 零 NX Studio 依赖**：只需安装 `numpy` 与 `Pillow`，实拍 3 张色卡图后约 **10 秒** 完成全自动反演。

---

## 🔁 标定流程总览

```mermaid
flowchart LR
    A["1. 生成探针<br/>generate_probes.py"] --> B["B03.YF4 + B04.YF4<br/>拷入 SD 卡 LUT 槽"]
    B --> C["2. 实拍 3 张色卡图<br/>STD / B03 / B04"]
    C --> D["3. 一键反演<br/>calibrate_body.py"]
    D --> E["profiles/<camera>.json<br/>白盒 + 黑盒通用"]

    style A fill:#e8f8f5,stroke:#00b894
    style C fill:#fef5e7,stroke:#e67e22
    style D fill:#ebf5fb,stroke:#0984e3
    style E fill:#f4ecf7,stroke:#6c5ce7
```

---

## 一、准备两枚硬件探针

在仓库根目录执行：

```powershell
python calibrate/generate_probes.py --out-dir probes
```

将生成两枚 1,024 字节标准 `.YF4` 探针（与 Z30 实机验证版逐字节一致）：

| 文件 | 机内显示标题 | 探测目标 |
| :--- | :--- | :--- |
| `probes/B03.YF4` | `CAL_CMAT_GAMMA` | 非单位 CMAT + 线性 RGB65，重点约束机身下游亮度/色度曲线 `b16_33`、`a6_33` |
| `probes/B04.YF4` | `CAL_HS01_Y2C` | 32 扇区正交 `HS01` + `Y2C` 斜坡，联合约束 `a6_33`、`hsl_ef_gain` 并校验二补数扇区映射 |

将两枚探针复制到 SD 卡对应的 `Photo LUT` 槽位（例如 Z30 为 `\Z30\LUT\LUT01.YF4` 与 `LUT02.YF4`），确认机内菜单能识别并显示上述标题。

---

## 二、相机拍摄检查清单

> [!IMPORTANT]
> 三张照片必须**完全固定构图、曝光与白平衡**，只切换 `Photo LUT` 槽位；切勿开启自动白平衡或动态 D-Lighting。

拍摄前逐项勾选确认：

- [ ] **优化校准**：设为 **标准（Standard）**，锐化/对比度/清晰度/饱和度全部归 `0`。
- [ ] **白平衡**：设为 **固定色温**（如 `5000 K` 或手动预设），**关闭 AWB**。
- [ ] **动态 D-Lighting (ADL)**：**关闭**。
- [ ] **曝光**：**M 档**固定快门、光圈、ISO；色卡亮部不过曝（`< 255`）、暗部不死黑（`> 0`）。
- [ ] **机内增强**：关闭 HDR、多重曝光、高光保护与强降噪。
- [ ] **三脚架与构图**：对准 4,913 色块 Hald 色卡（保留完整**白色定位边框**），三张全程不移动相机。
- [ ] **保存格式**：最高画质 JPG、PNG 或 16-bit 无压缩 TIF 均可。

依次拍摄 3 张：

| 建议文件名 | 机内 Photo LUT 设置 | 角色 |
| :--- | :--- | :--- |
| `STD.JPG` | 关闭（或空槽） | 原厂 Standard 基准 |
| `B03.JPG` | `CAL_CMAT_GAMMA` (`B03.YF4`) | CMAT + 曲线探针 |
| `B04.JPG` | `CAL_HS01_Y2C` (`B04.YF4`) | HS01 + Y2C 探针 |

---

## 三、一键联合反演标定

```powershell
python calibrate/calibrate_body.py ^
  --std cal_images/STD.JPG ^
  --b03 cal_images/B03.JPG ^
  --b04 cal_images/B04.JPG ^
  --out profiles/z50.json ^
  --camera "Nikon Z50"
```

### Z30 真机实拍标定参考输出

以下为在 **Nikon Z30** 实拍 `STD / B03 / B04` 三张色卡图（4,913 色块）上的真实终端输出（耗时 **8.3 秒**）：

```text
[Calibrate] Extracted 4913 Hald patches from STD/B03/B04 captures
[Calibrate] B03 before: mean=0.8404 p95=2.2177 max=3.1166
[Calibrate] B04 before: mean=0.7332 p95=1.7237 max=10.7974
  [Stage1] iter 01/20: cost=21170.799 B03 mean=0.8313 p95=2.2284 | B04 mean=0.6923 p95=1.6820 ef=1.1665 (0.4s)
  ...
  [Stage1] iter 20/20: cost=18538.383 B03 mean=0.8544 p95=2.3161 | B04 mean=0.6692 p95=1.6023 ef=1.1042 (8.3s)
[Calibrate] B03 after : mean=0.8544 p95=2.3161 max=3.2489
[Calibrate] B04 after : gain=1.1160 mean=0.6665 p95=1.6176 max=4.4115
[Calibrate] 270deg band: before mean=0.6429 after mean=0.5599 (n=262)
[Calibrate] Mapping check: new two-complement mean=0.6665 vs old inverse mean=1.7182
[OK] Saved body profile -> profiles/z30_recal.json
```

> [!NOTE]
> **如何判断标定合格？**
> - 真机实拍下，`B03 after` 与 `B04 after` 的均值 $\Delta E_{2000}$ 均 **小于 `1.2`**（优秀档位 `< 0.9`）；
> - `270deg band` 青绿-天蓝段误差 **小于 `1.0`**；
> - `Mapping check` 中 `new two-complement` 显著低于 `old inverse`（通常低 2–3 倍）。

### 算法两阶段说明

1. **Stage 1（`STD + B03 + B04` 联合 LM 反演）**：过滤死黑/过曝裁切色块，以 Z30 默认曲线为初值，联合最小化 `B03` 与 `B04` 的 CIE Lab 残差（叠加单调性、二阶平滑与采样覆盖度先验正则），同步求解 33 点 `b16_33`、`a6_33` 与初始 `hsl_ef_gain`，避免单探针拟合导致的曲线耦合漂移。
2. **Stage 2（`hsl_ef_gain` 精搜与 32 扇区映射校验）**：在 `[0.5, 2.0]` 区间进行高精度 1D 网格搜索锁定 `hsl_ef_gain`，并自动对比 EXPEED 6 新二补数 32 扇区表与旧逆序表，将全套验收指标写入输出 JSON 的 `calibration_metrics`。

<details>
<summary><b>⚙️ 完整命令行参数表（点击展开）</b></summary>

| 参数 | 说明 |
| :--- | :--- |
| `--std` / `--b03` / `--b04` | 三张 Hald 色卡实拍图路径（JPG / PNG / TIF） |
| `--out <json>` | 输出机身档案路径（建议 `profiles/<id>.json`） |
| `--camera <名称>` | 写入档案的机身型号（如 `"Nikon Z50"`、`"Nikon Zfc"`） |
| `--profile-id <id>` | 可选；默认取 `--camera` 末段小写（如 `z50`） |
| `--b03-yf4` / `--b04-yf4` | 可选；若手工修改过探针文件，显式传入对应 `.YF4` |
| `--base-profile <json>` | 可选；初始曲线起点（默认 `profiles/z30.json`） |
| `--max-iter <N>` | Stage 1 联合优化最大迭代次数（默认 `30`） |
| `--quiet` | 静默模式，仅输出最终结果 |

</details>

---

## 四、在转换中使用新机身档案

```powershell
# 统一入口（自动识别白盒 / 黑盒 / .cube）
python convert.py "Look.NP3" -o output_yf4/LUT01.YF4 --body-profile profiles/z50.json

# 单独调用白盒或黑盒编译器
python whitebox/np3_to_yf4.py "Look.NP3" -o LUT02.YF4 --body-profile profiles/z50.json
python z30_isp/compiler.py "Film.cube" -o LUT03.YF4 --body-profile profiles/z50.json
```

---

## 五、常见问题排查

> [!WARNING]
> - **提示找不到白色定位边框**：色卡画面被裁切或白框过曝溶入背景，请留出完整白框重拍。
> - **有效色块太少**：整体过曝或欠曝严重，请降低或提高 0.5–1 EV 重拍，确保大部分色块 `0 < RGB < 255`。
> - **B03 / B04 拟合误差偏大（`> 1.5`）**：优先排查是否忘记关闭 ADL、开了自动白平衡，或 `B03` / `B04` 文件名传反。
