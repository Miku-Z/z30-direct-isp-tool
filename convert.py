"""Z30 Direct-ISP Converter — Standalone PC tool for Nikon Z30 (EXPEED 6, C 1.20).

Converts Nikon Imaging Cloud .NP3 recipes (via 1-click NX Studio batch export) or any 3D .cube LUT
into 1,024-byte hardware Direct-ISP .YF4 files (param+0x64 65/129-pt RGB + 32-sector HS01 + CMAT + Y2C).

Workflow:
  [Mode 1: Batch .NP3 Recipes (zero manual filter switching in NX Studio)]
    1. Drag/pass any number of .NP3 files (or an .NP3 folder):
         python convert.py path/to/np3_folder
       -> Generates NX_Batch_Job/ with 0-MB NTFS hardlinked .NEFs + pre-injected NKSC_PARAM/*.nksc.
    2. Open NX_Batch_Job/ in Nikon NX Studio -> Ctrl+A -> Ctrl+E (16-bit uncompressed TIFF, same folder).
    3. Drag/pass NX_Batch_Job/ back to convert.py:
         python convert.py path/to/NX_Batch_Job --slots
       -> Compiles all exported TIFFs into Z30_1KB_ISP_OUT/LUT01.YF4 .. LUT16.YF4 (1,024 B each).

  [Mode 2: Direct .cube 3D LUTs]
    python convert.py my_look.cube -o LUT01.YF4 --title "MyLook"
"""
import argparse
import base64
import hashlib
import os
import re
import shutil
import struct
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if (ROOT / '.pydeps').is_dir():
    sys.path.insert(0, str(ROOT / '.pydeps'))

import numpy as np
import isp_compiler as ic

ASSETS = ROOT / 'assets'
DEFAULT_BASE_NPZ = ASSETS / 'z30_std_v2_base.npz'
DEFAULT_NKSC_TPL = ASSETS / 'z30_hald_v2_template.nksc'
DEFAULT_HALD_NEF = ASSETS / 'Z30_HaldMaster_v2.NEF'
COLS, ROWS = 85, 58


def sanitize_title(stem: str, prefix: str = '') -> str:
    """Clean filename stem into a readable ASCII Z30 HUD title (<= 31 chars)."""
    clean = re.sub(r'_+$', '', stem)
    clean = re.sub(r'^\d{2}_(?=.)', '', clean)
    clean = re.sub(r'[^A-Za-z0-9_\-\. ]+', '', clean).strip()
    if not clean:
        clean = 'DirectISP'
    if prefix:
        clean = f'{prefix}{clean}'
    return clean[:31]


def inject_np3_into_nksc(template_xml: str, np3_bytes: bytes) -> str:
    """Inject raw .NP3 bytes into an NX Studio .nksc sidecar template (byte-exact Nikon format)."""
    if len(np3_bytes) < 24 or np3_bytes[:3] not in (b'NCP', b'NP3'):
        raise ValueError('Not a valid Nikon .NP3 / NCP Picture Control file')
    b64_raw = base64.b64encode(np3_bytes).decode('ascii')
    lines = [b64_raw[i:i + 60] for i in range(0, len(b64_raw), 60)]
    unescaped_size = sum(len(line) + 1 for line in lines)
    escaped_b64 = ''.join(line + '&#xA;' for line in lines)

    out, n1 = re.subn(
        r'&lt;ExportData&gt;.*?&lt;/ExportData&gt;&lt;ExportDataSize&gt;\d+&lt;/ExportDataSize&gt;',
        f'&lt;ExportData&gt;{escaped_b64}&lt;/ExportData&gt;&lt;ExportDataSize&gt;{unescaped_size}&lt;/ExportDataSize&gt;',
        template_xml,
        count=1,
        flags=re.S,
    )
    out, n2 = re.subn(
        r'&lt;CustomData&gt;.*?&lt;/CustomData&gt;&lt;CustomDataSize&gt;\d+&lt;/CustomDataSize&gt;',
        f'&lt;CustomData&gt;{escaped_b64}&lt;/CustomData&gt;&lt;CustomDataSize&gt;{unescaped_size}&lt;/CustomDataSize&gt;',
        out,
        count=1,
        flags=re.S,
    )
    if n1 != 1 or n2 != 1:
        raise ValueError('Invalid .nksc template: missing ExportData/CustomData blocks')
    return out


