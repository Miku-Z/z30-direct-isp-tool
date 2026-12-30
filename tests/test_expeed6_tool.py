# SPDX-License-Identifier: LicenseRef-Z30-Direct-ISP-Community-2.0
# Copyright (c) 2026 Miku-Z (Mikuder) — Z30 Direct-ISP Community License 2.0 (see LICENSE)
"""Regression and end-to-end tests for the EXPEED 6 universal body upgrade."""
import copy
import hashlib
import json
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from z30_isp import compiler as ic
from z30_isp import body_profile as bp
from z30_isp import hald
from calibrate import generate_probes as gp
from calibrate import calibrate_body as cb
import whitebox.np3_to_yf4 as wy


def _tempdir():
    return tempfile.TemporaryDirectory(prefix='_z30_test_', dir=str(ROOT / 'tests'))


def _identity_cube(size=2):
    lines = [f'LUT_3D_SIZE {size}']
    for b in np.linspace(0.0, 1.0, size):
        for g in np.linspace(0.0, 1.0, size):
            for r in np.linspace(0.0, 1.0, size):
                lines.append(f'{r:.6f} {g:.6f} {b:.6f}')
    return '\n'.join(lines) + '\n'


def _gray_cube():
    lines = ['LUT_3D_SIZE 3']
    for b in np.linspace(0.0, 1.0, 3):
        for g in np.linspace(0.0, 1.0, 3):
            for r in np.linspace(0.0, 1.0, 3):
                v = ((r + g + b) / 3.0) ** 1.8
                lines.append(f'{v:.6f} {v:.6f} {v:.6f}')
    return '\n'.join(lines) + '\n'


class TestCompilerExpeed6Mapping(unittest.TestCase):
    def test_hsl_two_complement_table_and_phase(self):
        expected = (
            8, 25, 26, 27, 28, 29, 30, 31,
            24, 23, 22, 21, 20, 19, 18, 17,
            0, 1, 2, 3, 4, 5, 6, 7,
            16, 15, 14, 13, 12, 11, 10, 9,
        )
        self.assertEqual(tuple(ic.HSL_HUE_TO_HW), expected)
        self.assertEqual((ic.HSL_HUE_TO_HW[0], ic.HSL_HUE_TO_HW[8],
                          ic.HSL_HUE_TO_HW[16], ic.HSL_HUE_TO_HW[24]), (8, 24, 0, 16))
        self.assertEqual(ic.HSL_PHASE_OFFSET, 0.0)
        self.assertEqual(tuple(wy.HSL_HUE_TO_HW), expected)
        self.assertEqual(wy.HSL_PHASE_OFFSET, 0.0)

    def test_hsl_sector_index_continuity_and_neutral_safety(self):
        angles = np.radians(np.linspace(0.2, 359.8, 720))
        cb = np.cos(angles)
        cr = np.sin(angles)
        h0, h1, fr = ic._hsl_sector_index(cb, cr)
        self.assertTrue(np.all(h1 == (h0 + 1) % 32))
        self.assertTrue(np.all((fr >= 0.0) & (fr <= 1.0)))
        hpos = (h0.astype(np.float64) + fr) % 32.0
        unwrapped = np.unwrap(hpos * (2.0 * np.pi / 32.0)) * (32.0 / (2.0 * np.pi))
        steps = np.diff(unwrapped)
        self.assertGreater(steps.min(), -0.05)
        self.assertLess(steps.max(), 0.35)
        self.assertGreater(unwrapped[-1] - unwrapped[0], 31.5)

        h0n, h1n, frn = ic._hsl_sector_index(
            np.array([0.0, 1e-15, -1e-15]), np.array([0.0, 1e-15, -1e-15])
        )
        self.assertTrue(np.all(np.isfinite(frn)))
        self.assertEqual(int(h0n[0]), 0)
        self.assertEqual(int(h1n[0]), 1)
        self.assertEqual(float(frn[0]), 0.0)

        # Four BT.709 colour-difference axes map to hardware sectors (8, 24, 0, 16).
        mat = np.asarray(ic.HSL_BT709_MATRIX, dtype=np.float64)
        inv = np.linalg.inv(mat)
        for axis, expected_hw in (
            (np.array([1.0, 0.0]), 8),
            (np.array([0.0, 1.0]), 24),
            (np.array([-1.0, 0.0]), 0),
            (np.array([0.0, -1.0]), 16),
        ):
            cb_v, cr_v = inv @ axis
            h0v, _h1v, _frv = ic._hsl_sector_index(np.array([cb_v]), np.array([cr_v]))
            self.assertEqual(ic.HSL_HUE_TO_HW[int(h0v[0]) % 32], expected_hw)


