# SPDX-License-Identifier: LicenseRef-Z30-Direct-ISP-Community-2.0
# Copyright (c) 2026 Miku-Z (Mikuder) — Z30 Direct-ISP Community License 2.0 (see LICENSE)
"""CLI entrypoint for Z30 Direct-ISP Converter.

Default fixed-folder mode (no arguments, or via run.bat):
  - Put .NP3 files in input_np3/   -> run once to populate nx_export/
  - Export 16-bit uncompressed TIFFs in NX Studio into nx_export/
  - Run again                      -> compiles TIFFs into output_yf4/LUT01..LUT16.YF4
  - Put .cube files in input_cube/ -> compiles directly into output_yf4/

Also supports explicit CLI paths:
  python convert.py my_look.cube -o LUT01.YF4 --title "MyLook"
  python convert.py my.look.NP3 -o LUT02.YF4 --engine auto --body-profile profiles/z50.json
"""
import argparse
import hashlib
import importlib.util
import json
import subprocess
import sys
import sysconfig
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
PYDEPS = ROOT / '.pydeps'
if PYDEPS.is_dir():
    sys.path.insert(0, str(PYDEPS))
WHITEBOX_DIR = ROOT / 'whitebox'
if WHITEBOX_DIR.is_dir() and str(WHITEBOX_DIR) not in sys.path:
    sys.path.insert(0, str(WHITEBOX_DIR))


def _install_numpy_wheel_direct(target_dir: Path) -> None:
    """Download and extract a matching numpy binary wheel from PyPI without requiring pip."""
    tag = f'cp{sys.version_info.major}{sys.version_info.minor}'
    plat = sysconfig.get_platform().replace('-', '_')
    with urllib.request.urlopen('https://pypi.org/pypi/numpy/json', timeout=30) as resp:
        meta = json.loads(resp.read().decode('utf-8'))
    wheel = None
    for entry in meta.get('urls', ()):
        if entry.get('packagetype') != 'bdist_wheel':
            continue
        fn = entry.get('filename', '')
        if f'-{tag}-{tag}-' in fn and fn.endswith(f'-{plat}.whl'):
            wheel = entry
            break
    if wheel is None:
        raise RuntimeError(f'No matching PyPI numpy wheel for {tag}/{plat}')
    print(f"[Setup] Downloading {wheel['filename']} ({wheel['size'] / 1048576:.1f} MB) ...")
    with tempfile.TemporaryDirectory(prefix='z30_np_') as tmp:
        whl_path = Path(tmp) / wheel['filename']
        urllib.request.urlretrieve(wheel['url'], whl_path)
        with zipfile.ZipFile(whl_path, 'r') as zf:
            zf.extractall(target_dir)


def _ensure_numpy():
    try:
        import numpy as np
        return np
    except ModuleNotFoundError:
        print('[Setup] numpy not found; installing numpy into .pydeps/ ...')
        PYDEPS.mkdir(parents=True, exist_ok=True)
        installed = False
        last_err = None
        if importlib.util.find_spec('pip') is not None:
            try:
                subprocess.check_call([
                    sys.executable, '-m', 'pip', 'install',
                    '--only-binary=:all:', '--disable-pip-version-check',
                    '--target', str(PYDEPS), 'numpy',
                ])
                installed = True
            except Exception as exc:
                last_err = exc
        if not installed:
            try:
                _install_numpy_wheel_direct(PYDEPS)
                installed = True
            except Exception as exc:
                last_err = exc
        if not installed:
            raise RuntimeError(
                'Missing required dependency "numpy". Auto-install failed '
                f'({last_err}). Run: "{sys.executable}" -m pip install -r requirements.txt'
            ) from last_err
        if str(PYDEPS) not in sys.path:
            sys.path.insert(0, str(PYDEPS))
        import numpy as np
        return np


