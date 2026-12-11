# Z30 Direct-ISP Converter

将 **尼康云创（Nikon Imaging Cloud）灵活色彩 `.NP3`** 或任意 **3D `.cube` LUT**，离线编译为 **1,024 字节（1 KiB）Nikon Z30（EXPEED 6, C 1.20）纯硬件直出 `.YF4`** 文件的独立电脑端工具。

> 配合支持 `param+0x64`（`RG01`）Direct-ISP 补丁的 WonderLantern Z30 固件，在 EXPEED 6 原厂 ISP 管线上以 **零 64 MiB 内存池占用、零 CPU 像素循环、零连拍延迟** 实现 **取景器 = 视频 = 照片 = RAW 预览** 完全一致的云创色彩直出。

---

## 核心特性与实机实测表现

- **65,536× 体积压缩**：每个滤镜仅 **1,024 字节**（传统 64 MiB 3D LUT 体积的 `1 / 65536`）；
- **4 级 EXPEED 6 ISP 硬件全开**：
  - `CMAT`（`+0x54`）：3×3 线性色彩矩阵
  - `RGB65/129`（`+0x64`）：取景 65 点 / 拍照 129 点 12-bit 独立 RGB 曲线
  - `HS01`（`+0x68`）：32 扇区 YCbCr 色相 / 饱和度 / 明度矩阵
  - `Y2C_GAIN`（`+0x78`）：5 锚点亮度相关色度增益曲线
- **精确建模原厂下游管线**：内置实测 Z30 C 1.20 `Standard` ROM 下游 `B16_0` 亮度 S 曲线与 `A6_0` 色度放大表，配备独立 33 点灰阶轴保真锁，杜绝暗部泛绿与高光偏暗；
- **零手动切滤镜的批量 `.NP3` 工作流**：通过 0 MB NTFS 硬链接 + 字节级对齐的 NX Studio `.nksc` 侧车文件，一次 `Ctrl+A` → `Ctrl+E` 批量导出最多 16 套云创；
- **极简依赖**：与原固件仓库完全解耦，仅依赖 `numpy`。

### 真机同帧零位移实测（Nikon Z30 C 1.20 vs 官方 NX Studio）

测试配方：`Hidamari_Haruka.NP3`（同一次快门 `DSC_8305.NEF` 机内 1 KiB 硬件直出 vs NX Studio 官方原版导出）：

| 亮度区间 | 像素占比 | CIE ΔE2000 均值 | CIE ΔE2000 中位数 | 彩度比 `C_ratio` |
| :--- | :---: | :---: | :---: | :---: |
| **全图所有像素（含边缘纹理）** | 100% | **2.45** | **2.00** | `MAE = 0.0116`（< 3 灰阶） |
| 极暗部 `0.00 - 0.15` | 15.2% | 4.71 | 4.39 | 0.958 |
| 暗中灰 `0.15 - 0.35` | 41.0% | **2.37** | **2.01** | 1.105 |
| 中间调 `0.35 - 0.65` | 42.2% | **1.97** | **1.82** | 1.074 |
| 亮中灰 `0.65 - 0.85` | 1.5% | **1.41** | **1.29** | 1.004 |
| 高光 `0.85 - 1.00` | 0.1% | **1.98** | **1.99** | 0.843 |

---

## 工作原理

```mermaid
flowchart LR
    A["多个 .NP3 云创配方"] -->|"第 1 次拖入 convert.bat"| B["NX_Batch_Job/<br/>0-MB 硬链接 .NEF + .nksc 侧车"]
    B -->|"NX Studio<br/>Ctrl+A -> Ctrl+E 批量导出一次"| C["4,930 色块 16-bit TIFF"]
    C -->|"第 2 次拖入 convert.bat"| D["对比预存 Standard 基准表<br/>(z30_std_v2_base.npz)"]
    D --> E["25³ 平滑 3D LUT 重建<br/>+ 33 节点 RGB65/HS01 联合优化"]
    F["任意第三方 .cube LUT"] -->|"直接拖入 convert.bat"| E
    E --> G["1,024 B LUT01..16.YF4<br/>拷入 SD:\\Z30\\LUT\\"]
```

---

## 目录结构

```text
z30-direct-isp-tool/
├── convert.py                    # 主命令行工具（.NP3 批量预绑 / .TIF / .cube）
├── convert.bat                   # Windows 一键拖放脚本
├── isp_compiler.py               # 独立 EXPEED 6 Direct-ISP RGB65 编译器核心
├── requirements.txt              # 仅需 numpy>=1.24
├── README.md
└── assets/
    ├── Z30_HaldMaster_v2.NEF     # 零削顶 4,930 色块 Z30 标准母色卡（36.6 MB）
    ├── z30_std_v2_base.npz       # 已缓存的 4,930 色块 Z30 Standard 基准库（146 KB）
    └── z30_hald_v2_template.nksc # NX Studio 侧车模板
```

---

## 快速开始

### 环境要求
- Python 3.10+ 与 `numpy`（执行 `pip install -r requirements.txt`）
- 转换 `.NP3` 时需安装官方免费软件 **Nikon NX Studio**（转换 `.cube` 则无需 NX Studio）
- 相机端已刷入支持 `RGB65`（`param+0x64`）Direct-ISP 的 WonderLantern Z30 `WL.PATCH`，相机优化校准保持 **`标准 [SD]`**、动态 D-Lighting 关闭。

---

### 场景 A：批量转换尼康云创 `.NP3`（推荐，一次最多 16 套）

1. **准备 `.NP3` 文件夹**
   新建一个文件夹（例如 `my_np3`），放入你想转换的 `.NP3` 文件。建议文件名使用**英文或拼音**（例如 `AirGreen.NP3`、`KodakGold.NP3`），该名称会自动写入 `.YF4` 头部并在相机菜单显示。
