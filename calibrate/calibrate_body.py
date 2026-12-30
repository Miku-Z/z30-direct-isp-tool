# SPDX-License-Identifier: LicenseRef-Z30-Direct-ISP-Community-2.0
# Copyright (c) 2026 Miku-Z (Mikuder) — Z30 Direct-ISP Community License 2.0 (see LICENSE)
"""Cross-body 5-minute EXPEED 6 calibration from STD + B03 + B04 Hald captures.

Only depends on NumPy and Pillow (plus the repository's z30_isp/hald.py patch extractor).
Recovers body-specific B16_33 / A6_33 downstream curves and hsl_ef_gain, validates
the two's-complement 32-sector HS01 mapping, and writes a standard profiles/<camera>.json.
"""
from __future__ import annotations

import argparse
import copy
import sys
import time
from pathlib import Path

import numpy as np

_ROOT = Path(__file__).resolve().parent.parent
_CAL_DIR = Path(__file__).resolve().parent
for _p in (_ROOT, _CAL_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

try:
    from . import generate_probes as gp
except ImportError:
    import generate_probes as gp  # type: ignore

from z30_isp import compiler as ic  # noqa: E402
from z30_isp import hald  # noqa: E402
from z30_isp.body_profile import (  # noqa: E402
    SCHEMA_VERSION,
    Z30_BT709_MATRIX,
    default_z30_profile,
    load_body_profile,
    save_body_profile,
    validate_body_profile,
)

MAX_HALD_PATCHES = 4913  # 17^3 Hald patches; bottom extra17 strip (4913..4929) is ignored
VALID_MIN = 0.004
VALID_MAX = 0.996
VALID_LUMA_MIN = 0.01
Y2C_AX = np.array([0.0, 0.125, 0.25, 0.5, 0.75, 0.875, 1.0])

PRIOR_ZERO_COVERAGE = 10.0
PRIOR_FEW_COVERAGE = 0.5
PRIOR_MID_COVERAGE = 0.03
REG_B_BEND = 20.0
REG_A_SMOOTH = 2.0

OLD_HSL_HUE_TO_HW = (
    24, 25, 26, 27, 28, 29, 30, 31,
    23, 22, 21, 20, 19, 18, 17, 16,
    0, 1, 2, 3, 4, 5, 6, 7,
    15, 14, 13, 12, 11, 10, 9, 8,
)


# ---------------------------------------------------------------------------
# Pure-NumPy EXPEED 6 body forward / inverse model (no SciPy)
# ---------------------------------------------------------------------------
def _hsl_sector_index(cb: np.ndarray, cr: np.ndarray, bt709_matrix, phase_offset: float):
    m = np.asarray(bt709_matrix, dtype=np.float64)
    cb7 = m[0, 0] * cb + m[0, 1] * cr
    cr7 = m[1, 0] * cb + m[1, 1] * cr
    acb = np.abs(cb7)
    acr = np.abs(cr7)
    denom = acb + acr
    safe_denom = np.where(denom > 1e-12, denom, 1.0)
    u = np.where(denom > 1e-12, acr / safe_denom, 0.0)
    q = np.where(cr7 >= 0.0, np.where(cb7 >= 0.0, 0, 1), np.where(cb7 < 0.0, 2, 3))
    frac_q = np.where((q & 1) == 0, u, 1.0 - u)
    hf = (q * 8.0 + frac_q * 8.0 + float(phase_offset)) % 32
    h0 = np.floor(hf).astype(np.int32) % 32
    h1 = (h0 + 1) % 32
    fr = hf - np.floor(hf)
    return h0, h1, fr


def _invert_std(rgb_std: np.ndarray, b16: np.ndarray, a6: np.ndarray, y_scale_in: float = 1.0) -> np.ndarray:
    b16_x = np.linspace(0.0, 1.0, 33)
    b16_y = np.asarray(b16, dtype=np.float64)
    a6_g = np.asarray(a6, dtype=np.float64)
    idx_max = int(np.argmax(b16_y >= 1.0)) + 1
    if idx_max < 2:
        idx_max = len(b16_y)
    rgb = np.asarray(rgb_std, dtype=np.float64)
    yp = 0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2]
    cbp = -0.168736 * rgb[..., 0] - 0.331264 * rgb[..., 1] + 0.5 * rgb[..., 2]
    crp = 0.5 * rgb[..., 0] - 0.418688 * rgb[..., 1] - 0.081312 * rgb[..., 2]
    yr = np.interp(np.clip(yp, 0.0, 1.0), b16_y[:idx_max], b16_x[:idx_max]) * y_scale_in
    gp = np.maximum(0.2, np.interp(np.clip(yr, 0.0, 1.0), b16_x, a6_g))
    cbr, crr = cbp / gp, crp / gp
    r_pre = np.stack((
        yr + 1.402 * crr,
        yr - 0.344136 * cbr - 0.714136 * crr,
        yr + 1.772 * cbr,
    ), axis=-1)
    return np.power(np.clip(r_pre, 0.0, 1.0), 2.2)