class TestBodyProfile(unittest.TestCase):
    def test_default_profile_matches_z30_json(self):
        default = bp.default_z30_profile()
        loaded = bp.load_body_profile('z30')
        file_loaded = bp.load_body_profile(ROOT / 'profiles' / 'z30.json')
        self.assertEqual(loaded, file_loaded)
        self.assertEqual(loaded['schema_version'], 1)
        self.assertEqual(loaded['camera'], 'Nikon Z30')
        self.assertEqual(loaded['profile_id'], 'z30')
        self.assertEqual(loaded['isp'], 'EXPEED 6')
        self.assertEqual(loaded['b16_33'], default['b16_33'])
        self.assertEqual(loaded['a6_33'], default['a6_33'])
        self.assertEqual(loaded['y_scale_in'], 1.0)
        self.assertEqual(loaded['y_scale_out'], 1.0)
        self.assertEqual(loaded['hsl_hue_to_hw'], [8, 25, 26, 27, 28, 29, 30, 31, 24, 23,
                                                       22, 21, 20, 19, 18, 17, 0, 1, 2, 3,
                                                       4, 5, 6, 7, 16, 15, 14, 13, 12, 11,
                                                       10, 9])
        self.assertEqual(loaded['hsl_ef_gain'], 1.18)
        self.assertEqual(loaded['hsl_phase_offset'], 0.0)
        self.assertEqual(loaded['hsl_max_norm'], 1.5)
        self.assertEqual(loaded['hsl_bt709_matrix'], [[1.890188, 0.212685], [0.118188, 1.614685]])
        # The saved profile file must be UTF-8 without BOM.
        raw = (ROOT / 'profiles' / 'z30.json').read_bytes()
        self.assertFalse(raw.startswith(b'\xef\xbb\xbf'))
        json.loads(raw.decode('utf-8'))

    def test_save_load_roundtrip_and_validation_errors(self):
        custom = copy.deepcopy(bp.default_z30_profile())
        custom['camera'] = 'Nikon Z50'
        custom['profile_id'] = 'z50'
        custom['hsl_ef_gain'] = 1.25
        custom['calibration_metrics'] = {'b03_after': {'mean': 0.12}}
        with _tempdir() as tmp:
            path = Path(tmp) / 'z50.json'
            saved = bp.save_body_profile(custom, path)
            self.assertEqual(saved, path)
            self.assertFalse(path.read_bytes().startswith(b'\xef\xbb\xbf'))
            loaded = bp.load_body_profile(path)
            self.assertEqual(loaded['camera'], 'Nikon Z50')
            self.assertEqual(loaded['profile_id'], 'z50')
            self.assertEqual(loaded['hsl_ef_gain'], 1.25)
            self.assertEqual(loaded['calibration_metrics'], {'b03_after': {'mean': 0.12}})

            bad = copy.deepcopy(custom)
            bad['b16_33'] = bad['b16_33'][:-1]
            with self.assertRaises(ValueError):
                bp.validate_body_profile(bad)
            bad = copy.deepcopy(custom)
            bad['b16_33'][5] = 0.0
            with self.assertRaises(ValueError):
                bp.validate_body_profile(bad)
            bad = copy.deepcopy(custom)
            bad['a6_33'][3] = 0.0
            with self.assertRaises(ValueError):
                bp.validate_body_profile(bad)
            bad = copy.deepcopy(custom)
            bad['hsl_hue_to_hw'][0] = 0
            with self.assertRaises(ValueError):
                bp.validate_body_profile(bad)

    def test_body_profile_passthrough_forward_models(self):
        custom = copy.deepcopy(bp.default_z30_profile())
        custom['profile_id'] = 'z50'
        custom['camera'] = 'Nikon Z50'
        custom['b16_33'][15] = min(custom['b16_33'][16] - 1e-4, custom['b16_33'][15] + 0.01)
        custom['a6_33'] = [v * 1.05 for v in custom['a6_33']]
        custom['hsl_ef_gain'] = 1.30
        custom = bp.validate_body_profile(custom)
        rng = np.random.default_rng(11)
        pre = rng.uniform(0.02, 0.95, (64, 3))
        curve = np.tile(np.linspace(0.0, 1.0, 65), (3, 1))
        cmat6 = [154 / 1024, 0.0, 102 / 1024, 102 / 1024, 0.0, 154 / 1024]
        y2c = [1.0] * 5
        sec = np.empty((32, 4), dtype=np.float64)
        sec[:, 0] = 256
        sec[:, 1] = 40 * np.sin(np.linspace(0, 2 * np.pi, 32, endpoint=False))
        sec[:, 2] = 80 * np.cos(np.linspace(0, 4 * np.pi, 32, endpoint=False))
        sec[:, 3] = 80 * np.sin(np.linspace(0, 4 * np.pi, 32, endpoint=False))

        out_default = ic.b16_forward_rgb65_hsl(pre, curve, cmat6, y2c, sec)
        out_custom = ic.b16_forward_rgb65_hsl(pre, curve, cmat6, y2c, sec, body_profile=custom)
        out_wb = wy.b16_forward_rgb65_hsl(pre, curve, cmat6, y2c, sec, body_profile=custom)
        self.assertGreater(float(np.max(np.abs(out_custom - out_default))), 1e-4)
        self.assertLess(float(np.max(np.abs(out_custom - out_wb))), 1e-12)

        inv_default = ic.invert_stock_to_pre_lin(rng.uniform(0.05, 0.95, (32, 3)))
        inv_custom = ic.invert_stock_to_pre_lin(rng.uniform(0.05, 0.95, (32, 3)))
        self.assertEqual(inv_default.shape, inv_custom.shape)

        with _tempdir() as tmp:
            prof_path = Path(tmp) / 'z50.json'
            bp.save_body_profile(custom, prof_path)
            # Black-box compiler CLI/function passthrough on a pure-mono cube (fast path).
            cube = _gray_cube()
            yf4_default = Path(tmp) / 'd.YF4'
            yf4_custom = Path(tmp) / 'c.YF4'
            res_d = ic.build_rgb65_isp_yf4_from_cube_text(cube, yf4_default, title='D')
            res_c = ic.build_rgb65_isp_yf4_from_cube_text(
                cube, yf4_custom, title='C', body_profile=str(prof_path)
            )
            self.assertEqual(res_d['bytes'], 1024)
            self.assertEqual(res_c['bytes'], 1024)
            self.assertEqual(yf4_default.stat().st_size, 1024)
            self.assertEqual(yf4_custom.stat().st_size, 1024)
            # A custom A6 curve changes the compiled RGB65 output.
            self.assertNotEqual(res_d['rg01'], res_c['rg01'])

    def test_whitebox_identity_regression_and_profile_support(self):
        # Algebraic stock inverse -> identity hardware forward must reproduce the stock input.
        rng = np.random.default_rng(5)
        stock = rng.uniform(0.02, 0.98, (128, 3))
        pre = wy.invert_stock_to_pre_lin(stock)
        curve = np.tile(np.linspace(0.0, 1.0, 65), (3, 1))
        out = wy.b16_forward_rgb65_hsl(pre, curve, [0.0] * 6, [1.0] * 5, None)
        self.assertLess(float(np.max(np.abs(out - stock))), 2e-4)

        def ident(rgb):
            return np.asarray(rgb, dtype=np.float64)

        mp, hs, rg, fit = wy.compile_eval_fn_to_rgb65_isp(ident, joint=False)
        self.assertEqual(len(mp['cmat']), 9)
        self.assertEqual(len(hs['sectors']), 32)
        self.assertEqual(len(rg['rgb_r']), 65)
        self.assertLess(float(fit['holdout_de2000_wmean']), 0.25)
        self.assertLess(float(fit['holdout_de2000_p95']), 0.6)