def prepare_np3_batch_job(np3_files: list[Path], job_dir: Path, hald_nef: Path, nksc_tpl: Path):
    """Create a 1-click NX Studio batch export folder for N .NP3 files using 0-MB NTFS hardlinks."""
    if not hald_nef.is_file():
        raise FileNotFoundError(f'Missing master Hald NEF at {hald_nef} (pass --hald-nef <path>)')
    if not nksc_tpl.is_file():
        raise FileNotFoundError(f'Missing .nksc template at {nksc_tpl}')

    tpl_xml = nksc_tpl.read_text(encoding='utf-8')
    nksc_dir = job_dir / 'NKSC_PARAM'
    nksc_dir.mkdir(parents=True, exist_ok=True)

    linked, copied = 0, 0
    for idx, np3_path in enumerate(np3_files, 1):
        np3_bytes = np3_path.read_bytes()
        safe_stem = sanitize_title(np3_path.stem).replace(' ', '_')
        nef_name = f'{idx:02d}_{safe_stem}.NEF'
        dst_nef = job_dir / nef_name
        if dst_nef.exists():
            dst_nef.unlink()
        try:
            os.link(hald_nef, dst_nef)
            linked += 1
        except OSError:
            shutil.copy2(hald_nef, dst_nef)
            copied += 1

        nksc_xml = inject_np3_into_nksc(tpl_xml, np3_bytes)
        (nksc_dir / f'{nef_name}.nksc').write_text(nksc_xml, encoding='utf-8')
        print(f'  [{idx:02d}] Bound {np3_path.name} -> {nef_name} + NKSC_PARAM\\{nef_name}.nksc')

    mode_msg = f'{linked} 0-MB NTFS hardlinks' if copied == 0 else f'{linked} hardlinks, {copied} copies'
    print(f'\n[Batch Ready] Prepared {len(np3_files)} .NP3 recipes in: {job_dir} ({mode_msg})')
    print('Next step (ONLY ONCE for all files!):')
    print(f'  1. Open {job_dir} in Nikon NX Studio')
    print('  2. Press Ctrl+A (Select All) -> Ctrl+E (Export) -> 16-bit uncompressed TIFF into the SAME folder')
    print('  3. Drag that folder back onto convert.bat to compile all LUT01..LUT16.YF4!')


def read_tiff_rgb(path: Path) -> np.ndarray:
    """Read uncompressed 8-bit or 16-bit RGB TIFF into float64 [0, 1] (H, W, 3)."""
    data = path.read_bytes()
    if data[:2] == b'II':
        endian = '<'
    elif data[:2] == b'MM':
        endian = '>'
    else:
        raise ValueError(f'{path.name}: not a valid TIFF file')
    magic, ifd_off = struct.unpack_from(endian + 'HI', data, 2)
    if magic != 42:
        raise ValueError(f'{path.name}: unsupported TIFF magic {magic}')
    cnt = struct.unpack_from(endian + 'H', data, ifd_off)[0]
    tags = {}
    ts = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 7: 1}
    for i in range(cnt):
        e = ifd_off + 2 + i * 12
        t, ty, n, vo = struct.unpack_from(endian + 'HHII', data, e)
        tot = ts.get(ty, 1) * n
        raw = data[e + 8:e + 12] if tot <= 4 else data[vo:vo + tot]
        if ty == 3:
            val = list(struct.unpack_from(endian + f'{n}H', raw, 0))
        elif ty == 4:
            val = list(struct.unpack_from(endian + f'{n}I', raw, 0))
        else:
            val = raw
        tags[t] = val
    comp = tags.get(0x0103, [1])[0]
    if comp != 1:
        raise ValueError(f'{path.name}: compressed TIFF (comp={comp}) not supported; export uncompressed 16-bit TIFF')
    w, h = tags[0x0100][0], tags[0x0101][0]
    bps = tags[0x0102][0]
    spp = tags.get(0x0115, [3])[0]
    if spp != 3:
        raise ValueError(f'{path.name}: expected 3-channel RGB TIFF, got {spp} channels')
    offs, cnts = tags[0x0111], tags[0x0117]
    pix = data[offs[0]:offs[0] + cnts[0]] if len(offs) == 1 else b''.join(data[o:o + c] for o, c in zip(offs, cnts))
    dt = np.dtype(endian + ('u2' if bps == 16 else 'u1'))
    arr = np.frombuffer(pix, dtype=dt).reshape(h, w, 3)
    return arr.astype(np.float64) / (65535.0 if bps == 16 else 255.0)