def _stage12_out(rgb_pre_lin: np.ndarray, curve65: np.ndarray, cmat6) -> np.ndarray:
    a01, a02, a10, a12, a20, a21 = [float(v) for v in cmat6]
    M = np.array([
        [1.0 - a01 - a02, a01, a02],
        [a10, 1.0 - a10 - a12, a12],
        [a20, a21, 1.0 - a20 - a21],
    ], dtype=np.float64)
    cm = np.clip(np.einsum('ij,...j->...i', M, rgb_pre_lin), 0.0, 1.0)
    x = np.power(cm, 1.0 / 2.2)
    u65 = np.linspace(0.0, 1.0, 65)
    curve = np.asarray(curve65, dtype=np.float64)
    return np.stack([np.interp(x[..., ch], u65, curve[ch]) for ch in range(3)], axis=-1)


def _stage12_ycc(rgb_pre_lin, curve65, cmat6, b16, a6, y_scale_out: float = 1.0):
    out = _stage12_out(rgb_pre_lin, curve65, cmat6)
    y_raw = 0.299 * out[..., 0] + 0.587 * out[..., 1] + 0.114 * out[..., 2]
    cb_raw = -0.168736 * out[..., 0] - 0.331264 * out[..., 1] + 0.5 * out[..., 2]
    cr_raw = 0.5 * out[..., 0] - 0.418688 * out[..., 1] - 0.081312 * out[..., 2]
    b16_x = np.linspace(0.0, 1.0, 33)
    b16_y = np.asarray(b16, dtype=np.float64)
    a6_g = np.asarray(a6, dtype=np.float64)
    y_post = np.interp(np.clip(y_raw / y_scale_out, 0.0, 1.0), b16_x, b16_y)
    g_post = np.interp(np.clip(y_raw, 0.0, 1.0), b16_x, a6_g)
    return y_post, cb_raw * g_post, cr_raw * g_post, y_raw, g_post


def forward_body(
    rgb_pre_lin,
    b16,
    a6,
    cmat6,
    curve65,
    y2c5,
    sectors_q8=None,
    *,
    ef_gain: float = 1.18,
    hue_to_hw=None,
    phase_offset: float = 0.0,
    bt709_matrix=None,
    y_scale_out: float = 1.0,
) -> np.ndarray:
    """Same EXPEED 6 RGB65 Direct-ISP forward model as z30_isp/compiler.py."""
    b16_x = np.linspace(0.0, 1.0, 33)
    b16_y = np.asarray(b16, dtype=np.float64)
    a6_g = np.asarray(a6, dtype=np.float64)
    y, cb, cr, y_raw, g0 = _stage12_ycc(
        rgb_pre_lin, curve65, cmat6, b16, a6, y_scale_out=y_scale_out
    )
    if sectors_q8 is not None:
        sec = np.asarray(sectors_q8, dtype=np.float64) / 256.0
        hw_map = np.asarray(ic.HSL_HUE_TO_HW if hue_to_hw is None else hue_to_hw, dtype=np.int32)
        mat = Z30_BT709_MATRIX if bt709_matrix is None else bt709_matrix
        h0, h1, fr = _hsl_sector_index(cb, cr, mat, phase_offset)
        k0, k1 = hw_map[h0], hw_map[h1]
        a = sec[k0, 0] * (1.0 - fr) + sec[k1, 0] * fr
        b = sec[k0, 1] * (1.0 - fr) + sec[k1, 1] * fr
        e = sec[k0, 2] * (1.0 - fr) + sec[k1, 2] * fr
        f = sec[k0, 3] * (1.0 - fr) + sec[k1, 3] * fr
        y = y + float(ef_gain) * (e * cb + f * cr)
        g_eff = np.interp(np.clip(y, 0.0, 1.0), b16_y, a6_g)
        ratio = np.where(g0 > 1e-4, g_eff / g0, 1.0)
        cb, cr = (a * cb + b * cr) * ratio, (-b * cb + a * cr) * ratio
        y = np.clip(y, 0.0, 1.0)
    ay = np.array([
        y2c5[0], y2c5[0], y2c5[1], y2c5[2], y2c5[3], y2c5[4], y2c5[4],
    ], dtype=np.float64)
    scale = np.interp(np.clip(y_raw, 0.0, 1.0), Y2C_AX, ay)
    cb = cb * scale
    cr = cr * scale
    rgb = np.stack((
        y + 1.402 * cr,
        y - 0.344136 * cb - 0.714136 * cr,
        y + 1.772 * cb,
    ), axis=-1)
    return np.clip(rgb, 0.0, 1.0)