class TestCalibrateProbes(unittest.TestCase):
    def test_generate_probes_binary_layout_and_values(self):
        with _tempdir() as tmp:
            paths = gp.generate_probes(tmp)
            b03_path, b04_path = paths['b03'], paths['b04']
            self.assertTrue(b03_path.is_file())
            self.assertTrue(b04_path.is_file())
            for p in (b03_path, b04_path):
                raw = p.read_bytes()
                self.assertEqual(len(raw), 1024)
                magic, version, header_bytes, reserved = struct.unpack_from('<4I', raw, 0)
                self.assertEqual(magic, 0x3446595A)  # 'ZYF4' little-endian
                self.assertEqual(version, 1)
                self.assertEqual(header_bytes, 512)
                self.assertEqual(raw[0x60:0x64], b'MP01')
                self.assertEqual(raw[0xF0:0xF4], b'HS01')
                self.assertEqual(raw[0x200:0x204], b'RG01')
                digest = hashlib.sha256(raw[0x60:0x60 + 144] + raw[0xF0:0xF0 + 264] + raw[0x200:0x200 + 400]).digest()
                self.assertEqual(raw[16:48], digest)

            parsed_b03 = gp.parse_probe_yf4(b03_path)
            self.assertEqual(parsed_b03['title'], 'CAL_CMAT_GAMMA')
            self.assertEqual(parsed_b03['mipu']['flags'], 0xD)
            self.assertEqual(parsed_b03['mipu']['cmat'], [870, 154, 0, 102, 820, 102, 0, 154, 870])
            self.assertEqual(parsed_b03['mipu']['y2c'], [1024, 1024, 1024, 1024, 1024])
            self.assertEqual(parsed_b03['mipu']['tone_r'], gp.LINEAR_TONE_17)
            self.assertEqual(parsed_b03['mipu']['tone_r'][0], 0)
            self.assertEqual(parsed_b03['mipu']['tone_r'][-1], 4095)
            self.assertEqual(parsed_b03['hs01']['flags'], 1)
            self.assertEqual(parsed_b03['hs01']['sectors'], [(256, 0, 0, 0)] * 32)
            lin65 = [int(round(i * 4095 / 64)) for i in range(65)]
            self.assertEqual(parsed_b03['rg01']['flags'], 1)
            self.assertEqual(parsed_b03['rg01']['rgb_r'], lin65)
            self.assertEqual(parsed_b03['rg01']['rgb_g'], lin65)
            self.assertEqual(parsed_b03['rg01']['rgb_b'], lin65)

            parsed_b04 = gp.parse_probe_yf4(b04_path)
            self.assertEqual(parsed_b04['title'], 'CAL_HS01_Y2C')
            self.assertEqual(parsed_b04['mipu']['flags'], 0xD)
            self.assertEqual(parsed_b04['mipu']['cmat'], [1024, 0, 0, 0, 1024, 0, 0, 0, 1024])
            self.assertEqual(parsed_b04['mipu']['y2c'], [819, 922, 1024, 1126, 1229])
            self.assertEqual(parsed_b04['hs01']['flags'], 1)
            self.assertEqual(parsed_b04['hs01']['sectors'], gp.b04_hs01_sectors())
            self.assertEqual(parsed_b04['rg01']['rgb_r'], lin65)

            for k in range(32):
                s = parsed_b04['hs01']['sectors'][k]
                self.assertEqual(s, (
                    int(round(256 + 48 * np.cos(2 * np.pi * k / 32))),
                    int(round(48 * np.sin(2 * np.pi * k / 32))),
                    int(round(128 * np.cos(4 * np.pi * k / 32))),
                    int(round(128 * np.sin(4 * np.pi * k / 32))),
                ))
            self.assertEqual(parsed_b04['hs01']['sectors'][0], (304, 0, 128, 0))
            self.assertEqual(parsed_b04['hs01']['sectors'][8], (256, 48, -128, 0))