np = _ensure_numpy()
from z30_isp import (
    build_rgb65_isp_yf4_from_cube_text,
    evaluate_1kb_fit,
    find_nx_saveprocess,
    load_or_build_base,
    parse_cube_text,
    prepare_nx_export_folder,
    render_np3_hald_headless,
    sanitize_title,
    tiff_to_cube_text,
)
from z30_isp.body_profile import load_body_profile

ASSETS = ROOT / 'assets'
DEFAULT_BASE_NPZ = ASSETS / 'z30_std_v2_base.npz'
DEFAULT_NKSC_TPL = ASSETS / 'z30_hald_v2_template.nksc'
DEFAULT_HALD_NEF = ASSETS / 'Z30_HaldMaster_v2.NEF'

INPUT_NP3_DIR = ROOT / 'input_np3'
NX_EXPORT_DIR = ROOT / 'nx_export'
INPUT_CUBE_DIR = ROOT / 'input_cube'
OUTPUT_YF4_DIR = ROOT / 'output_yf4'


def ensure_workspace_dirs():
    for d in (INPUT_NP3_DIR, NX_EXPORT_DIR, INPUT_CUBE_DIR, OUTPUT_YF4_DIR):
        d.mkdir(parents=True, exist_ok=True)


def np3_base_id(path: Path) -> int | None:
    """Read the NP3 0x0300 record base id (0x20 = Flexible Color / 0310)."""
    try:
        data = path.read_bytes()
    except OSError:
        return None
    if data[:4] not in (b'NCP\x00', b'NP2\x00', b'NP3\x00'):
        return None
    off = 4
    while off + 8 <= len(data):
        tag = int.from_bytes(data[off:off + 4], 'big')
        off += 4
        if tag == 0:
            break
        ln = int.from_bytes(data[off:off + 4], 'big')
        off += 4
        payload = data[off:off + ln]
        off += ln
        if tag == 0x300 and len(payload) >= 2:
            return int.from_bytes(payload[:2], 'big')
    return None


def select_np3_engine(path: Path, engine: str = 'auto') -> str:
    """Return 'whitebox' or 'nx' for a given .NP3/.NCP input."""
    if engine == 'whitebox':
        return 'whitebox'
    if engine == 'nx':
        return 'nx'
    return 'whitebox' if np3_base_id(path) == 0x20 else 'nx'


def convert_np3_whitebox(src: Path, dst: Path, title: str | None, body_profile=None) -> dict:
    import np3_to_yf4 as whitebox_np3_to_yf4

    return whitebox_np3_to_yf4.convert_np3_to_yf4(
        src, dst, title=title, body_profile=body_profile,
    )