def _metrics_from_de(de: np.ndarray, mask: np.ndarray | None = None) -> dict:
    if mask is not None:
        de = de[mask]
    if de.size == 0:
        return dict(mean=0.0, p95=0.0, max=0.0, count=0)
    return dict(
        mean=float(np.mean(de)),
        p95=float(np.percentile(de, 95)),
        max=float(np.max(de)),
        count=int(de.size),
    )


def _de_values(pred_rgb: np.ndarray, ref_lab: np.ndarray) -> np.ndarray:
    return ic._delta_e2000_lab(ic.srgb_to_lab(pred_rgb), ref_lab)


def _de_metrics(pred_rgb: np.ndarray, ref_lab: np.ndarray, mask: np.ndarray | None = None) -> dict:
    return _metrics_from_de(_de_values(pred_rgb, ref_lab), mask)


# ---------------------------------------------------------------------------
# Patch extraction / loading
# ---------------------------------------------------------------------------
def load_hald_image_rgb(path: str | Path) -> np.ndarray:
    """Read a JPG/PNG/TIF Hald capture into float64 RGB [0, 1]."""
    p = Path(path)
    ext = p.suffix.lower()
    if ext == '.npy':
        arr = np.load(p)
        if arr.ndim != 3 or arr.shape[-1] < 3:
            raise ValueError(f'{p.name}: .npy image must be (H, W, 3)')
        arr = arr[..., :3].astype(np.float64)
        if arr.max() > 1.5:
            arr = arr / 65535.0 if arr.max() > 255.0 else arr / 255.0
        return np.clip(arr, 0.0, 1.0)
    if ext in ('.tif', '.tiff'):
        try:
            return hald.read_tiff_rgb(p)
        except Exception:
            pass
    from PIL import Image, ImageOps

    with Image.open(p) as im:
        im = ImageOps.exif_transpose(im)
        if im.mode == 'RGB':
            arr = np.asarray(im)
        elif im.mode in ('I;16', 'I;16B', 'I;16L', 'I'):
            g = np.asarray(im)
            arr = np.stack((g, g, g), axis=-1)
        else:
            arr = np.asarray(im.convert('RGB'))
    if arr.ndim == 2:
        arr = np.stack((arr, arr, arr), axis=-1)
    if arr.shape[-1] > 3:
        arr = arr[..., :3]
    arr = arr.astype(np.float64)
    if arr.dtype == np.float64:
        pass
    if arr.max() > 255.0:
        arr /= 65535.0
    elif arr.max() > 1.0:
        arr /= 255.0
    return np.clip(arr, 0.0, 1.0)


def extract_patches(path: str | Path) -> np.ndarray:
    img = load_hald_image_rgb(path)
    patches, _sp_std = hald.extract_hald_patches(img)
    return np.asarray(patches[:MAX_HALD_PATCHES], dtype=np.float64)


def _luma(rgb: np.ndarray) -> np.ndarray:
    return 0.299 * rgb[:, 0] + 0.587 * rgb[:, 1] + 0.114 * rgb[:, 2]


def filter_valid_patches(std: np.ndarray, b03: np.ndarray, b04: np.ndarray):
    """Return a boolean mask of valid, unclipped, non-noise Hald patches."""
    std = np.asarray(std, dtype=np.float64).reshape(-1, 3)
    b03 = np.asarray(b03, dtype=np.float64).reshape(-1, 3)
    b04 = np.asarray(b04, dtype=np.float64).reshape(-1, 3)
    n = min(len(std), len(b03), len(b04))
    std, b03, b04 = std[:n], b03[:n], b04[:n]
    mask = np.ones(n, dtype=bool)
    for arr in (std, b03, b04):
        mask &= np.all(np.isfinite(arr), axis=1)
        mask &= arr.min(axis=1) > VALID_MIN
        mask &= arr.max(axis=1) < VALID_MAX
        mask &= _luma(arr) > VALID_LUMA_MIN
    return std, b03, b04, mask