class TestCalibrateBodySynthetic(unittest.TestCase):
    def test_synthetic_end_to_end_inversion(self):
        base = bp.validate_body_profile(bp.default_z30_profile())
        x = np.linspace(0.0, 1.0, 33)
        b16_d = np.asarray(base['b16_33'], dtype=np.float64)
        a6_d = np.asarray(base['a6_33'], dtype=np.float64)
        b16_t = b16_d + 0.015 * np.sin(np.pi * x) * (1.0 - x ** 3) + 0.008 * np.sin(2 * np.pi * x) * x * (1.0 - x)
        b16_t[0] = 0.0
        b16_t[-1] = 1.0
        b16_t = np.maximum.accumulate(np.clip(b16_t, 0.0, 1.0))
        b16_t[-3:] = 1.0
        a6_t = a6_d * (1.0 + 0.05 * np.sin(1.5 * np.pi * x) + 0.03 * x)
        gain_t = 1.10

        with _tempdir() as tmp:
            paths = gp.generate_probes(tmp)
            b03 = gp.load_probe_params(paths['b03'], 'b03')
            b04 = gp.load_probe_params(paths['b04'], 'b04')
            vals = np.linspace(0.02, 0.98, 17)
            B, G, R = np.meshgrid(vals, vals, vals, indexing='ij')
            grid = np.stack((R, G, B), axis=-1).reshape(-1, 3)
            pre = cb._invert_std(grid, b16_d, a6_d, y_scale_in=1.0)
            u65 = np.linspace(0.0, 1.0, 65)
            curve = np.tile(u65, (3, 1))
            common = dict(
                ef_gain=gain_t,
                hue_to_hw=base['hsl_hue_to_hw'],
                phase_offset=float(base['hsl_phase_offset']),
                bt709_matrix=base['hsl_bt709_matrix'],
                y_scale_out=float(base['y_scale_out']),
            )
            std_p = cb.forward_body(pre, b16_t, a6_t, [0.0] * 6, curve, [1.0] * 5, None, **common)
            b03_p = cb.forward_body(
                pre, b16_t, a6_t, b03['cmat6'], b03['curve65'], b03['y2c5'], b03['sectors'], **common
            )
            b04_p = cb.forward_body(
                pre, b16_t, a6_t, b04['cmat6'], b04['curve65'], b04['y2c5'], b04['sectors'], **common
            )
            self.assertEqual(len(std_p), 4913)

            # Filter safety: clipped / near-black patches are rejected.
            test_std = np.array([[0.0, 0.5, 0.5], [1.0, 0.5, 0.5], [0.002, 0.002, 0.002], [0.4, 0.5, 0.6]])
            test_b03 = np.array([[0.3, 0.5, 0.5], [0.5, 0.5, 0.5], [0.3, 0.3, 0.3], [0.4, 0.5, 0.6]])
            test_b04 = np.array([[0.3, 0.5, 0.5], [0.5, 0.5, 0.5], [0.3, 0.3, 0.3], [0.4, 0.5, 0.6]])
            _, _, _, m = cb.filter_valid_patches(test_std, test_b03, test_b04)
            self.assertEqual(m.tolist(), [False, False, False, True])

            profile = cb.calibrate_from_patches(
                std_p, b03_p, b04_p,
                b03_params=b03, b04_params=b04,
                initial_profile=base,
                camera='Nikon Z99',
                max_iter=30,
                verbose=False,
            )
            self.assertEqual(profile['camera'], 'Nikon Z99')
            self.assertEqual(profile['profile_id'], 'z99')
            self.assertEqual(profile['isp'], 'EXPEED 6')
            self.assertEqual(profile['schema_version'], 1)
            self.assertEqual(len(profile['b16_33']), 33)
            self.assertEqual(len(profile['a6_33']), 33)
            self.assertEqual(profile['b16_33'][0], 0.0)
            self.assertEqual(profile['b16_33'][-1], 1.0)
            self.assertTrue(np.all(np.diff(profile['b16_33']) >= 0.0))
            self.assertTrue(all(v > 0.0 for v in profile['a6_33']))
            self.assertEqual(profile['hsl_hue_to_hw'], list(ic.HSL_HUE_TO_HW))

            m = profile['calibration_metrics']
            self.assertLess(m['b03_after']['mean'], 0.5)
            self.assertLess(m['b03_after']['p95'], 0.5)
            self.assertLess(m['b04_after']['mean'], 0.5)
            self.assertLess(m['b04_after']['p95'], 0.5)
            self.assertLess(m['b04_after']['max'], 0.5)
            self.assertLess(m['band_270_after']['mean'], 0.5)
            self.assertEqual(m['stage2_b04']['mapping_check_passed'], True)
            self.assertGreater(m['old_mapping_metrics']['mean'], m['new_mapping_metrics']['mean'] * 5.0)
            self.assertAlmostEqual(profile['hsl_ef_gain'], gain_t, delta=0.02)

            b16_f = np.asarray(profile['b16_33'])
            a6_f = np.asarray(profile['a6_33'])
            self.assertLess(float(np.max(np.abs(b16_f - b16_t))), 0.02)
            self.assertLess(float(np.mean(np.abs(a6_f / a6_t - 1.0))), 0.05)

            out_path = Path(tmp) / 'profiles' / 'z99.json'
            saved = bp.save_body_profile(profile, out_path)
            reloaded = bp.load_body_profile(saved)
            self.assertEqual(reloaded['profile_id'], 'z99')
            self.assertIn('calibration_metrics', reloaded)
            self.assertEqual(len(reloaded['b16_33']), 33)


