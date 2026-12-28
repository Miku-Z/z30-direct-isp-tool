# EXPEED 6 跨机身 5 分钟自标定套件

本目录用于给任意 **尼康 EXPEED 6** 机身（Z30 / Z50 / Zfc / Z5 / Z6 / Z6 II / Z7 / Z7 II 等）快速标定专属硬件档案 `profiles/<camera>.json`。标定完成后，白盒与黑盒编译器都会自动使用该机身的 `B16_33`、`A6_33` 曲线与 `HS01` 增益，无需修改源码。

> 依赖：`numpy` 与 `Pillow`（读取 JPG / PNG / TIF 色卡图）；标定算法不依赖 SciPy。

---

## 一、准备两枚硬件标定探针

在仓库根目录运行：

```powershell
python calibrate/generate_probes.py --out-dir probes
```

会生成两枚 1,024 字节 Direct-ISP `.YF4` 探针（与 Z30 实机验证版本逐字节一致）：

| 文件 | 机内标题 | 用途 |
| :--- | :--- | :--- |
| `probes/B03.YF4` | `CAL_CMAT_GAMMA` | 非单位 CMAT + 线性 RGB65 探针，用于从 `STD` + `B03` 反演机身 `B16_33` / `A6_33` 曲线 |
| `probes/B04.YF4` | `CAL_HS01_Y2C` | 单位 CMAT + 32 扇区正交 `HS01` + `Y2C` 斜坡探针，用于反演 `hsl_ef_gain` 并校验二补数 32 扇区映射 |

把两枚探针复制到相机 SD 卡的 LUT 槽位（例如 Z30 为 `\Z30\LUT\LUT01.YF4` 与 `LUT02.YF4`；其他机型按对应固件的 Photo LUT 目录放置），确认机内 `Photo LUT` 能加载并显示 `CAL_CMAT_GAMMA` / `CAL_HS01_Y2C`。

---

## 二、相机拍摄设置（拍摄前逐项确认）

以下设置保证三张色卡图处于同一线性场景与同一原厂底座，避免白平衡/动态范围算法混入标定：

- **优化校准**：**标准（Standard）**，其余参数保持默认（对比度、清晰度、锐化、饱和度均为 0）。
- **白平衡**：**固定色温**（如 5000 K，或手动预设白平衡），**不要用自动白平衡 AWB**。
- **动态 D-Lighting (ADL)**：**关闭**。
- **曝光**：M 档固定快门/光圈/ISO，三张保持完全一致；关闭包围曝光与电子前帘以外的改变；确保高光不过曝、暗部不死黑。
- **其他机内处理**：关闭 HDR、多重曝光、降噪过强、高光保护（D-Lighting / 高光保留等）与自动畸变/暗角补偿；镜头保持同一焦距与光圈。
- **拍摄方式**：三脚架固定相机，使用同一张 Hald 色卡图（4913 色块 + 白色定位边框，可用 `Z30_HaldMaster_v2` 对应的色卡图/母片），画面充满取景器且**不要裁切或缩放**，保留白色定位边框。
- **文件格式**：JPG 最高画质、PNG 或 16-bit 无压缩 TIF 均可（标定脚本通过 `z30_isp/hald.py` 自动定位白框并提取前 4,913 个有效色块）。

对同一张色卡依次拍三张：

| 文件名建议 | 机内设置 | 说明 |
| :--- | :--- | :--- |
| `STD.JPG` | 正常 `Photo LUT` 关闭（或空槽） | 机身标准优化校准基准 |
| `B03.JPG` | `Photo LUT` 选择 `CAL_CMAT_GAMMA`（`B03.YF4`） | 曲线反演探针 |
| `B04.JPG` | `Photo LUT` 选择 `CAL_HS01_Y2C`（`B04.YF4`） | HS01 增益与扇区映射探针 |

> 三张必须不移动构图、不改曝光、不改白平衡；只需切换 `Photo LUT` 槽位后重拍。

---

## 三、一键标定

把三张图放到任意目录，例如 `cal_images/`，在仓库根目录运行：

```powershell
python calibrate/calibrate_body.py ^
  --std cal_images/STD.JPG ^
  --b03 cal_images/B03.JPG ^
  --b04 cal_images/B04.JPG ^
  --out profiles/z50.json ^
  --camera "Nikon Z50"
```

如果实际使用的探针 `.YF4` 不是刚生成的标准文件（例如手工改名或修改过），显式传入：