# ---------------------------------------------------------------------------
# Stage 1: recover b16_33 / a6_33 from STD + B03
# ---------------------------------------------------------------------------
def _coverage_weights(std_p, b03_p, b16, a6, b03_params, y_scale_in, y_scale_out):
    pre0 = _invert_std(std_p, b16, a6, y_scale_in=y_scale_in)
    cmat6 = b03_params['cmat6']
    curve65 = b03_params['curve65']
    b16x = np.linspace(0.0, 1.0, 33)
    b16y = np.asarray(b16, dtype=np.float64)
    # y_raw entering B03 forward
    out0 = _stage12_out(pre0, curve65, cmat6)
    yraw = 0.299 * out0[..., 0] + 0.587 * out0[..., 1] + 0.114 * out0[..., 2]
    # yr used by STD inversion
    yp = _luma(std_p)
    idx_max = int(np.argmax(b16y >= 1.0)) + 1
    if idx_max < 2:
        idx_max = len(b16y)
    yr = np.interp(np.clip(yp, 0.0, 1.0), b16y[:idx_max], b16x[:idx_max])
    cnt_a = np.array([np.sum(np.abs(yraw * 32.0 - k) < 1.0) for k in range(33)])
    cnt_b = np.array([np.sum(np.abs(yr * 32.0 - k) < 1.0) for k in range(33)])
    cnt = np.maximum(cnt_a, cnt_b)
    weights = np.where(
        cnt == 0,
        PRIOR_ZERO_COVERAGE,
        np.where(cnt < 5, PRIOR_FEW_COVERAGE, PRIOR_MID_COVERAGE),
    )
    return weights


def _fit_body_curves(
    std_p,
    b03_p,
    b03_params,
    b04_p,
    b04_params,
    initial_profile,
    max_iter: int = 30,
    verbose: bool = False,
):
    y_scale_in = float(initial_profile['y_scale_in'])
    y_scale_out = float(initial_profile['y_scale_out'])
    b16_0 = np.asarray(initial_profile['b16_33'], dtype=np.float64)
    a6_0 = np.asarray(initial_profile['a6_33'], dtype=np.float64)
    ef0 = float(initial_profile['hsl_ef_gain'])
    hue_to_hw = initial_profile['hsl_hue_to_hw']
    phase_offset = float(initial_profile['hsl_phase_offset'])
    bt709_matrix = initial_profile['hsl_bt709_matrix']
    obs_b03_lab = ic.srgb_to_lab(b03_p)
    obs_b04_lab = ic.srgb_to_lab(b04_p)
    n_obs = len(std_p)

    w_prior = _coverage_weights(std_p, b03_p, b16_0, a6_0, b03_params, y_scale_in, y_scale_out)
    d0 = np.diff(b16_0)
    d0 = np.maximum(d0, 0.0) + 1e-4
    d0 = d0 / d0.sum()
    log_a0 = np.log(a6_0)
    log_ef0 = float(np.log(np.clip(ef0, 0.5, 2.0)))

    def unpack(p):
        z = p[:32] - np.max(p[:32])
        e = np.exp(z)
        d = e / e.sum()
        b16 = np.concatenate(([0.0], np.cumsum(d)))
        b16[-1] = 1.0
        a6 = np.exp(np.clip(p[32:65], -8.0, 8.0))
        ef = float(np.clip(np.exp(p[65]), 0.5, 2.0))
        return b16, a6, ef

    def residual(p):
        b16, a6, ef = unpack(p)
        pre = _invert_std(std_p, b16, a6, y_scale_in=y_scale_in)
        rgb_b03 = forward_body(
            pre, b16, a6,
            b03_params['cmat6'], b03_params['curve65'], b03_params['y2c5'],
            b03_params.get('sectors'),
            ef_gain=ef,
            hue_to_hw=hue_to_hw,
            phase_offset=phase_offset,
            bt709_matrix=bt709_matrix,
            y_scale_out=y_scale_out,
        )
        rgb_b04 = forward_body(
            pre, b16, a6,
            b04_params['cmat6'], b04_params['curve65'], b04_params['y2c5'],
            b04_params.get('sectors'),
            ef_gain=ef,
            hue_to_hw=hue_to_hw,
            phase_offset=phase_offset,
            bt709_matrix=bt709_matrix,
            y_scale_out=y_scale_out,
        )
        data_b03 = (ic.srgb_to_lab(rgb_b03) - obs_b03_lab).ravel()
        data_b04 = (ic.srgb_to_lab(rgb_b04) - obs_b04_lab).ravel()
        reg_b = np.diff(b16, n=2) * REG_B_BEND
        reg_a = np.diff(np.log(a6), n=2) * REG_A_SMOOTH
        prior_b = w_prior * (b16 - b16_0)
        prior_a = w_prior * (np.log(a6) - log_a0)
        return np.concatenate((data_b03, data_b04, reg_b, reg_a, prior_b, prior_a))

    p = np.concatenate((np.log(d0), log_a0, np.array([log_ef0])))
    r = residual(p)
    cost = float(r @ r)
    lam = 1e-2
    eps = 1e-4
    iters_run = 0
    t0 = time.perf_counter()
    for it in range(int(max_iter)):
        iters_run = it + 1
        J = np.empty((r.size, p.size), dtype=np.float64)
        for k in range(p.size):
            q = p.copy()
            q[k] += eps
            J[:, k] = (residual(q) - r) / eps
        jtj = J.T @ J
        jtr = J.T @ r
        improved = False
        for _ in range(8):
            try:
                step = np.linalg.solve(jtj + lam * np.diag(np.diag(jtj) + 1e-9), -jtr)
            except np.linalg.LinAlgError:
                lam *= 10.0
                continue
            cand = p + step
            rc = residual(cand)
            cc = float(rc @ rc)
            if cc < cost:
                p, r, cost = cand, rc, cc
                lam = max(lam / 3.0, 1e-7)
                improved = True
                break
            lam *= 4.0
        if verbose and (it % 5 == 0 or it == int(max_iter) - 1):
            b16_tmp, a6_tmp, ef_tmp = unpack(p)
            pre_tmp = _invert_std(std_p, b16_tmp, a6_tmp, y_scale_in=y_scale_in)
            rgb_tmp = forward_body(
                pre_tmp, b16_tmp, a6_tmp,
                b03_params['cmat6'], b03_params['curve65'], b03_params['y2c5'],
                b03_params.get('sectors'),
                ef_gain=ef_tmp,
                hue_to_hw=hue_to_hw,
                phase_offset=phase_offset,
                bt709_matrix=bt709_matrix,
                y_scale_out=y_scale_out,
            )
            rgb4_tmp = forward_body(
                pre_tmp, b16_tmp, a6_tmp,
                b04_params['cmat6'], b04_params['curve65'], b04_params['y2c5'],
                b04_params.get('sectors'),
                ef_gain=ef_tmp,
                hue_to_hw=hue_to_hw,
                phase_offset=phase_offset,
                bt709_matrix=bt709_matrix,
                y_scale_out=y_scale_out,
            )
            m3 = _de_metrics(rgb_tmp, obs_b03_lab)
            m4 = _de_metrics(rgb4_tmp, obs_b04_lab)
            print(f'  [Stage1] iter {iters_run:02d}/{max_iter}: cost={cost:.3f} '
                  f'B03 mean={m3["mean"]:.4f} p95={m3["p95"]:.4f} | '
                  f'B04 mean={m4["mean"]:.4f} p95={m4["p95"]:.4f} ef={ef_tmp:.4f} '
                  f'({time.perf_counter() - t0:.1f}s)')
        if not improved or lam > 1e6:
            break
    b16, a6, ef = unpack(p)
    return b16, a6, dict(
        iterations=iters_run,
        residual_cost=float(cost),
        valid_patches=int(n_obs),
        joint_ef_gain=float(ef),
    )


