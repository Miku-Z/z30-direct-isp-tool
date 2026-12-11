# Z30 Direct-ISP Converter

独立电脑端转换工具：把 **尼康云创 `.NP3`（Flexible Color）** 或任意 **3D `.cube` LUT** 编译为 **1,024 字节（1 KiB）Nikon Z30 EXPEED 6 纯硬件 Direct-ISP `.YF4`**（`param+0x64` 65/129 点 RGB 曲线 + 32 扇区 `HS01` + `CMAT` + `Y2C_GAIN`）。

- **与原项目完全解耦**：零 `wonder-lantern-z30` 代码依赖，仅需 `numpy`；
- **实机验证精度**：同帧实拍对尼康官方 NX Studio 达 **CIE ΔE2000 中位数 2.00 / 均值 2.45**；
- **批量免手动切换**：自动生成 0 MB NTFS 硬链接色卡 + `.nksc` 侧车文件，在 NX Studio 里 `Ctrl+A` → `Ctrl+E` 一次性批量导出多套云创。

## 目录结构

```text
z30-direct-isp-tool/
├── convert.py                  # 主命令行工具（支持 .NP3 批量预绑 / .TIF / .cube）
├── convert.bat                 # Windows 一键拖放入口
├── isp_compiler.py             # 独立 EXPEED 6 Direct-ISP RGB65 编译器核心
├── requirements.txt            # 仅依赖 numpy
└── assets/
    ├── Z30_HaldMaster_v2.NEF   # 零削顶 4,930 色块 Z30 标准母色卡
    ├── z30_std_v2_base.npz     # 已缓存的 4,930 色块 Z30 Standard 基准表（146 KB）
    └── z30_hald_v2_template.nksc # NX Studio 侧车模板
```

## 快速使用

### 1. 批量转换尼康云创 `.NP3`（最多一次 16 套）
1. 把多个 `.NP3` 文件放进一个文件夹（建议使用英文/拼音文件名）；
2. 将该文件夹拖到 `convert.bat`（或运行 `python convert.py <np3文件夹>`）→ 自动生成 `NX_Batch_Job/`；
3. 在 **NX Studio** 打开 `NX_Batch_Job/` → `Ctrl+A` 全选 → `Ctrl+E` 导出（**TIFF 16 位、不勾选 LZW 压缩、保存到原文件夹**）；
4. 将 `NX_Batch_Job/` 再次拖到 `convert.bat` → 在 `Z30_1KB_ISP_OUT/` 生成 `LUT01.YF4 ~ LUT16.YF4`（每个 `1,024 B`），复制进 SD 卡 `\Z30\LUT\` 即可。

### 2. 直接转换任意 `.cube` 3D LUT
```bash
python convert.py my_look.cube -o LUT01.YF4 --title "MyLook"
```
或直接把 `.cube` 拖到 `convert.bat` 上。
