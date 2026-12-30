#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-Z30-Direct-ISP-Community-2.0
# Copyright (c) 2026 Miku-Z (Mikuder) — Z30 Direct-ISP Community License 2.0 (see LICENSE)
"""Convert Nikon Flexible Color (.NP3, Base 0x20) presets to standard .cube 3D LUTs.

Supports single-file and batch directory conversion using the pure-Python/NumPy
white-box Flexible Color engine (whitebox_fc.py) with selectable LUT grid size
(e.g. 17, 33, 65).

Examples:
    python np3_to_cube.py "Hidamari_Haruka.NP3"
    python np3_to_cube.py "Hidamari_Haruka.NP3" -o "Hidamari_65.cube" --size 65
    python np3_to_cube.py "./presets/" -o "./luts/" --size 33
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path
from typing import Iterable, Tuple

import numpy as np

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))
import whitebox_fc as wb


def make_lut_grid(size: int) -> np.ndarray:
    """Build standard .cube BGR-major (R fastest) float64 grid of shape (N, N, N, 3)."""
    if size < 2:
        raise ValueError(f"LUT size must be >= 2, got {size}")
    v = np.linspace(0.0, 1.0, size, dtype=np.float64)
    b, g, r = np.meshgrid(v, v, v, indexing="ij")
    return np.stack([r, g, b], axis=-1)


def convert_np3_to_cube(
    np3_path: Path,
    out_path: Path,
    *,
    size: int = 33,
    title: str | None = None,
    apply_cam2nx: bool = False,
    profile: str = "z30",
    cml_mode: str = "d50_matrix",
    assets=None,
    disable_nonfc: bool = False,
) -> Tuple[Path, float, np.ndarray]:
    """Convert one .NP3 file to a .cube file and return (out_path, elapsed_s, lut_array)."""
    t0 = time.perf_counter()
    if not wb.is_flexible_color_np3(np3_path):
        raise ValueError(f"Not a Flexible Color (Base 0x20) NP3 preset: {np3_path}")

    a = assets if assets is not None else wb.load_assets()
    grid = make_lut_grid(size)
    eval_pts = wb.apply_scalar_cam2nx(grid) if apply_cam2nx else grid
    flat = eval_pts.reshape(-1, 3)

    out = wb.whitebox_render(
        str(np3_path),
        flat,
        assets=a,
        profile=profile,
        cml_mode=cml_mode,
        disable_nonfc=disable_nonfc,
        mode="disabled" if disable_nonfc else "default",
    )
    lut = np.clip(out, 0.0, 1.0).reshape(size, size, size, 3)
    lut_title = title if title is not None else np3_path.stem
    cube_text = wb.cube_text_from_array(lut, title=lut_title)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(cube_text, encoding="utf-8", newline="\n")
    return out_path, time.perf_counter() - t0, lut


def _iter_np3_inputs(input_path: Path) -> Iterable[Path]:
    if input_path.is_file():
        return [input_path]
    if input_path.is_dir():
        return sorted(
            p for p in input_path.iterdir()
            if p.is_file() and p.suffix.lower() == ".np3"
        )
    raise FileNotFoundError(f"Input path not found: {input_path}")


def build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="White-box Nikon Flexible Color (.NP3) to .cube 3D LUT converter."
    )
    p.add_argument(
        "input",
        type=Path,
        help="Input .NP3 file or directory containing .NP3 files.",
    )
    p.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        help="Output .cube file (for single file) or output directory (for batch mode).",
    )
    p.add_argument(
        "--size",
        type=int,
        default=33,
        help="3D LUT grid size N (N^3 points, common values: 17, 33, 65; default: 33).",
    )
    p.add_argument(
        "--title",
        type=str,
        default=None,
        help="Optional TITLE header in .cube (single-file mode; defaults to file stem).",
    )
    p.add_argument(
        "--cml-mode",
        choices=("d50_matrix", "cml10_exact"),
        default="d50_matrix",
        help="Lab16->sRGB transform mode (default: d50_matrix).",
    )
    p.add_argument(
        "--profile",
        choices=("z30", "d3s"),
        default="z30",
        help="CLUT kernel profile (default: z30).",
    )
    p.add_argument(
        "--apply-cam2nx",
        action="store_true",
        help="Apply scalar cam2nx pre-mapping (off by default for camera-Standard input).",
    )
    p.add_argument(
        "--disable-nonfc",
        action="store_true",
        help="Disable Phase-5 non-FC TLV handling and guards.",
    )
    p.add_argument(
        "--assets",
        type=Path,
        default=None,
        help="Optional path to kaiji_fc_assets.npz.",
    )
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)
    inp: Path = args.input

    try:
        files = list(_iter_np3_inputs(inp))
    except FileNotFoundError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2

    if not files:
        print(f"No .NP3 files found in {inp}", file=sys.stderr)
        return 1

    assets = wb.load_assets(args.assets)
    is_batch = inp.is_dir()
    ok_count = 0
    skip_count = 0

    for np3_file in files:
        if is_batch:
            out_dir = args.output if args.output is not None else inp
            out_file = out_dir / f"{np3_file.stem}.cube"
            item_title = None
        else:
            if args.output is None:
                out_file = np3_file.with_suffix(".cube")
            elif args.output.exists() and args.output.is_dir():
                out_file = args.output / f"{np3_file.stem}.cube"
            else:
                out_file = args.output
            item_title = args.title

        try:
            written, dt, _ = convert_np3_to_cube(
                np3_file,
                out_file,
                size=args.size,
                title=item_title,
                apply_cam2nx=args.apply_cam2nx,
                profile=args.profile,
                cml_mode=args.cml_mode,
                assets=assets,
                disable_nonfc=args.disable_nonfc,
            )
            ok_count += 1
            print(
                f"[OK] {np3_file.name} -> {written} "
                f"({args.size}^3, {dt:.2f}s)"
            )
        except ValueError as e:
            skip_count += 1
            print(f"[SKIP] {np3_file.name}: {e}", file=sys.stderr)

    if is_batch:
        print(f"Done: {ok_count} converted, {skip_count} skipped.")
    return 0 if ok_count > 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