# ---------------------------------------------------------------------------
# Stage 2: recover hsl_ef_gain and validate the 32-sector mapping from STD + B04
# ---------------------------------------------------------------------------
def _b04_de_for_gain(
    pre, b16, a6, b04_params, gain, hue_map, phase_offset, bt709_matrix, y_scale_out,
    obs_lab,
):
    rgb = forward_body(
        pre, b16, a6,
        b04_params['cmat6'], b04_params['curve65'], b04_params['y2c5'],
        b04_params['sectors'],
        ef_gain=float(gain),
        hue_to_hw=hue_map,
        phase_offset=phase_offset,
        bt709_matrix=bt709_matrix,
        y_scale_out=y_scale_out,
    )
    return _de_values(rgb, obs_lab)


def _b04_metrics_for_gain(
    pre, b16, a6, b04_params, gain, hue_map, phase_offset, bt709_matrix, y_scale_out,
    obs_lab, band_mask=None,
):
    de = _b04_de_for_gain(
        pre, b16, a6, b04_params, gain, hue_map, phase_offset, bt709_matrix, y_scale_out, obs_lab
    )
    return _metrics_from_de(de), _metrics_from_de(de, band_mask)


def _search_gain(pre, b16, a6, b04_params, hue_map, phase_offset, bt709_matrix, y_scale_out, obs_lab, band_mask):
    best_gain = None
    best_mean = float('inf')
    best_de = None
    for g in np.linspace(0.5, 2.0, 76):
        de = _b04_de_for_gain(
            pre, b16, a6, b04_params, float(g), hue_map, phase_offset, bt709_matrix,
            y_scale_out, obs_lab,
        )
        m = float(np.mean(de))
        if m < best_mean:
            best_mean = m
            best_gain = float(g)
            best_de = de
    lo = max(0.5, best_gain - 0.04)
    hi = min(2.0, best_gain + 0.04)
    for g in np.linspace(lo, hi, 41):
        de = _b04_de_for_gain(
            pre, b16, a6, b04_params, float(g), hue_map, phase_offset, bt709_matrix,
            y_scale_out, obs_lab,
        )
        m = float(np.mean(de))
        if m < best_mean:
            best_mean = m
            best_gain = float(g)
            best_de = de
    return (
        float(np.clip(best_gain, 0.5, 2.0)),
        _metrics_from_de(best_de),
        _metrics_from_de(best_de, band_mask),
    )


