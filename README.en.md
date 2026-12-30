<div align="center">

# 🎨 Z30 Direct-ISP Converter

**Universal Nikon EXPEED 6 Offline 1 KiB Hardware Color Toolchain**

[![EXPEED 6](https://img.shields.io/badge/Nikon-EXPEED%206-F7C600?style=for-the-badge&logoColor=111111)](#supported-bodies--5-minute-calibration)
[![Output Size](https://img.shields.io/badge/.YF4%20Size-1%2C024%20Bytes-00B894?style=for-the-badge)](#three-core-capabilities)
[![Zero NX Studio](https://img.shields.io/badge/Flexible%20Color-Zero%20NX%20Studio-0984E3?style=for-the-badge)](#30-second-quick-start)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](#requirements)
[![PR #71 & #142](https://img.shields.io/badge/Upstream-PR%20%2371%20%26%20%23142%20Merged-6C5CE7?style=for-the-badge)](https://github.com/WonderLantern/wonder-lantern-z30)
[![License](https://img.shields.io/badge/License-WLCL%202.0%20Terms-E17055?style=for-the-badge)](LICENSE)

<p>
  <a href="README.md">简体中文</a> ·
  <b>English</b> ·
  <a href="calibrate/README.md">5-Min Calibration</a> ·
  <a href="whitebox/README.md">White-Box Docs</a> ·
  <a href="docs/ARCHITECTURE.md">EXPEED 6 Architecture</a> ·
  <a href="CHANGELOG.md">Changelog</a>
</p>

</div>

---

Compile **Nikon Flexible Color `.NP3`** presets, **legacy `.NP3`** files, or **arbitrary 3D `.cube` LUTs** into **1,024-byte** EXPEED 6 native Direct-ISP `.YF4` files. Once copied to your SD card, the camera's native ISP renders **live view, video, and stills** directly in silicon—**without leasing the 64 MiB 3D LUT memory pool** and keeping original NEF files 100% untouched.

> [!TIP]
> **Merged upstream**: Both the 1 KiB Direct-ISP format ([PR #71](https://github.com/WonderLantern/wonder-lantern-z30/pull/71)) and the EXPEED 6 32-sector `HS01` two's-complement fix ([PR #142](https://github.com/WonderLantern/wonder-lantern-z30/pull/142)) are merged into [WonderLantern/wonder-lantern-z30](https://github.com/WonderLantern/wonder-lantern-z30) `main`.

---

## ✨ Three Core Capabilities

| Engine | Supported Inputs | Needs NX Studio? | Highlights |
| :--- | :--- | :---: | :--- |
| 🟢 **White-Box Engine** (`whitebox/`) | Flexible Color `.NP3` (`0310 / 0x20`) | **No** | Pure Python/NumPy pipeline reverse-engineered from Nikon NX Studio's Flexible Color engine; 5-round `RG01+MP01+HS01` joint optimization (~5s per `.YF4`) |
| 🔵 **Black-Box Engine** (`z30_isp/`) | Any `.cube` / TIFF / legacy `.NP3` | No for `.cube`<br>Yes for legacy `.NP3` | 3D LUT or 4,930-patch Hald sampling + 4-stage (`CMAT + RG01 + HS01 + Y2C`) nonlinear optimization |
| 🟠 **5-Min Body Calibration** (`calibrate/`) | Z30 / Z50 / Zfc / Z5 / Z6 / Z7, etc. | **No** | Two 1 KiB hardware probes + 3 Hald captures -> `profiles/<camera>.json` in ~10s |

```mermaid
flowchart LR
    A["Input<br/>.NP3 / .cube"] --> B{"convert.py<br/>--engine auto"}
    B -->|"Flexible Color 0310"| C["🟢 White-Box Engine (NX Reverse-Engineered)<br/>whitebox/np3_to_yf4.py<br/>Zero NX Studio"]
    B -->|"Legacy .NP3"| D["🔵 Black-Box NX Engine<br/>z30_isp/compiler.py<br/>4,930-Patch Hald"]
    B -->|"3D .cube LUT"| E["🔵 Direct 3D LUT<br/>z30_isp/compiler.py"]
    P["🟠 Body Profile<br/>profiles/z30.json, etc."] -.->|"--body-profile"| C
    P -.->|"--body-profile"| D
    P -.->|"--body-profile"| E
    C --> F["⚡ 1,024 B .YF4<br/>CMAT → RG01 → HS01 → Y2C"]
    D --> F
    E --> F
    F --> G["📷 EXPEED 6 Native ISP<br/>Live View · Video · Stills"]

    style C fill:#e8f8f5,stroke:#00b894,color:#0b5345
    style D fill:#ebf5fb,stroke:#0984e3,color:#1b4f72
    style E fill:#ebf5fb,stroke:#0984e3,color:#1b4f72
    style P fill:#fef5e7,stroke:#e67e22,color:#7e5109
    style F fill:#f4ecf7,stroke:#6c5ce7,color:#4a235a
    style G fill:#fef9e7,stroke:#f1c40f,color:#7d6608
```

---

## 🚀 30-Second Quick Start

### Requirements

```powershell
pip install -r requirements.txt
```

> [!NOTE]
> Converting `.NP3` and `.cube` files requires **only `numpy`**. `Pillow` is only used by `calibrate/` when reading JPG/PNG/TIF Hald captures.

### Batch Folder Workflow

1. Drop `.NP3` files into `input_np3/` or `.cube` files into `input_cube/` (up to 16 files, ASCII filenames recommended).
2. Double-click **`run.bat`** or run:
   ```powershell
   python convert.py
   ```
3. Copy `LUT01.YF4`–`LUT16.YF4` from `output_yf4/` to `\Z30\LUT\` on your SD card.

### Single-File CLI

```powershell
# Auto-route (Flexible Color .NP3 -> White-Box, zero NX Studio)
python convert.py "Film.NP3" -o output_yf4/LUT01.YF4 --title "FilmLook"

# Compile any 3D .cube LUT
python convert.py "Kodak2383.cube" -o output_yf4/LUT02.YF4 --title "K2383"

# Target another calibrated EXPEED 6 body
python convert.py "Film.NP3" -o output_yf4/LUT03.YF4 --body-profile profiles/z50.json
```

> [!IMPORTANT]
> **In-camera requirements**: Install a recent WonderLantern build, set Picture Control to **Standard**, and turn **Active D-Lighting (ADL) Off**.

---

## 🛠️ CLI Quick Reference

| Flag | Description |
| :--- | :--- |
| `-o, --output <path>` | Output `.YF4` file or directory |
| `--engine auto\|whitebox\|nx` | `.NP3` engine selector (default `auto`: Flexible Color -> `whitebox`, legacy -> `nx`) |
| `--body-profile <path-or-id>` | EXPEED 6 body profile JSON or built-in ID (default `profiles/z30.json`) |
| `--start-slot <1..16>` | Starting `LUTxx.YF4` slot index (default `1`) |
| `--title <ASCII>` | Custom in-camera title (max 31 ASCII chars) |
| `--save-cube` | Also export intermediate $33^3$ `.cube` when compiling `.NP3` / `.TIF` |
| `--manual-nx` / `--keep-tif` | Force manual NX Studio export / retain intermediate 16-bit TIFFs |

---

## 📷 Supported Bodies & 5-Minute Calibration

Verified Nikon Z30 defaults ship in **[profiles/z30.json](profiles/z30.json)**. To add support for **Z50 / Zfc / Z5 / Z6 / Z6 II / Z7 / Z7 II** or any other EXPEED 6 camera:

```powershell
# 1. Generate the two 1,024-byte calibration probes (B03.YF4 & B04.YF4)
python calibrate/generate_probes.py --out-dir probes

# 2. Capture STD / B03 / B04 Hald frames (Standard PC, fixed WB/exposure, ADL Off) and fit
python calibrate/calibrate_body.py --std STD.JPG --b03 B03.JPG --b04 B04.JPG ^
  --out profiles/z50.json --camera "Nikon Z50"
```

Real Nikon Z30 3-shot hardware verification (4,913 Hald patches, pure NumPy, **8.3s**):

| Probe | Metric | Measured Result | Role |
| :--- | :--- | :---: | :--- |
| **`B03.YF4`** (`CAL_CMAT_GAMMA`) | Mean / P95 $\Delta E_{2000}$ | **`0.85` / `2.32`** | Recovers body `B16_33` / `A6_33` curves |
| **`B04.YF4`** (`CAL_HS01_Y2C`) | Mean / P95 $\Delta E_{2000}$ | **`0.67` / `1.62`** | Jointly fits `hsl_ef_gain` & `Y2C` response |
| **270° Cyan-Green Band** (`n=262`) | Mean $\Delta E_{2000}$ | **`0.56`** | New two's-complement `0.67` vs legacy `1.72` |

👉 Full shooting checklist and troubleshooting: **[calibrate/README.md](calibrate/README.md)**.

---

## 🖼️ Real Z30 Hardware Comparison

Same RAW (`DSC_8343.NEF`, zero-shift in-camera NEF processing): **Z30 1 KiB Direct-ISP JPEG** (left) vs **NX Studio 16-bit reference** (right).

![Z30 1 KiB Direct-ISP vs NX Studio](docs/images/z30-direct-isp-vs-nx-studio.jpg)

| Benchmark | Presets | Camera Mean $\Delta E_{2000}$ | Median | RGB MAE | Notes |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **4 Diverse Styles** | 4 | **`3.24`** | **`2.95`** | `0.0228` | Offline prediction `3.14`; near single-pixel limit |
| **5 Unseen Blind Test** | 5 | **`2.32`** | **`2.14`** | `0.0164` | 3 of 5 under `2.0`, best `1.54` (`clrportrait`) |

See **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)** for full per-preset tables, silicon math, and `.YF4` binary layout.

---

## 🤝 Credits & License

- **[WonderLantern/wonder-lantern-z30](https://github.com/WonderLantern/wonder-lantern-z30)**: EXPEED 6 MIPU research, `.YF4` slot framework, and upstream firmware.
- **[JKWTCN/z7ii-extensions](https://github.com/JKWTCN/z7ii-extensions)**: Discovery of `param+0x64` (65/129-point RGB curves) and Flexible Color adaptation.
- **[NumPy](https://github.com/numpy/numpy)** (BSD-3-Clause) and **[Pillow](https://python-pillow.org/)**.

> [!IMPORTANT]
> This entire repository (`convert.py`, `z30_isp/`, `whitebox/`, `calibrate/`, `profiles/`, and original docs/plates) is licensed under the **[Z30 Direct-ISP Community License 2.0 (WLCL 2.0 Terms, Chinese controls)](LICENSE)**:
> - **Free Distribution Only (Commercial Photography Allowed)**: Software, modified versions/ports, and redistributed pre-compiled `.YF4`/LUT packs must be distributed free of charge with no paywalls or paid conversion gates. Photographers and filmmakers may freely use generated camera profiles for personal or commercial shoots without crediting the resulting photos/videos.
> - **Corresponding Source Required**: Any publicly distributed modified version, language port, or bundled app/package must provide matching source code under this license from the start of distribution (binaries alone or outdated branches do not comply).
> - **Prominent Attribution & No Misrepresentation**: Project homepages, README tops, release/download pages, and promotions (posts, videos, group notices) must prominently credit `Miku-Z/z30-direct-isp-tool`, state unofficial status, and distinguish inherited upstream work from independent additions.
>
> > **Attribution Example**: Based on [z30-direct-isp-tool](https://github.com/Miku-Z/z30-direct-isp-tool). This is not an official release by the original author.
>
> Prior grants under MIT / MIT-NC for earlier commits remain intact. Independent open-source project, unaffiliated with Nikon Corporation.