def convert_one(
    src: Path,
    out_yf4: Path,
    title: str,
    base_cache,
    save_cube: bool = False,
    saveprocess_exe: Path | None = None,
    hald_nef: Path = DEFAULT_HALD_NEF,
    nksc_tpl: Path = DEFAULT_NKSC_TPL,
    keep_tif: bool = False,
    engine: str = 'auto',
    body_profile=None,
):
    t0 = time.time()
    ext = src.suffix.lower()
    if ext in ('.np3', '.ncp'):
        chosen = select_np3_engine(src, engine)
        if chosen == 'whitebox':
            out_yf4.parent.mkdir(parents=True, exist_ok=True)
            res = convert_np3_whitebox(src, out_yf4, title, body_profile=body_profile)
            elapsed = time.time() - t0
            sha = res['sha256'][:16]
            fit = res['fit']
            print(f'[OK] {src.name} -> {out_yf4.name} (engine=whitebox, title="{title}", '
                  f'{res["bytes"]} B, sha256={sha}..., {elapsed:.1f}s)')
            print(f'     1KB-HW-fit holdout DE2000: w_mean={fit.get("holdout_de2000_wmean", 0.0):.3f}, '
                  f'P95={fit.get("holdout_de2000_p95", 0.0):.3f}, '
                  f'gray={fit.get("holdout_gray_de2000", 0.0):.3f}')
            return
        if saveprocess_exe is None:
            raise RuntimeError(f'Cannot compile {src.name} directly without NX Studio SaveProcess.exe')
        t_nx = time.time()
        if keep_tif:
            tif_path = NX_EXPORT_DIR / f'{sanitize_title(src.stem).replace(" ", "_")}.TIF'
            render_np3_hald_headless(src, tif_path, hald_nef, nksc_tpl, saveprocess_exe)
            print(f'  [NX Headless] {src.name} -> {tif_path.name} ({time.time() - t_nx:.1f}s)')
            cube_text, cube33, holdout_str = tiff_to_cube_text(tif_path, title, base_cache)
        else:
            with tempfile.TemporaryDirectory(prefix='z30_tif_') as tmp:
                tif_path = Path(tmp) / 'hald.TIF'
                render_np3_hald_headless(src, tif_path, hald_nef, nksc_tpl, saveprocess_exe)
                print(f'  [NX Headless] {src.name} rendered 16-bit TIFF ({time.time() - t_nx:.1f}s)')
                cube_text, cube33, holdout_str = tiff_to_cube_text(tif_path, title, base_cache)
        if save_cube:
            out_yf4.with_suffix('.cube').write_text(cube_text, encoding='utf-8')
    elif ext in ('.tif', '.tiff'):
        cube_text, cube33, holdout_str = tiff_to_cube_text(src, title, base_cache)
        if save_cube:
            out_yf4.with_suffix('.cube').write_text(cube_text, encoding='utf-8')
    elif ext == '.cube':
        cube_text = src.read_text(encoding='utf-8-sig')
        sz, rows = parse_cube_text(cube_text)
        cube33 = np.asarray(rows, dtype=np.float64).reshape(sz, sz, sz, 3)
        holdout_str = 'n/a (.cube)'
    else:
        raise ValueError(f'Unsupported input: {src.name} (expected .NP3, .TIF, or .cube)')

    out_yf4.parent.mkdir(parents=True, exist_ok=True)
    build_rgb65_isp_yf4_from_cube_text(
        cube_text, out_yf4, title=title, source=src.name, body_profile=body_profile,
    )
    sha = hashlib.sha256(out_yf4.read_bytes()).hexdigest()[:16]
    de_w, de_med, de_p95 = evaluate_1kb_fit(out_yf4, cube33, body_profile=body_profile)
    elapsed = time.time() - t0
    print(f'[OK] {src.name} -> {out_yf4.name} (title="{title}", {out_yf4.stat().st_size} B, sha256={sha}..., {elapsed:.1f}s)')
    print(f'     LUT holdout DE2000: {holdout_str} | 1 KiB HW fit DE2000: w_mean={de_w:.2f}, med={de_med:.2f}, p95={de_p95:.2f}')


def run_batch(
    files: list[Path],
    out_dir: Path,
    slots: bool,
    start_slot: int,
    title_prefix: str,
    base_cache,
    save_cube: bool,
    saveprocess_exe: Path | None = None,
    hald_nef: Path = DEFAULT_HALD_NEF,
    nksc_tpl: Path = DEFAULT_NKSC_TPL,
    keep_tif: bool = False,
    engine: str = 'auto',
    body_profile=None,
):
    out_dir.mkdir(parents=True, exist_ok=True)
    slot = start_slot
    for src in files:
        title = sanitize_title(src.stem, title_prefix)
        if slots:
            if slot > 16:
                print(f'[WARN] Exceeded 16 LUT slots, skipping {src.name}')
                break
            out_yf4 = out_dir / f'LUT{slot:02d}.YF4'
            slot += 1
        else:
            out_yf4 = out_dir / (src.stem.rstrip('_') + '_1KB.YF4')
        convert_one(
            src, out_yf4, title, base_cache,
            save_cube=save_cube,
            saveprocess_exe=saveprocess_exe,
            hald_nef=hald_nef,
            nksc_tpl=nksc_tpl,
            keep_tif=keep_tif,
            engine=engine,
            body_profile=body_profile,
        )
    print(f'\nDone! Outputs saved in: {out_dir}')