def _hue_270_band(pre, b16, a6, b04_params, phase_offset, bt709_matrix, y_scale_out):
    y_post, cb, cr, _y_raw, _g = _stage12_ycc(
        pre, b04_params['curve65'], b04_params['cmat6'], b16, a6, y_scale_out=y_scale_out
    )
    h0, _h1, fr = _hsl_sector_index(cb, cr, bt709_matrix, phase_offset)
    hue_pos = (h0.astype(np.float64) + fr) % 32.0
    diff = ((hue_pos - 24.0 + 16.0) % 32.0) - 16.0
    return np.abs(diff) <= 2.0


# ---------------------------------------------------------------------------
# Public calibration API
# ---------------------------------------------------------------------------
def _camera_profile_id(camera: str, profile_id: str | None) -> str:
    if profile_id:
        return str(profile_id).strip()
    tokens = [''.join(ch for ch in tok.lower() if ch.isalnum()) for tok in str(camera).split()]
    tokens = [t for t in tokens if t]
    if not tokens:
        return 'body'
    if len(tokens) >= 2:
        return tokens[-1]
    return tokens[0]


def calibrate_from_patches(
    std_patches,
    b03_patches,
    b04_patches,
    *,
    b03_params: dict | None = None,
    b04_params: dict | None = None,
    initial_profile=None,
    camera: str = 'Nikon Z30',
    profile_id: str | None = None,
    max_iter: int = 30,
    verbose: bool = False,
) -> dict:
    """Calibrate a body profile from three 4913-patch Hald RGB arrays."""
    t0 = time.perf_counter()
    if b03_params is None:
        b03_params = gp.load_probe_params(None, 'b03')
    if b04_params is None:
        b04_params = gp.load_probe_params(None, 'b04')
    if b04_params.get('sectors') is None:
        raise ValueError('B04 probe must contain a valid HS01 32-sector table')
    if initial_profile is None:
        base = validate_body_profile(default_z30_profile())
    elif isinstance(initial_profile, str):
        base = load_body_profile(initial_profile)
    else:
        base = validate_body_profile(initial_profile)

    std_arr = np.asarray(std_patches, dtype=np.float64).reshape(-1, 3)
    b03_arr = np.asarray(b03_patches, dtype=np.float64).reshape(-1, 3)
    b04_arr = np.asarray(b04_patches, dtype=np.float64).reshape(-1, 3)
    std_all, b03_all, b04_all, mask = filter_valid_patches(std_arr, b03_arr, b04_arr)
    if int(mask.sum()) < 32:
        raise ValueError(f'too few valid Hald patches after clipping/noise filter: {int(mask.sum())}')
    std_v = std_all[mask]
    b03_v = b03_all[mask]
    b04_v = b04_all[mask]
    n_valid = int(len(std_v))

    y_scale_in = float(base['y_scale_in'])
    y_scale_out = float(base['y_scale_out'])
    b16_0 = np.asarray(base['b16_33'], dtype=np.float64)
    a6_0 = np.asarray(base['a6_33'], dtype=np.float64)
    phase = float(base['hsl_phase_offset'])
    max_norm = float(base['hsl_max_norm'])
    bt709 = np.asarray(base['hsl_bt709_matrix'], dtype=np.float64)
    new_hue = np.asarray(base['hsl_hue_to_hw'], dtype=np.int32)
    old_hue = np.asarray(OLD_HSL_HUE_TO_HW, dtype=np.int32)

    # ---- Stage 1: Joint B03 + B04 body curve fit ----
    pre_before = _invert_std(std_v, b16_0, a6_0, y_scale_in=y_scale_in)
    rgb_b03_before = forward_body(
        pre_before, b16_0, a6_0,
        b03_params['cmat6'], b03_params['curve65'], b03_params['y2c5'],
        b03_params.get('sectors'),
        ef_gain=float(base['hsl_ef_gain']),
        hue_to_hw=new_hue,
        phase_offset=phase,
        bt709_matrix=bt709,
        y_scale_out=y_scale_out,
    )
    b03_lab = ic.srgb_to_lab(b03_v)
    b04_lab = ic.srgb_to_lab(b04_v)
    b03_before = _de_metrics(rgb_b03_before, b03_lab)
    band_mask_before = _hue_270_band(pre_before, b16_0, a6_0, b04_params, phase, bt709, y_scale_out)
    if not np.any(band_mask_before):
        b04_lab_h = np.degrees(np.arctan2(b04_lab[:, 2], b04_lab[:, 1])) % 360.0
        band_mask_before = np.abs(((b04_lab_h - 270.0 + 180.0) % 360.0) - 180.0) <= 20.0
    b04_before_all, b04_before_band = _b04_metrics_for_gain(
        pre_before, b16_0, a6_0, b04_params, float(base['hsl_ef_gain']),
        new_hue, phase, bt709, y_scale_out, b04_lab, band_mask_before,
    )

    if verbose:
        print(f'[Calibrate] B03 before: mean={b03_before["mean"]:.4f} '
              f'p95={b03_before["p95"]:.4f} max={b03_before["max"]:.4f}')
        print(f'[Calibrate] B04 before: mean={b04_before_all["mean"]:.4f} '
              f'p95={b04_before_all["p95"]:.4f} max={b04_before_all["max"]:.4f}')
    b16_fit, a6_fit, s1_info = _fit_body_curves(
        std_v, b03_v, b03_params, b04_v, b04_params, base, max_iter=max_iter, verbose=verbose
    )
    pre_fit = _invert_std(std_v, b16_fit, a6_fit, y_scale_in=y_scale_in)
    rgb_b03_after = forward_body(
        pre_fit, b16_fit, a6_fit,
        b03_params['cmat6'], b03_params['curve65'], b03_params['y2c5'],
        b03_params.get('sectors'),
        ef_gain=float(s1_info.get('joint_ef_gain', base['hsl_ef_gain'])),
        hue_to_hw=new_hue,
        phase_offset=phase,
        bt709_matrix=bt709,
        y_scale_out=y_scale_out,
    )
    b03_after = _de_metrics(rgb_b03_after, b03_lab)
    if verbose:
        print(f'[Calibrate] B03 after : mean={b03_after["mean"]:.4f} '
              f'p95={b03_after["p95"]:.4f} max={b03_after["max"]:.4f}')

    # ---- Stage 2: B04 gain polish + mapping validation ----
    band_mask = _hue_270_band(pre_fit, b16_fit, a6_fit, b04_params, phase, bt709, y_scale_out)
    if not np.any(band_mask):
        # fallback: widest cyan-green hue band from observed B04 Lab hue
        b04_lab_h = np.degrees(np.arctan2(b04_lab[:, 2], b04_lab[:, 1])) % 360.0
        band_mask = np.abs(((b04_lab_h - 270.0 + 180.0) % 360.0) - 180.0) <= 20.0

    gain_new, b04_after_all, b04_after_band = _search_gain(
        pre_fit, b16_fit, a6_fit, b04_params, new_hue, phase, bt709,
        y_scale_out, b04_lab, band_mask,
    )
    gain_old, old_metrics, old_band = _search_gain(
        pre_fit, b16_fit, a6_fit, b04_params, old_hue, phase, bt709,
        y_scale_out, b04_lab, band_mask,
    )
    if verbose:
        print(f'[Calibrate] B04 after : gain={gain_new:.4f} mean={b04_after_all["mean"]:.4f} '
              f'p95={b04_after_all["p95"]:.4f} max={b04_after_all["max"]:.4f}')
        print(f'[Calibrate] 270deg band: before mean={b04_before_band["mean"]:.4f} '
              f'after mean={b04_after_band["mean"]:.4f} (n={b04_after_band["count"]})')
        print(f'[Calibrate] Mapping check: new two-complement mean={b04_after_all["mean"]:.4f} '
              f'vs old inverse mean={old_metrics["mean"]:.4f}')

    calibration_metrics = {
        'patch_counts': {
            'total': int(min(len(std_arr), len(b03_arr), len(b04_arr))),
            'valid': n_valid,
            'excluded': int(min(len(std_arr), len(b03_arr), len(b04_arr))) - n_valid,
        },
        'stage1_b03': {
            'before': b03_before,
            'after': b03_after,
            'iterations': int(s1_info['iterations']),
            'residual_cost': float(s1_info['residual_cost']),
        },
        'stage2_b04': {
            'before': b04_before_all,
            'after': b04_after_all,
            'fitted_hsl_ef_gain': float(gain_new),
            'before_270_band': b04_before_band,
            'after_270_band': b04_after_band,
            'new_two_complement_mapping': {
                'best_gain': float(gain_new),
                'metrics': b04_after_all,
                'band_270': b04_after_band,
            },
            'old_inverse_mapping': {
                'best_gain': float(gain_old),
                'metrics': old_metrics,
                'band_270': old_band,
            },
            'mapping_check_passed': bool(b04_after_all['mean'] <= old_metrics['mean']),
        },
        'b03_before': b03_before,
        'b03_after': b03_after,
        'b04_before': b04_before_all,
        'b04_after': b04_after_all,
        'band_270_before': b04_before_band,
        'band_270_after': b04_after_band,
        'old_mapping_metrics': old_metrics,
        'new_mapping_metrics': b04_after_all,
        'initial_profile_id': base['profile_id'],
        'calibration_seconds': round(time.perf_counter() - t0, 3),
    }

    profile = {
        'schema_version': SCHEMA_VERSION,
        'camera': str(camera).strip(),
        'profile_id': _camera_profile_id(camera, profile_id),
        'isp': 'EXPEED 6',
        'b16_33': [float(v) for v in b16_fit],
        'a6_33': [float(v) for v in a6_fit],
        'y_scale_in': y_scale_in,
        'y_scale_out': y_scale_out,
        'hsl_hue_to_hw': [int(v) for v in new_hue],
        'hsl_ef_gain': float(gain_new),
        'hsl_phase_offset': phase,
        'hsl_max_norm': max_norm,
        'hsl_bt709_matrix': [[float(bt709[0, 0]), float(bt709[0, 1])],
                             [float(bt709[1, 0]), float(bt709[1, 1])]],
        'calibration_metrics': calibration_metrics,
    }
    return validate_body_profile(profile)


