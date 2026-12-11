"""NX Studio .nksc sidecar generation for batch .NP3 rendering (plain file copy, no links)."""
import base64
import re
import shutil
from pathlib import Path


def sanitize_title(stem: str, prefix: str = '') -> str:
    """Clean filename stem into an ASCII Z30 HUD title (<= 31 chars)."""
    clean = re.sub(r'_+$', '', stem)
    clean = re.sub(r'^\d{2}_(?=.)', '', clean)
    clean = re.sub(r'[^A-Za-z0-9_\-\. ]+', '', clean).strip()
    if not clean:
        clean = 'DirectISP'
    if prefix:
        clean = f'{prefix}{clean}'
    return clean[:31]


def inject_np3_into_nksc(template_xml: str, np3_bytes: bytes) -> str:
    """Inject raw .NP3 bytes into an NX Studio .nksc sidecar template."""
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


def prepare_nx_export_folder(np3_files: list[Path], export_dir: Path, hald_nef: Path, nksc_tpl: Path):
    """Copy master Hald NEF + generate pre-applied .nksc sidecars into export_dir."""
    if not hald_nef.is_file():
        raise FileNotFoundError(f'Missing master Hald NEF: {hald_nef}')
    if not nksc_tpl.is_file():
        raise FileNotFoundError(f'Missing .nksc template: {nksc_tpl}')

    tpl_xml = nksc_tpl.read_text(encoding='utf-8')
    nksc_dir = export_dir / 'NKSC_PARAM'
    nksc_dir.mkdir(parents=True, exist_ok=True)

    # Clear stale .NEF / .nksc from previous runs so NX Studio only shows current batch
    for old_nef in export_dir.glob('*.NEF'):
        old_nef.unlink()
    for old_nksc in nksc_dir.glob('*.nksc'):
        old_nksc.unlink()

    for idx, np3_path in enumerate(np3_files, 1):
        np3_bytes = np3_path.read_bytes()
        safe_stem = sanitize_title(np3_path.stem).replace(' ', '_')
        nef_name = f'{idx:02d}_{safe_stem}.NEF'
        shutil.copy2(hald_nef, export_dir / nef_name)
        nksc_xml = inject_np3_into_nksc(tpl_xml, np3_bytes)
        (nksc_dir / f'{nef_name}.nksc').write_text(nksc_xml, encoding='utf-8')
        print(f'  [{idx:02d}] {np3_path.name} -> {nef_name}')

    print(f'\n[Ready] Prepared {len(np3_files)} recipes in: {export_dir}')
    print('Next step:')
    print(f'  1. Open {export_dir} in NX Studio')
    print('  2. Ctrl+A -> Ctrl+E -> 16-bit uncompressed TIFF into the same folder')
    print('  3. Run convert.py / run.bat again to generate LUT01..LUT16.YF4 in output_yf4/')