```powershell
python calibrate/calibrate_body.py --std STD.JPG --b03 B03.JPG --b04 B04.JPG ^
  --out profiles/z6.json --camera "Nikon Z6" ^
  --b03-yf4 probes/B03.YF4 --b04-yf4 probes/B04.YF4
```

常用参数：

| 参数 | 说明 |
| :--- | :--- |
| `--std <图>` | 标准优化校准色卡图（JPG / PNG / TIF） |
| `--b03 <图>` / `--b04 <图>` | B03 / B04 探针色卡图 |
| `--out <json>` | 输出机身档案路径，建议 `profiles/<id>.json` |
| `--camera <名称>` | 写入档案的机型名（如 `"Nikon Z50"`、`"Nikon Zfc"`、`"Nikon Z5"`、`"Nikon Z6"`） |
| `--profile-id <id>` | 可选；默认从机型名末段推导（如 `Nikon Z50` → `z50`） |
| `--b03-yf4` / `--b04-yf4` | 可选；实际使用的探针 `.YF4`（不传则使用 `generate_probes.py` 标准参数） |
| `--base-profile <json>` | 可选；初始曲线档案（默认使用 `profiles/z30.json`） |
| `--max-iter <N>` | Stage 1 曲线反演迭代次数（默认 30） |
| `--quiet` | 关闭详细过程输出 |

标定完成后终端会输出类似报告，并写入档案的 `calibration_metrics` 字段：

```text
[Calibrate] Extracted 4930 Hald patches from STD/B03/B04 captures
[Calibrate] B03 before: mean=0.0493 p95=0.1445 max=0.2767
[Calibrate] B03 after : mean=0.0003 p95=0.0007 max=0.0465
[Calibrate] B04 before: mean=0.4056 p95=0.8327 max=2.8101
[Calibrate] B04 after : gain=1.1000 mean=0.0011 p95=0.0015 max=0.3571
[Calibrate] 270deg band: before mean=0.2660 after mean=0.0003 (n=321)
[Calibrate] Mapping check: new two-complement mean=0.0011 vs old inverse mean=1.5001
[OK] Saved body profile -> profiles/z50.json
```

算法分两步（纯 NumPy 数值优化，无 SciPy）：

1. **Stage 1（`STD` + `B03` → `b16_33` / `a6_33`）**：自动过滤 0/255 饱和裁剪块与极暗噪点，以 Z30 默认曲线为初值，用带单调/平滑正则的 Levenberg-Marquardt 优化 33 点 `b16_33`（锚定 0.0 和 1.0，严格单调递增）与 33 点 `a6_33`（正值、平滑），最小化 B03 预测 RGB 与实拍的 CIEDE2000 误差。
2. **Stage 2（`STD` + `B04` → `hsl_ef_gain`）**：在 `0.5..2.0` 范围 1D 搜索 `hsl_ef_gain`，同时用二补数 32 扇区新表与旧反码表对照验证，并单独统计 270° 青绿带误差。最终档案固定采用经 Z30 实机验证的二补数映射表。

---

## 四、在转换中使用机身档案

标定出的 `profiles/z50.json` 可直接传给统一入口或白盒/黑盒编译器：

```powershell
# 统一入口（auto 自动识别 Flexible Color .NP3 / 老 .NP3 / .cube）
python convert.py input_np3/Look.NP3 -o output_yf4/LUT01.YF4 --body-profile profiles/z50.json

# 黑盒 .cube 编译器
python z30_isp/compiler.py film.cube -o LUT02.YF4 --body-profile profiles/z50.json

# 白盒 Flexible Color 编译器
python whitebox/np3_to_yf4.py Look.NP3 -o LUT03.YF4 --body-profile profiles/z50.json
```

`--body-profile` 也可以直接写内置 id：`--body-profile z30`。不传时默认使用 `profiles/z30.json` 的 Z30 参数，保持完全向后兼容。

---

## 五、常见问题

- **提示找不到白色定位边框**：说明画面被裁切或边框过曝；请重新拍摄并保留完整白色边框，让白框完整进入画面。
- **有效色块太少**：三张图有过多高光溢出/死黑裁切；降低曝光或调整打光后重拍，确保色卡大部分色块 `min > 0` 且 `max < 255`。
- **B03/B04 拟合误差仍很大**：优先检查是否关闭了 ADL、固定了白平衡与曝光，以及拍摄时是否确实选中对应的 `Photo LUT` 槽位。
- **标定耗时**：纯 NumPy 下通常 10–20 秒完成，远低于 5 分钟；无需安装 SciPy。