def calibrate_body(
    std_path: str | Path,
    b03_path: str | Path,
    b04_path: str | Path,
    out_path: str | Path,
    *,
    camera: str = 'Nikon Z30',
    profile_id: str | None = None,
    b03_yf4: str | Path | None = None,
    b04_yf4: str | Path | None = None,
    initial_profile=None,
    max_iter: int = 30,
    verbose: bool = True,
) -> dict:
    """CLI-level end-to-end calibration from three image files; saves profiles/<camera>.json."""
    std_p = extract_patches(std_path)
    b03_p = extract_patches(b03_path)
    b04_p = extract_patches(b04_path)
    b03_params = gp.load_probe_params(b03_yf4, 'b03')
    b04_params = gp.load_probe_params(b04_yf4, 'b04')
    if verbose:
        print(f'[Calibrate] Extracted {len(std_p)} Hald patches from STD/B03/B04 captures')
    profile = calibrate_from_patches(
        std_p, b03_p, b04_p,
        b03_params=b03_params,
        b04_params=b04_params,
        initial_profile=initial_profile,
        camera=camera,
        profile_id=profile_id,
        max_iter=max_iter,
        verbose=verbose,
    )
    saved = save_body_profile(profile, out_path)
    if verbose:
        m = profile['calibration_metrics']
        print(f'[OK] Saved body profile -> {saved}')
        print(f'     B03 mean DE00: {m["b03_before"]["mean"]:.4f} -> {m["b03_after"]["mean"]:.4f}')
        print(f'     B04 mean DE00: {m["b04_before"]["mean"]:.4f} -> {m["b04_after"]["mean"]:.4f}')
        print(f'     hsl_ef_gain  : {profile["hsl_ef_gain"]:.4f}')
    return profile