class TestEntrypointCompatibility(unittest.TestCase):
    def test_convert_and_whitebox_cli_flags(self):
        env_cmd = [sys.executable, str(ROOT / 'convert.py'), '--help']
        res = subprocess.run(env_cmd, cwd=str(ROOT), capture_output=True, text=True, timeout=60)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn('--engine', res.stdout)
        self.assertIn('--body-profile', res.stdout)

        res2 = subprocess.run(
            [sys.executable, str(ROOT / 'whitebox' / 'np3_to_yf4.py'), '--help'],
            cwd=str(ROOT), capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(res2.returncode, 0, res2.stderr)
        self.assertIn('--body-profile', res2.stdout)

    def test_auto_engine_np3_detection(self):
        with _tempdir() as tmp:
            fc = Path(tmp) / 'fc.NP3'
            legacy = Path(tmp) / 'legacy.NP3'
            fc.write_bytes(b'NP3\x00' + struct.pack('>II', 0x300, 2) + b'\x00\x20' + struct.pack('>II', 0, 0))
            legacy.write_bytes(b'NP3\x00' + struct.pack('>II', 0x300, 2) + b'\x00\x10' + struct.pack('>II', 0, 0))
            import convert as cv
            self.assertEqual(cv.select_np3_engine(fc, 'auto'), 'whitebox')
            self.assertEqual(cv.select_np3_engine(legacy, 'auto'), 'nx')
            self.assertEqual(cv.select_np3_engine(legacy, 'whitebox'), 'whitebox')
            self.assertEqual(cv.select_np3_engine(fc, 'nx'), 'nx')


if __name__ == '__main__':
    unittest.main()