def extract_hald_patches(img: np.ndarray):
    """Auto-register the white alignment frame of Z30_HaldMaster_v2 and sample all 4,930 patches."""
    h, w, _ = img.shape
    luma = 0.299 * img[:, :, 0] + 0.587 * img[:, :, 1] + 0.114 * img[:, :, 2]
    row_m = luma[:, w // 4:3 * w // 4].mean(axis=1)
    col_m = luma[h // 4:3 * h // 4, :].mean(axis=0)
    top_cand = np.where(row_m[:180] > 0.45)[0]
    bot_cand = np.where(row_m[h - 180:] > 0.45)[0]
    left_cand = np.where(col_m[:180] > 0.45)[0]
    right_cand = np.where(col_m[w - 180:] > 0.45)[0]
    if not (len(top_cand) and len(bot_cand) and len(left_cand) and len(right_cand)):
        raise ValueError('Could not locate Z30_HaldMaster_v2 white alignment frame; export without cropping')
    top_edge = int(top_cand[0])
    bot_edge = int(bot_cand[-1]) + (h - 180) + 1
    left_edge = int(left_cand[0])
    right_edge = int(right_cand[-1]) + (w - 180) + 1

    sx = (right_edge - left_edge) / 5496.0
    sy = (bot_edge - top_edge) / 3536.0
    x0 = left_edge + 28.0 * sx
    y0 = top_edge + 28.0 * sy
    pw, ph = 64.0 * sx, 60.0 * sy

    patches = np.zeros((ROWS * COLS, 3), dtype=np.float64)
    sp_std = np.zeros(ROWS * COLS, dtype=np.float64)
    for r in range(ROWS):
        yc = int(round(y0 + (r + 0.5) * ph))
        for c in range(COLS):
            xc = int(round(x0 + (c + 0.5) * pw))
            idx = r * COLS + c
            p = img[yc - 10:yc + 10, xc - 10:xc + 10]
            patches[idx] = p.mean(axis=(0, 1))
            sp_std[idx] = p.std(axis=(0, 1)).max()
    return patches, sp_std


def _delta_e2000(lab1: np.ndarray, lab2: np.ndarray) -> np.ndarray:
    L1, a1, b1 = lab1[..., 0], lab1[..., 1], lab1[..., 2]
    L2, a2, b2 = lab2[..., 0], lab2[..., 1], lab2[..., 2]
    C1, C2 = np.hypot(a1, b1), np.hypot(a2, b2)
    Cm = 0.5 * (C1 + C2)
    G = 0.5 * (1.0 - np.sqrt(Cm ** 7 / (Cm ** 7 + 25.0 ** 7)))
    a1p, a2p = (1.0 + G) * a1, (1.0 + G) * a2
    C1p, C2p = np.hypot(a1p, b1), np.hypot(a2p, b2)
    h1p = np.degrees(np.arctan2(b1, a1p)) % 360.0
    h2p = np.degrees(np.arctan2(b2, a2p)) % 360.0
    dLp, dCp = L2 - L1, C2p - C1p
    dhp = h2p - h1p
    dhp = np.where(dhp > 180.0, dhp - 360.0, np.where(dhp < -180.0, dhp + 360.0, dhp))
    dhp = np.where(C1p * C2p == 0.0, 0.0, dhp)
    dHp = 2.0 * np.sqrt(C1p * C2p) * np.sin(np.radians(0.5 * dhp))
    Lpm, Cpm = 0.5 * (L1 + L2), 0.5 * (C1p + C2p)
    hsum = h1p + h2p
    hpm = np.where(
        C1p * C2p == 0.0, hsum,
        np.where(np.abs(h1p - h2p) <= 180.0, 0.5 * hsum,
                 np.where(hsum < 360.0, 0.5 * (hsum + 360.0), 0.5 * (hsum - 360.0))),
    )
    T = (1.0 - 0.17 * np.cos(np.radians(hpm - 30.0)) + 0.24 * np.cos(np.radians(2.0 * hpm))
         + 0.32 * np.cos(np.radians(3.0 * hpm + 6.0)) - 0.20 * np.cos(np.radians(4.0 * hpm - 63.0)))
    Sl = 1.0 + 0.015 * (Lpm - 50.0) ** 2 / np.sqrt(20.0 + (Lpm - 50.0) ** 2)
    Sc, Sh = 1.0 + 0.045 * Cpm, 1.0 + 0.015 * Cpm * T
    Rt = -2.0 * np.sqrt(Cpm ** 7 / (Cpm ** 7 + 25.0 ** 7)) * np.sin(np.radians(60.0 * np.exp(-((hpm - 275.0) / 25.0) ** 2)))
    return np.sqrt((dLp / Sl) ** 2 + (dCp / Sc) ** 2 + (dHp / Sh) ** 2 + Rt * (dCp / Sc) * (dHp / Sh))


def fit_3d_lattice_cg(X, Y, N=25, lam_lap=0.0012, lam_grad=0.00005, max_iter=900, tol=1e-7):
    M = N * N * N
    xs = np.linspace(0.0, 1.0, N)
    B, G, R = np.meshgrid(xs, xs, xs, indexing='ij')
    ident = np.stack((R, G, B), axis=-1)

    scaled = np.clip(X, 0.0, 1.0) * (N - 1)
    i0 = np.minimum(np.floor(scaled).astype(np.int32), N - 2)
    f = scaled - i0
    r0, g0, b0 = i0[:, 0], i0[:, 1], i0[:, 2]
    fr, fg, fb = f[:, 0], f[:, 1], f[:, 2]

    corners, weights = [], []
    for db in (0, 1):
        wb = fb if db else (1.0 - fb)
        for dg in (0, 1):
            wg = fg if dg else (1.0 - fg)
            for dr in (0, 1):
                wr = fr if dr else (1.0 - fr)
                corners.append((b0 + db) * (N * N) + (g0 + dg) * N + (r0 + dr))
                weights.append(wb * wg * wr)
    corners = np.stack(corners, axis=1)
    weights = np.stack(weights, axis=1)
    dY = Y - X

    def apply_A(D_flat):
        return np.sum(D_flat[corners] * weights[:, :, None], axis=1)

    def apply_AT(res):
        out = np.zeros((M, 3), dtype=np.float64)
        for c in range(8):
            w_res = res * weights[:, c:c + 1]
            for ch in range(3):
                np.add.at(out[:, ch], corners[:, c], w_res[:, ch])
        return out

    def apply_reg(D_flat):
        D = D_flat.reshape(N, N, N, 3)
        out = np.zeros_like(D)
        if lam_lap > 0:
            for axis in (0, 1, 2):
                d2 = np.diff(D, n=2, axis=axis)
                s0 = [slice(None)] * 4; s0[axis] = slice(0, -2)
                s1 = [slice(None)] * 4; s1[axis] = slice(1, -1)
                s2 = [slice(None)] * 4; s2[axis] = slice(2, None)
                out[tuple(s0)] += lam_lap * d2
                out[tuple(s1)] -= 2.0 * lam_lap * d2
                out[tuple(s2)] += lam_lap * d2
        if lam_grad > 0:
            for axis in (0, 1, 2):
                d1 = np.diff(D, n=1, axis=axis)
                s0 = [slice(None)] * 4; s0[axis] = slice(0, -1)
                s1 = [slice(None)] * 4; s1[axis] = slice(1, None)
                out[tuple(s0)] -= lam_grad * d1
                out[tuple(s1)] += lam_grad * d1
        return out.reshape(M, 3)

    rhs = apply_AT(dY)
    x = np.zeros((M, 3), dtype=np.float64)
    r = rhs - (apply_AT(apply_A(x)) + apply_reg(x))
    p = r.copy()
    rs_old = float(np.sum(r * r))
    for it in range(max_iter):
        Ap = apply_AT(apply_A(p)) + apply_reg(p)
        alpha = rs_old / max(float(np.sum(p * Ap)), 1e-30)
        x += alpha * p
        r -= alpha * Ap
        rs_new = float(np.sum(r * r))
        if np.sqrt(rs_new) < tol:
            break
        p = r + (rs_new / rs_old) * p
        rs_old = rs_new
    return np.clip(ident + x.reshape(N, N, N, 3), 0.0, 1.0), it + 1


def eval_lattice(L, X):
    N = L.shape[0]
    scaled = np.clip(X, 0.0, 1.0) * (N - 1)
    i0 = np.minimum(np.floor(scaled).astype(np.int32), N - 2)
    f = scaled - i0
    r0, g0, b0 = i0[:, 0], i0[:, 1], i0[:, 2]
    fr, fg, fb = f[:, 0:1], f[:, 1:2], f[:, 2:3]
    c00 = L[b0, g0, r0] * (1 - fr) + L[b0, g0, r0 + 1] * fr
    c01 = L[b0, g0 + 1, r0] * (1 - fr) + L[b0, g0 + 1, r0 + 1] * fr
    c10 = L[b0 + 1, g0, r0] * (1 - fr) + L[b0 + 1, g0, r0 + 1] * fr
    c11 = L[b0 + 1, g0 + 1, r0] * (1 - fr) + L[b0 + 1, g0 + 1, r0 + 1] * fr
    return (c00 * (1 - fg) + c01 * fg) * (1 - fb) + (c10 * (1 - fg) + c11 * fg) * fb


def cube_text_from_L33(L33: np.ndarray, title: str) -> str:
    lines = [
        f'TITLE "{title}"',
        f'LUT_3D_SIZE {L33.shape[0]}',
        'DOMAIN_MIN 0.0 0.0 0.0',
        'DOMAIN_MAX 1.0 1.0 1.0',
    ]
    for r, g, b in L33.reshape(-1, 3):
        lines.append(f'{r:.6f} {g:.6f} {b:.6f}')
    return '\n'.join(lines) + '\n'


def load_or_build_base(base_npz: Path, base_tif: Path | None):
    if base_tif is not None:
        img = read_tiff_rgb(base_tif)
        X, sp_std = extract_hald_patches(img)
        base_npz.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(base_npz, X=X, sp_std=sp_std)
        print(f'[Base] Cached 4,930 Standard patches -> {base_npz} ({base_npz.stat().st_size:,} B)')
        return X, sp_std
    if not base_npz.exists():
        raise FileNotFoundError(f'Missing Standard reference {base_npz}. Pass --base-tif <v2_std_.TIF> once.')
    d = np.load(base_npz)
    return d['X'], d['sp_std']


def evaluate_1kb_fit(yf4_path: Path, cube33: np.ndarray):
    raw = yf4_path.read_bytes()
    o_mp, o_hs, o_rg = raw.index(b'MP01'), raw.index(b'HS01'), raw.index(b'RG01')
    cm = struct.unpack_from('<9h', raw, o_mp + 8)
    cmat_6 = [cm[1] / 1024.0, cm[2] / 1024.0, cm[3] / 1024.0,
              cm[5] / 1024.0, cm[6] / 1024.0, cm[7] / 1024.0]
    y2c_5 = [v / 1024.0 for v in struct.unpack_from('<5H', raw, o_mp + 130)]
    sv = struct.unpack_from('<128h', raw, o_hs + 8)
    hs_flags = struct.unpack_from('<2I', raw, o_hs)[1]
    sectors = [sv[i * 4:(i + 1) * 4] for i in range(32)] if (hs_flags & ic.HSL_FLAG_VALID) else None
    c65 = np.stack([
        np.array(struct.unpack_from('<65H', raw, o_rg + 8 + ch * 130), dtype=np.float64) / 4095.0
        for ch in range(3)
    ], axis=0)

    u_s = np.linspace(0.0, 0.95, 13)
    B, G, R = np.meshgrid(u_s, u_s, u_s, indexing='ij')
    pre = np.stack((R, G, B), axis=-1).reshape(-1, 3)
    pre_lin = np.power(pre, 2.2)
    id65 = np.tile(np.linspace(0.0, 1.0, 65), (3, 1))
    st = ic.b16_forward_rgb65_hsl(pre_lin, id65, [0.0] * 6, [1.0] * 5, None)
    tgt = ic.trilinear_cube_numpy(cube33, st)
    pred = ic.b16_forward_rgb65_hsl(pre_lin, c65, cmat_6, y2c_5, sectors)
    w = ic.photo_weight(st)
    de = _delta_e2000(ic.srgb_to_lab(pred), ic.srgb_to_lab(tgt))
    return float(np.average(de, weights=w)), float(np.median(de)), float(np.percentile(de, 95))


def convert_one(src: Path, out_yf4: Path, title: str, base_cache, save_cube: bool = False):
    t0 = time.time()
    ext = src.suffix.lower()
    holdout_str = 'n/a (.cube input)'
    if ext in ('.tif', '.tiff'):
        X_base, std_base = base_cache
        tgt_img = read_tiff_rgb(src)
        Y_tgt, std_tgt = extract_hald_patches(tgt_img)
        good = (std_base < 0.01) & (std_tgt < 0.01)
        Xg, Yg = X_base[good], Y_tgt[good]
        rng = np.random.default_rng(42)
        perm = rng.permutation(len(Xg))
        vn = len(Xg) // 10
        L_cv, _ = fit_3d_lattice_cg(Xg[perm[vn:]], Yg[perm[vn:]], N=25, max_iter=600)
        de_cv = _delta_e2000(ic.srgb_to_lab(eval_lattice(L_cv, Xg[perm[:vn]])), ic.srgb_to_lab(Yg[perm[:vn]]))
        holdout_str = f'mean {de_cv.mean():.2f}, med {np.median(de_cv):.2f}'
        X_all = np.vstack([Xg, np.repeat(X_base[4913:], 6, axis=0)])
        Y_all = np.vstack([Yg, np.repeat(Y_tgt[4913:], 6, axis=0)])
        L25, _ = fit_3d_lattice_cg(X_all, Y_all, N=25, max_iter=900)
        xs33 = np.linspace(0.0, 1.0, 33)
        B33, G33, R33 = np.meshgrid(xs33, xs33, xs33, indexing='ij')
        L33 = eval_lattice(L25, np.stack((R33, G33, B33), axis=-1).reshape(-1, 3)).reshape(33, 33, 33, 3)
        cube_text = cube_text_from_L33(L33, title)
        cube33 = L33
        if save_cube:
            out_yf4.with_suffix('.cube').write_text(cube_text, encoding='utf-8')
    elif ext == '.cube':
        cube_text = src.read_text(encoding='utf-8-sig')
        sz, rows = ic.parse_cube_text(cube_text)
        cube33 = np.asarray(rows, dtype=np.float64).reshape(sz, sz, sz, 3)
    else:
        raise ValueError(f'Unsupported input type: {src.name} (expected .NP3, .TIF, or .cube)')

    out_yf4.parent.mkdir(parents=True, exist_ok=True)
    ic.build_rgb65_isp_yf4_from_cube_text(cube_text, out_yf4, title=title, source=src.name)
    sha = hashlib.sha256(out_yf4.read_bytes()).hexdigest()[:16]
    de_w, de_med, de_p95 = evaluate_1kb_fit(out_yf4, cube33)
    elapsed = time.time() - t0
    print(f'[OK] {src.name} -> {out_yf4.name} (title="{title}", {out_yf4.stat().st_size} B, sha256={sha}..., {elapsed:.1f}s)')
    print(f'     3D LUT holdout DE2000: {holdout_str} | 1 KiB HW fit DE2000: w_mean={de_w:.2f}, med={de_med:.2f}, p95={de_p95:.2f}')


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('inputs', nargs='*', type=Path, help='One or more .NP3/.TIF/.cube files or a folder')
    parser.add_argument('-o', '--output', type=Path, default=None, help='Output .YF4 file or output directory')
    parser.add_argument('--base-tif', type=Path, default=None, help='Optional Standard v2_std_.TIF to rebuild assets/z30_std_v2_base.npz')
    parser.add_argument('--base-npz', type=Path, default=DEFAULT_BASE_NPZ, help='Cached Standard Hald patch reference (.npz)')
    parser.add_argument('--hald-nef', type=Path, default=DEFAULT_HALD_NEF, help='Master Z30_HaldMaster_v2.NEF path')
    parser.add_argument('--nksc-tpl', type=Path, default=DEFAULT_NKSC_TPL, help='NX Studio .nksc template path')
    parser.add_argument('--title', default=None, help='Custom ASCII title stored in .YF4 header (single input)')
    parser.add_argument('--title-prefix', default='', help='Optional prefix for in-camera titles')
    parser.add_argument('--slots', action='store_true', help='Auto-name outputs as LUT01.YF4 .. LUT16.YF4')
    parser.add_argument('--start-slot', type=int, default=1, help='Starting LUT slot number (1..16)')
    parser.add_argument('--save-cube', action='store_true', help='Also save intermediate 33^3 .cube alongside .YF4')
    args = parser.parse_args()

    if args.base_tif is not None and not args.inputs:
        load_or_build_base(args.base_npz, args.base_tif)
        return

    if not args.inputs:
        parser.error('Provide at least one .NP3/.TIF/.cube file or folder.')

    files, np3_files = [], []
    for p in args.inputs:
        if p.is_dir():
            dir_tifs, dir_np3s = [], []
            for child in sorted(p.iterdir()):
                if not child.is_file():
                    continue
                ext = child.suffix.lower()
                if ext in ('.tif', '.tiff', '.cube'):
                    if child.stem.lower().startswith(('v2_std', 'base_std', 'base_')):
                        continue
                    dir_tifs.append(child)
                elif ext in ('.np3', '.ncp'):
                    dir_np3s.append(child)
            if dir_tifs:
                files.extend(dir_tifs)
            else:
                np3_files.extend(dir_np3s)
        elif p.is_file():
            if p.suffix.lower() in ('.np3', '.ncp'):
                np3_files.append(p)
            else:
                files.append(p)
        else:
            raise FileNotFoundError(f'Input not found: {p}')

    if np3_files and not files:
        job_dir = args.output if args.output is not None else (np3_files[0].parent / 'NX_Batch_Job')
        prepare_np3_batch_job(np3_files, job_dir, args.hald_nef, args.nksc_tpl)
        return

    if not files:
        raise ValueError('No .NP3, .TIF, or .cube files found.')

    need_base = any(f.suffix.lower() in ('.tif', '.tiff') for f in files)
    base_cache = load_or_build_base(args.base_npz, args.base_tif) if need_base else None

    if len(files) == 1 and not args.slots and (args.output is None or args.output.suffix.lower() == '.yf4'):
        src = files[0]
        out_yf4 = args.output if args.output is not None else src.with_name(src.stem.rstrip('_') + '_1KB.YF4')
        title = args.title if args.title else sanitize_title(src.stem, args.title_prefix)
        convert_one(src, out_yf4, title, base_cache, save_cube=args.save_cube)
        return

    out_dir = args.output if args.output is not None else (files[0].parent / 'Z30_1KB_ISP_OUT')
    out_dir.mkdir(parents=True, exist_ok=True)
    slot = args.start_slot
    for src in files:
        title = sanitize_title(src.stem, args.title_prefix)
        if args.slots:
            if slot > 16:
                print(f'[WARN] Exceeded 16 LUT slots, skipping {src.name}')
                break
            out_yf4 = out_dir / f'LUT{slot:02d}.YF4'
            slot += 1
        else:
            out_yf4 = out_dir / (src.stem.rstrip('_') + '_1KB.YF4')
        convert_one(src, out_yf4, title, base_cache, save_cube=args.save_cube)

    print(f'\nDone! Outputs in: {out_dir}')


if __name__ == '__main__':
    main()