def run_default_workspace(args, saveprocess_exe: Path | None):
    """Fixed-folder mode: whitebox Flexible Color + headless/legacy NX + .cube compilation."""
    ensure_workspace_dirs()
    tifs = sorted(p for p in NX_EXPORT_DIR.iterdir() if p.is_file() and p.suffix.lower() in ('.tif', '.tiff'))
    cubes = sorted(p for p in INPUT_CUBE_DIR.iterdir() if p.is_file() and p.suffix.lower() == '.cube')
    np3s = sorted(p for p in INPUT_NP3_DIR.iterdir() if p.is_file() and p.suffix.lower() in ('.np3', '.ncp'))
    body_profile = getattr(args, 'body_profile_data', None)

    whitebox_np3 = [p for p in np3s if select_np3_engine(p, args.engine) == 'whitebox']
    nx_np3 = [p for p in np3s if p not in whitebox_np3]

    headless_np3 = []
    manual_nx_np3 = []
    if nx_np3:
        if saveprocess_exe is not None and not tifs:
            print(f'[Mode] One-click headless NX Studio export via {saveprocess_exe}')
            headless_np3 = nx_np3
        else:
            manual_nx_np3 = nx_np3

    if tifs:
        direct_targets = tifs + cubes + whitebox_np3
    else:
        direct_targets = whitebox_np3 + ((cubes + headless_np3) if headless_np3 else cubes)
    all_targets = direct_targets if not headless_np3 else whitebox_np3 + cubes + headless_np3
    if tifs and headless_np3:
        all_targets = tifs + cubes + whitebox_np3 + headless_np3

    if all_targets:
        need_base = any(f.suffix.lower() in ('.tif', '.tiff') for f in all_targets) or any(
            f.suffix.lower() in ('.np3', '.ncp') and select_np3_engine(f, args.engine) == 'nx'
            for f in all_targets
        )
        base_cache = load_or_build_base(args.base_npz, args.base_tif) if need_base else None
        run_batch(
            all_targets, args.output or OUTPUT_YF4_DIR, True, args.start_slot, args.title_prefix,
            base_cache, args.save_cube, saveprocess_exe=saveprocess_exe,
            hald_nef=args.hald_nef, nksc_tpl=args.nksc_tpl, keep_tif=args.keep_tif,
            engine=args.engine, body_profile=body_profile,
        )

    if manual_nx_np3:
        prepare_nx_export_folder(manual_nx_np3, NX_EXPORT_DIR, args.hald_nef, args.nksc_tpl)
        return

    if all_targets:
        return

    print('Nothing to process yet:')
    print(f'  - Put .NP3 files into  : {INPUT_NP3_DIR}')
    print(f'  - Or .cube files into  : {INPUT_CUBE_DIR}')
    print(f'  - Exported TIFFs go in : {NX_EXPORT_DIR}')
    print(f'  - Outputs appear in    : {OUTPUT_YF4_DIR}')


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('inputs', nargs='*', type=Path, help='Optional input .NP3/.TIF/.cube files or folders (omit for fixed-folder mode)')
    parser.add_argument('-o', '--output', type=Path, default=None, help='Output .YF4 file or output directory')
    parser.add_argument('--base-tif', type=Path, default=None, help='Standard v2_std_.TIF to rebuild assets/z30_std_v2_base.npz')
    parser.add_argument('--base-npz', type=Path, default=DEFAULT_BASE_NPZ, help='Cached Standard Hald reference (.npz)')
    parser.add_argument('--hald-nef', type=Path, default=DEFAULT_HALD_NEF, help='Master Z30_HaldMaster_v2.NEF path')
    parser.add_argument('--nksc-tpl', type=Path, default=DEFAULT_NKSC_TPL, help='NX Studio .nksc template path')
    parser.add_argument('--title', default=None, help='Custom ASCII title for single-file mode')
    parser.add_argument('--title-prefix', default='', help='Optional prefix for batch titles')
    parser.add_argument('--slots', action='store_true', help='Auto-name outputs as LUT01.YF4 .. LUT16.YF4')
    parser.add_argument('--start-slot', type=int, default=1, help='Starting LUT slot number (1..16)')
    parser.add_argument('--save-cube', action='store_true', help='Also save intermediate 33^3 .cube file')
    parser.add_argument('--nx-saveprocess', type=Path, default=None, help='Path to Nikon NX Studio SaveProcess.exe for headless .NP3 rendering')
    parser.add_argument('--manual-nx', action='store_true', help='Force manual nx_export/ workflow instead of headless SaveProcess.exe')
    parser.add_argument('--keep-tif', action='store_true', help='Keep intermediate headless-rendered 16-bit TIFFs in nx_export/')
    parser.add_argument('--engine', choices=['auto', 'whitebox', 'nx'], default='auto',
                        help='NP3 engine: auto (FC 0310/0x20 -> whitebox, legacy -> NX), whitebox, or nx (default: auto)')
    parser.add_argument('--body-profile', default=None,
                        help='EXPEED 6 body hardware profile JSON path or id (e.g. z30)')
    args = parser.parse_args()
    body_profile_data = load_body_profile(args.body_profile) if args.body_profile else None
    args.body_profile_data = body_profile_data

    saveprocess_exe = None if args.manual_nx else find_nx_saveprocess(args.nx_saveprocess)

    if args.base_tif is not None and not args.inputs:
        load_or_build_base(args.base_npz, args.base_tif)
        return

    if not args.inputs:
        run_default_workspace(args, saveprocess_exe)
        return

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

    manual_nx_np3 = []
    if np3_files:
        whitebox_np3 = [p for p in np3_files if select_np3_engine(p, args.engine) == 'whitebox']
        nx_np3 = [p for p in np3_files if p not in whitebox_np3]
        files.extend(whitebox_np3)
        if nx_np3:
            if saveprocess_exe is None:
                manual_nx_np3 = nx_np3
            else:
                print(f'[Mode] One-click headless NX Studio export via {saveprocess_exe}')
                files.extend(nx_np3)

    if not files and manual_nx_np3:
        prepare_nx_export_folder(manual_nx_np3, args.output or NX_EXPORT_DIR, args.hald_nef, args.nksc_tpl)
        return

    if not files:
        raise ValueError('No .NP3, .TIF, or .cube files found.')

    need_base = any(f.suffix.lower() in ('.tif', '.tiff') for f in files) or any(
        f.suffix.lower() in ('.np3', '.ncp') and select_np3_engine(f, args.engine) == 'nx'
        for f in files
    )
    base_cache = load_or_build_base(args.base_npz, args.base_tif) if need_base else None

    if len(files) == 1 and not args.slots and (args.output is None or args.output.suffix.lower() == '.yf4'):
        src = files[0]
        out_yf4 = args.output if args.output is not None else (OUTPUT_YF4_DIR / (src.stem.rstrip('_') + '_1KB.YF4'))
        title = args.title if args.title else sanitize_title(src.stem, args.title_prefix)
        convert_one(
            src, out_yf4, title, base_cache,
            save_cube=args.save_cube, saveprocess_exe=saveprocess_exe,
            hald_nef=args.hald_nef, nksc_tpl=args.nksc_tpl, keep_tif=args.keep_tif,
            engine=args.engine, body_profile=body_profile_data,
        )
        if manual_nx_np3:
            prepare_nx_export_folder(manual_nx_np3, NX_EXPORT_DIR, args.hald_nef, args.nksc_tpl)
        return

    run_batch(
        files, args.output or OUTPUT_YF4_DIR, args.slots, args.start_slot, args.title_prefix,
        base_cache, args.save_cube, saveprocess_exe=saveprocess_exe,
        hald_nef=args.hald_nef, nksc_tpl=args.nksc_tpl, keep_tif=args.keep_tif,
        engine=args.engine, body_profile=body_profile_data,
    )
    if manual_nx_np3:
        prepare_nx_export_folder(manual_nx_np3, NX_EXPORT_DIR, args.hald_nef, args.nksc_tpl)


if __name__ == '__main__':
    main()