def calibrate_from_images(
    std_path: str | Path,
    b03_path: str | Path,
    b04_path: str | Path,
    out_path: str | Path,
    **kwargs,
) -> dict:
    """Alias for calibrate_body() with image-file inputs."""
    return calibrate_body(std_path, b03_path, b04_path, out_path, **kwargs)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description='Calibrate an EXPEED 6 camera body profile from STD + B03 + B04 Hald captures'
    )
    ap.add_argument('--std', required=True, help='STD Hald capture (JPG/PNG/TIF)')
    ap.add_argument('--b03', required=True, help='B03 probe Hald capture (JPG/PNG/TIF)')
    ap.add_argument('--b04', required=True, help='B04 probe Hald capture (JPG/PNG/TIF)')
    ap.add_argument('--out', required=True, help='Output body profile JSON path (e.g. profiles/z50.json)')
    ap.add_argument('--camera', default='Nikon Z30', help='Camera model string (default: "Nikon Z30")')
    ap.add_argument('--profile-id', default=None, help='Profile id (default: derived from camera model)')
    ap.add_argument('--b03-yf4', default=None, help='Optional actual B03 .YF4 probe path')
    ap.add_argument('--b04-yf4', default=None, help='Optional actual B04 .YF4 probe path')
    ap.add_argument('--base-profile', default=None, help='Optional initial body profile (default: Z30)')
    ap.add_argument('--max-iter', type=int, default=30, help='Stage-1 LM iterations (default: 30)')
    ap.add_argument('--quiet', action='store_true', help='Suppress detailed calibration report')
    args = ap.parse_args(argv)
    calibrate_body(
        args.std, args.b03, args.b04, args.out,
        camera=args.camera,
        profile_id=args.profile_id,
        b03_yf4=args.b03_yf4,
        b04_yf4=args.b04_yf4,
        initial_profile=args.base_profile,
        max_iter=args.max_iter,
        verbose=not args.quiet,
    )
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