2. **第一次拖放（0.1 秒自动挂好全部滤镜）**
   将 `my_np3` 文件夹直接拖到 `convert.bat`（或桌面快捷方式）上。程序会在里面瞬间生成 **`NX_Batch_Job`** 文件夹，内部通过 0 MB NTFS 硬链接自动为每个 `.NP3` 绑定母色卡和 `.nksc` 侧车（**无需在 NX Studio 里手动导入或逐个切换 `.NP3`**）。
3. **在 NX Studio 批量导出一次**
   - 打开 **NX Studio**，进入 `my_np3\NX_Batch_Job`（此时每张色卡缩略图已自动套好各自滤镜，**不要修改任何参数**）；
   - 按 **`Ctrl + A`** 全选 → 按 **`Ctrl + E`** 导出，确认以下设置：
     - **文件格式**：`TIFF (16 位)`
     - **LZW 压缩**：**不勾选**（无压缩）
     - **保存位置**：`与原文件相同的文件夹`（即导回 `NX_Batch_Job`）
     - **调整图像大小**：**不勾选**
   - 点击 **导出**，等待全部色卡导出完成。
4. **第二次拖放（自动编出 1 KB 卡包）**
   将导出完成的 **`NX_Batch_Job`** 文件夹再次拖到 `convert.bat` 上。每张约 12 秒，窗口会实时打印 3D LUT 留出验证 `ΔE2000` 与 1 KiB 硬件拟合 `ΔE2000`，最终在 `NX_Batch_Job\Z30_1KB_ISP_OUT\` 生成：
   ```text
   LUT01.YF4  (1,024 B)
   LUT02.YF4  (1,024 B)
   ...
   ```
5. **拷入 SD 卡即用**
   将生成的 `LUT01.YF4 ~ LUT16.YF4` 复制到相机 SD 卡的 **`\Z30\LUT\`** 目录即可（无需重刷固件）。

---

### 场景 B：直接转换任意第三方 `.cube` 3D LUT

将单个 `.cube` 文件或装有多个 `.cube` 的文件夹直接拖到 `convert.bat` 上，约 2.5 秒/个直出 1 KiB `.YF4`（无需打开 NX Studio）。

---

## 命令行参考（`convert.py`）

```powershell
# 1. 为一批 .NP3 生成 NX Studio 批量导出任务
python convert.py path\to\my_np3

# 2. 将导出的 TIFF 文件夹编译为指定起始槽位，并同时保留 33^3 .cube 备份
python convert.py path\to\my_np3\NX_Batch_Job --slots --start-slot 5 --save-cube

# 3. 单个 .cube 编译为 1 KiB .YF4 并自定义机内标题
python convert.py film.cube -o E:\Z30\LUT\LUT02.YF4 --title "FujiClassic"

# 4. 单个 NX Studio 导出的 TIFF 编译为 1 KiB .YF4
python convert.py AirGreen_.TIF -o LUT03.YF4 --title "AirGreen"
```

### 常用参数

| 参数 | 说明 |
| :--- | :--- |
| `-o, --output <路径>` | 单文件时指定输出 `.YF4` 路径；批量时指定输出目录 |
| `--slots` | 自动按 `LUT01.YF4 .. LUT16.YF4` 命名，方便直接拷入 SD 卡 |
| `--start-slot <1..16>` | 配合 `--slots` 指定起始槽位号（默认 `1`） |
| `--title <ASCII>` | 单文件模式下自定义机内 HUD/菜单显示的英文名称（≤31 字符） |
| `--title-prefix <前缀>` | 批量模式下给所有机内名称统一加前缀（例如 `ISP_`） |
| `--save-cube` | 编译 `.TIF` 时同时保存一份中间 33³ `.cube`（可供剪映/达芬奇/PS 使用） |
| `--hald-nef <路径>` | 自定义母色卡 `Z30_HaldMaster_v2.NEF` 路径（默认 `assets/`） |
| `--base-tif <路径>` | 用新的标准导出图刷新 `assets/z30_std_v2_base.npz` 基准缓存 |

---

## 常见问题（FAQ）

- **Q：为什么转换 `.NP3` 还要经过一次 NX Studio？**
  尼康灵活色彩 `.NP3` 中的 8 色混色（Color Blender）与三段调色算法为尼康闭源实现，内置在 NX Studio 引擎（`Rome2.dll`）内。用母色卡经 NX Studio 批量渲染一次，既免去了手动逐个切换滤镜，又能拿到与官方 1:1 一致的色彩真值（真机实测 `ΔE = 2.00`）。
- **Q：提示 `compressed TIFF not supported` 怎么办？**
  在 NX Studio 导出窗口取消勾选 **LZW 压缩**，并选择 **TIFF (16 位)** 重新导出即可。
- **Q：提示 `Could not locate Z30_HaldMaster_v2 white alignment frame` 怎么办？**
  请确认导出的是 `Z30_HaldMaster_v2.NEF` 且在 NX Studio 中未做裁剪、旋转或缩放。
- **Q：相机里应该设什么优化校准？**
  工具的硬件模型针对 Z30 默认 **`标准 [SD]`** 优化校准标定，机内使用 1 KiB Direct-ISP 时请保持优化校准为 **`标准 [SD]`**、动态 D-Lighting 设为 **关闭**。
- **Q：换台电脑使用需要带哪些文件？**
  带走整个 `z30-direct-isp-tool` 目录（注意包含 `assets/Z30_HaldMaster_v2.NEF`），新电脑安装 `numpy` 后即可直接运行。
