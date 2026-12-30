# SPDX-License-Identifier: LicenseRef-Z30-Direct-ISP-Community-2.0
# Copyright (c) 2026 Miku-Z (Mikuder) — Z30 Direct-ISP Community License 2.0 (see LICENSE)
"""EXPEED 6 camera body hardware calibration profile loader/validator."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

SCHEMA_VERSION = 1
PROFILES_DIR = Path(__file__).resolve().parent.parent / "profiles"
Z30_BT709_MATRIX = ((1.890188, 0.212685), (0.118188, 1.614685))


@dataclass(frozen=True)
class ResolvedBody:
    """Validated body profile with NumPy tables ready for the forward models."""

    profile: dict
    b16_33: tuple
    a6_33: tuple
    b16_x: np.ndarray
    b16_y: np.ndarray
    a6_g: np.ndarray
    hue_to_hw: np.ndarray
    ef_gain: float
    phase_offset: float
    max_norm: float
    bt709_matrix: np.ndarray
    y_scale_in: float
    y_scale_out: float


def _to_float_list(values, name: str, length: int | None = None):
    try:
        arr = np.asarray(values, dtype=np.float64).reshape(-1)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a numeric sequence") from exc
    if length is not None and arr.size != length:
        raise ValueError(f"{name} expected {length} values, got {arr.size}")
    if not np.all(np.isfinite(arr)):
        raise ValueError(f"{name} contains non-finite values")
    return [float(v) for v in arr]


def validate_body_profile(profile: dict) -> dict:
    """Validate a body profile dict and return a normalized JSON-ready copy."""
    if not isinstance(profile, dict):
        raise ValueError("body profile must be a JSON object/dict")

    required = (
        "schema_version", "camera", "profile_id", "isp", "b16_33", "a6_33",
        "y_scale_in", "y_scale_out", "hsl_hue_to_hw", "hsl_ef_gain",
        "hsl_phase_offset", "hsl_max_norm", "hsl_bt709_matrix",
    )
    missing = [k for k in required if k not in profile]
    if missing:
        raise ValueError(f"body profile missing required field(s): {', '.join(missing)}")

    schema_version = profile["schema_version"]
    if isinstance(schema_version, bool) or not isinstance(schema_version, int) or schema_version != SCHEMA_VERSION:
        raise ValueError(f"unsupported schema_version: {schema_version!r} (expected {SCHEMA_VERSION})")

    for key in ("camera", "profile_id", "isp"):
        val = profile[key]
        if not isinstance(val, str) or not val.strip():
            raise ValueError(f"{key} must be a non-empty string")

    b16 = _to_float_list(profile["b16_33"], "b16_33", 33)
    b16_arr = np.asarray(b16, dtype=np.float64)
    if b16_arr[0] < -1e-6 or b16_arr[0] > 1e-6:
        raise ValueError("b16_33 must be anchored at 0.0")
    if b16_arr[-1] < 1.0 - 1e-6 or b16_arr[-1] > 1.0 + 1e-6:
        raise ValueError("b16_33 must be anchored at 1.0")
    if np.any(b16_arr < -1e-6) or np.any(b16_arr > 1.0 + 1e-6):
        raise ValueError("b16_33 values must lie within [0, 1]")
    if np.any(np.diff(b16_arr) < -1e-9):
        raise ValueError("b16_33 must be monotonically non-decreasing")
    b16 = [min(1.0, max(0.0, float(v))) for v in b16]
    b16[0] = 0.0
    b16[-1] = 1.0

    a6 = _to_float_list(profile["a6_33"], "a6_33", 33)
    if any(v <= 0.0 for v in a6):
        raise ValueError("a6_33 values must be positive")

    y_scale_in = float(profile["y_scale_in"])
    y_scale_out = float(profile["y_scale_out"])
    if not np.isfinite(y_scale_in) or y_scale_in <= 0.0:
        raise ValueError("y_scale_in must be a positive finite number")
    if not np.isfinite(y_scale_out) or y_scale_out <= 0.0:
        raise ValueError("y_scale_out must be a positive finite number")

    hue = profile["hsl_hue_to_hw"]
    if not isinstance(hue, (list, tuple)):
        raise ValueError("hsl_hue_to_hw must be a list of 32 integers")
    if len(hue) != 32:
        raise ValueError(f"hsl_hue_to_hw expected 32 entries, got {len(hue)}")
    hue_norm = []
    for v in hue:
        if isinstance(v, bool) or not isinstance(v, (int, np.integer)):
            raise ValueError("hsl_hue_to_hw entries must be integers")
        hue_norm.append(int(v))
    if sorted(hue_norm) != list(range(32)):
        raise ValueError("hsl_hue_to_hw must be a permutation of 0..31")

    ef_gain = float(profile["hsl_ef_gain"])
    phase_offset = float(profile["hsl_phase_offset"])
    max_norm = float(profile["hsl_max_norm"])
    if not np.isfinite(ef_gain) or ef_gain <= 0.0:
        raise ValueError("hsl_ef_gain must be a positive finite number")
    if not np.isfinite(phase_offset):
        raise ValueError("hsl_phase_offset must be finite")
    if not np.isfinite(max_norm) or max_norm <= 0.0:
        raise ValueError("hsl_max_norm must be a positive finite number")

    matrix = profile["hsl_bt709_matrix"]
    try:
        m = np.asarray(matrix, dtype=np.float64)
    except (TypeError, ValueError) as exc:
        raise ValueError("hsl_bt709_matrix must be a 2x2 numeric matrix") from exc
    if m.shape != (2, 2) or not np.all(np.isfinite(m)):
        raise ValueError("hsl_bt709_matrix must be a finite 2x2 matrix")

    out = dict(profile)
    out.update({
        "schema_version": SCHEMA_VERSION,
        "camera": profile["camera"].strip(),
        "profile_id": profile["profile_id"].strip(),
        "isp": profile["isp"].strip(),
        "b16_33": b16,
        "a6_33": a6,
        "y_scale_in": y_scale_in,
        "y_scale_out": y_scale_out,
        "hsl_hue_to_hw": hue_norm,
        "hsl_ef_gain": ef_gain,
        "hsl_phase_offset": phase_offset,
        "hsl_max_norm": max_norm,
        "hsl_bt709_matrix": [[float(m[0, 0]), float(m[0, 1])], [float(m[1, 0]), float(m[1, 1])]],
    })
    return out


def default_z30_profile() -> dict:
    """Return the built-in verified Nikon Z30 EXPEED 6 calibration profile."""
    from . import compiler as ic

    return {
        "schema_version": SCHEMA_VERSION,
        "camera": "Nikon Z30",
        "profile_id": "z30",
        "isp": "EXPEED 6",
        "b16_33": [float(v) for v in ic.Z30_STD_B16_33],
        "a6_33": [float(v) for v in ic.Z30_STD_A6_33],
        "y_scale_in": float(ic.Z30_STD_Y_SCALE_IN),
        "y_scale_out": float(ic.Z30_STD_Y_SCALE_OUT),
        "hsl_hue_to_hw": [int(v) for v in ic.HSL_HUE_TO_HW],
        "hsl_ef_gain": float(ic.HSL_EF_GAIN),
        "hsl_phase_offset": float(ic.HSL_PHASE_OFFSET),
        "hsl_max_norm": float(ic.HSL_MAX_NORM),
        "hsl_bt709_matrix": [
            [float(ic.HSL_BT709_MATRIX[0][0]), float(ic.HSL_BT709_MATRIX[0][1])],
            [float(ic.HSL_BT709_MATRIX[1][0]), float(ic.HSL_BT709_MATRIX[1][1])],
        ],
    }


def _resolve_profile_path(path_or_id, profiles_dir=None) -> Path:
    if isinstance(path_or_id, Path):
        p = path_or_id
        if p.is_file():
            return p
        name = p.name
    else:
        name = str(path_or_id)
        p = Path(name)
        if p.is_file():
            return p
    search_dirs = [Path(profiles_dir)] if profiles_dir is not None else [PROFILES_DIR]
    candidates = [p]
    for d in search_dirs:
        if name.lower().endswith(".json"):
            candidates.append(d / name)
        else:
            candidates.append(d / f"{name}.json")
            candidates.append(d / name)
    for cand in candidates:
        if cand.is_file():
            return cand
    raise FileNotFoundError(
        f"body profile not found: {path_or_id!r} (searched {', '.join(str(c) for c in candidates)})"
    )


def load_body_profile(path_or_id=None, profiles_dir=None) -> dict:
    """Load, validate and return a body profile by JSON path or short id (e.g. 'z30')."""
    if path_or_id is None:
        return validate_body_profile(default_z30_profile())
    if isinstance(path_or_id, dict):
        return validate_body_profile(path_or_id)
    if isinstance(path_or_id, ResolvedBody):
        return dict(path_or_id.profile)
    path = _resolve_profile_path(path_or_id, profiles_dir=profiles_dir)
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid body profile JSON {path}: {exc}") from exc
    return validate_body_profile(data)


def _json_safe(value):
    if isinstance(value, np.ndarray):
        return [_json_safe(v) for v in value.tolist()]
    if isinstance(value, np.generic):
        return _json_safe(value.item())
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    if isinstance(value, bool) or value is None or isinstance(value, str):
        return value
    if isinstance(value, int):
        return int(value)
    if isinstance(value, float):
        if not np.isfinite(value):
            raise ValueError("cannot serialize non-finite float into body profile JSON")
        return float(value)
    return value


def save_body_profile(profile: dict, path, profiles_dir=None) -> Path:
    """Validate and write a body profile as UTF-8 (no BOM) JSON."""
    normalized = validate_body_profile(profile)
    base_dir = Path(profiles_dir) if profiles_dir is not None else PROFILES_DIR
    if path is None:
        target = base_dir / f"{normalized['profile_id']}.json"
    else:
        target = Path(path)
        if target.parent == Path(".") and target.suffix == "":
            target = base_dir / f"{target.name}.json"
        elif target.suffix == "":
            target = target.with_suffix(".json")
    target.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(_json_safe(normalized), ensure_ascii=False, indent=2) + "\n"
    target.write_text(text, encoding="utf-8")
    return target


_DEFAULT_RESOLVED = None


def resolve_body_profile(body_profile=None) -> ResolvedBody:
    """Resolve None/path/id/dict/ResolvedBody into a cached ResolvedBody context."""
    if isinstance(body_profile, ResolvedBody):
        return body_profile
    profile = load_body_profile(body_profile) if body_profile is not None else validate_body_profile(default_z30_profile())
    b16 = np.asarray(profile["b16_33"], dtype=np.float64)
    a6 = np.asarray(profile["a6_33"], dtype=np.float64)
    return ResolvedBody(
        profile=profile,
        b16_33=tuple(float(v) for v in b16),
        a6_33=tuple(float(v) for v in a6),
        b16_x=np.linspace(0.0, 1.0, len(b16)),
        b16_y=b16,
        a6_g=a6,
        hue_to_hw=np.asarray(profile["hsl_hue_to_hw"], dtype=np.int32),
        ef_gain=float(profile["hsl_ef_gain"]),
        phase_offset=float(profile["hsl_phase_offset"]),
        max_norm=float(profile["hsl_max_norm"]),
        bt709_matrix=np.asarray(profile["hsl_bt709_matrix"], dtype=np.float64),
        y_scale_in=float(profile["y_scale_in"]),
        y_scale_out=float(profile["y_scale_out"]),
    )
