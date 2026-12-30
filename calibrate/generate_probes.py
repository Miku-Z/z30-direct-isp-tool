# SPDX-License-Identifier: LicenseRef-Z30-Direct-ISP-Community-2.0
# Copyright (c) 2026 Miku-Z (Mikuder) — Z30 Direct-ISP Community License 2.0 (see LICENSE)
"""Generate the two 1,024-byte Direct-ISP hardware calibration probe .YF4 files.

B03.YF4 (CAL_CMAT_GAMMA): CMAT + linear RGB65 identity probe used to recover the
body's downstream (B16, A6) response curves from STD + B03 Hald captures.
B04.YF4 (CAL_HS01_Y2C): identity CMAT + orthogonal 32-sector HS01 + Y2C ramp probe
used to recover hsl_ef_gain and verify the 32-sector two's-complement hue mapping.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import struct
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import z30_isp.compiler as ic  # noqa: E402


def _linear_ramp(n: int, max_val: int = 4095) -> list[int]:
    return [int(round(i * max_val / (n - 1))) for i in range(n)]


LINEAR_TONE_17 = _linear_ramp(17, 4095)
LINEAR_RGB65 = _linear_ramp(65, 4095)


def b03_probe_spec() -> dict:
    """Verified Z30 B03 probe: CMAT [870,154,0,102,820,102,0,154,870], linear RGB65."""
    return {
        "title": "CAL_CMAT_GAMMA",
        "mipu": {
            "flags": ic.MIPU_FLAG_VALID | ic.MIPU_FLAG_DIRECT_ISP | ic.MIPU_FLAG_RGB65,
            "cmat": [870, 154, 0, 102, 820, 102, 0, 154, 870],
            "tone_r": list(LINEAR_TONE_17),
            "tone_g": list(LINEAR_TONE_17),
            "tone_b": list(LINEAR_TONE_17),
            "y2c": [1024, 1024, 1024, 1024, 1024],
        },
        "hs01": {
            "flags": ic.HSL_FLAG_VALID,
            "sectors": [(256, 0, 0, 0)] * ic.HSL_SECTORS,
        },
        "rg01": {
            "flags": ic.RGB65_FLAG_VALID,
            "rgb_r": list(LINEAR_RGB65),
            "rgb_g": list(LINEAR_RGB65),
            "rgb_b": list(LINEAR_RGB65),
        },
    }


def b04_hs01_sectors() -> list[tuple[int, int, int, int]]:
    sectors = []
    for k in range(ic.HSL_SECTORS):
        a = int(round(256 + 48 * math.cos(2.0 * math.pi * k / 32.0)))
        b = int(round(48 * math.sin(2.0 * math.pi * k / 32.0)))
        e = int(round(128 * math.cos(4.0 * math.pi * k / 32.0)))
        f = int(round(128 * math.sin(4.0 * math.pi * k / 32.0)))
        sectors.append((a, b, e, f))
    return sectors


def b04_probe_spec() -> dict:
    """Verified Z30 B04 probe: identity CMAT, Y2C ramp, orthogonal 32-sector HS01."""
    return {
        "title": "CAL_HS01_Y2C",
        "mipu": {
            "flags": ic.MIPU_FLAG_VALID | ic.MIPU_FLAG_DIRECT_ISP | ic.MIPU_FLAG_RGB65,
            "cmat": [1024, 0, 0, 0, 1024, 0, 0, 0, 1024],
            "tone_r": list(LINEAR_TONE_17),
            "tone_g": list(LINEAR_TONE_17),
            "tone_b": list(LINEAR_TONE_17),
            "y2c": [819, 922, 1024, 1126, 1229],
        },
        "hs01": {
            "flags": ic.HSL_FLAG_VALID,
            "sectors": b04_hs01_sectors(),
        },
        "rg01": {
            "flags": ic.RGB65_FLAG_VALID,
            "rgb_r": list(LINEAR_RGB65),
            "rgb_g": list(LINEAR_RGB65),
            "rgb_b": list(LINEAR_RGB65),
        },
    }


def pack_yf4_bytes(spec: dict) -> bytes:
    mipu_blob = ic.pack_mipu_block(spec["mipu"])
    hs01_blob = ic.pack_hs01_block(spec["hs01"])
    rg01_blob = ic.pack_rg01_block(spec["rg01"])
    digest = hashlib.sha256(mipu_blob + hs01_blob + rg01_blob).digest()
    label = str(spec.get("title", "CAL_PROBE")).encode("ascii", "replace")[:32].ljust(32, b"\0")
    buf = bytearray(ic.RGB65_FILE_BYTES)
    struct.pack_into("<4I", buf, 0, ic.YF4_MAGIC, 1, ic.YF4_HEADER_BYTES, 0)
    buf[16:48] = digest
    buf[48:80] = label
    buf[ic.MIPU_BLOCK_OFFSET:ic.MIPU_BLOCK_OFFSET + ic.MIPU_BLOCK_BYTES] = mipu_blob
    buf[ic.HSL_BLOCK_OFFSET:ic.HSL_BLOCK_OFFSET + ic.HSL_BLOCK_BYTES] = hs01_blob
    buf[ic.YF4_HEADER_BYTES:ic.YF4_HEADER_BYTES + ic.RGB65_BLOCK_BYTES] = rg01_blob
    return bytes(buf)


def generate_probes(out_dir: str | Path) -> dict:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths = {}
    for key, spec in (("b03", b03_probe_spec()), ("b04", b04_probe_spec())):
        path = out / ("B03.YF4" if key == "b03" else "B04.YF4")
        path.write_bytes(pack_yf4_bytes(spec))
        paths[key] = path
    return paths


def parse_probe_yf4(path: str | Path) -> dict:
    """Parse a 1,024-byte Direct-ISP .YF4 probe back into raw MP01/HS01/RG01 dicts."""
    p = Path(path)
    raw = p.read_bytes()
    if len(raw) < ic.RGB65_FILE_BYTES:
        raise ValueError(f"{p.name}: expected at least {ic.RGB65_FILE_BYTES} bytes, got {len(raw)}")
    magic, version, header_bytes, reserved = struct.unpack_from("<4I", raw, 0)
    if magic != ic.YF4_MAGIC:
        raise ValueError(f"{p.name}: bad YF4 magic 0x{magic:08X}")
    label = raw[48:80].split(b"\0", 1)[0].decode("ascii", "replace")

    o_mp = ic.MIPU_BLOCK_OFFSET
    mp_magic, mp_flags = struct.unpack_from("<2I", raw, o_mp)
    if mp_magic != ic.MIPU_MAGIC:
        raise ValueError(f"{p.name}: missing MP01 block")
    cmat = list(struct.unpack_from("<9h", raw, o_mp + 8))
    tone_r = list(struct.unpack_from("<17H", raw, o_mp + 28))
    tone_g = list(struct.unpack_from("<17H", raw, o_mp + 62))
    tone_b = list(struct.unpack_from("<17H", raw, o_mp + 96))
    y2c = list(struct.unpack_from("<5H", raw, o_mp + 130))
    mipu = dict(flags=mp_flags, cmat=cmat, tone_r=tone_r, tone_g=tone_g, tone_b=tone_b, y2c=y2c)

    o_hs = ic.HSL_BLOCK_OFFSET
    hs_magic, hs_flags = struct.unpack_from("<2I", raw, o_hs)
    if hs_magic == ic.HSL_MAGIC:
        sv = struct.unpack_from("<128h", raw, o_hs + 8)
        sectors = [tuple(int(v) for v in sv[i * 4:(i + 1) * 4]) for i in range(ic.HSL_SECTORS)]
    else:
        hs_flags = 0
        sectors = [(256, 0, 0, 0)] * ic.HSL_SECTORS
    hs01 = dict(flags=hs_flags, sectors=sectors)

    o_rg = ic.YF4_HEADER_BYTES
    rg_magic, rg_flags = struct.unpack_from("<2I", raw, o_rg)
    if rg_magic == ic.RGB65_MAGIC:
        curves = [list(struct.unpack_from("<65H", raw, o_rg + 8 + ch * 130)) for ch in range(3)]
    else:
        rg_flags = 0
        curves = [list(LINEAR_RGB65) for _ in range(3)]
    rg01 = dict(flags=rg_flags, rgb_r=curves[0], rgb_g=curves[1], rgb_b=curves[2])
    return {"title": label, "path": str(p), "mipu": mipu, "hs01": hs01, "rg01": rg01}


def probe_forward_params(parsed: dict) -> dict:
    """Convert a parsed probe dict into float arrays used by the calibration forward model."""
    import numpy as np

    mp = parsed["mipu"]
    cm = mp["cmat"]
    cmat6 = [cm[1] / 1024.0, cm[2] / 1024.0, cm[3] / 1024.0,
             cm[5] / 1024.0, cm[6] / 1024.0, cm[7] / 1024.0]
    y2c5 = [v / 1024.0 for v in mp["y2c"]]
    rg = parsed["rg01"]
    if int(rg.get("flags", 0)) & ic.RGB65_FLAG_VALID:
        curve65 = np.asarray([rg["rgb_r"], rg["rgb_g"], rg["rgb_b"]], dtype=np.float64) / 4095.0
        curve65 = np.clip(curve65, 0.0, 1.0)
        for ch in range(3):
            curve65[ch] = np.maximum.accumulate(curve65[ch])
    else:
        u17 = np.linspace(0.0, 1.0, 17)
        u65 = np.linspace(0.0, 1.0, 65)
        curve65 = np.asarray([
            np.interp(u65, u17, np.asarray(mp["tone_r"], dtype=np.float64) / 4096.0),
            np.interp(u65, u17, np.asarray(mp["tone_g"], dtype=np.float64) / 4096.0),
            np.interp(u65, u17, np.asarray(mp["tone_b"], dtype=np.float64) / 4096.0),
        ], dtype=np.float64)
        curve65 = np.clip(curve65, 0.0, 1.0)
    hs = parsed["hs01"]
    if int(hs.get("flags", 0)) & ic.HSL_FLAG_VALID:
        sectors = np.asarray(hs["sectors"], dtype=np.float64)
    else:
        sectors = None
    return dict(cmat6=cmat6, curve65=curve65, y2c5=y2c5, sectors=sectors)


def load_probe_params(path: str | Path | None, kind: str) -> dict:
    if path is not None:
        return probe_forward_params(parse_probe_yf4(path))
    spec = b03_probe_spec() if kind == "b03" else b04_probe_spec()
    return probe_forward_params(spec)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Generate B03.YF4 and B04.YF4 Direct-ISP calibration probes")
    ap.add_argument("--out-dir", default="probes", help="Output directory for B03.YF4 / B04.YF4 (default: probes)")
    args = ap.parse_args(argv)
    paths = generate_probes(args.out_dir)
    for key in ("b03", "b04"):
        p = paths[key]
        spec = b03_probe_spec() if key == "b03" else b04_probe_spec()
        print(f"[OK] {p} ({p.stat().st_size} B, title={spec['title']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
