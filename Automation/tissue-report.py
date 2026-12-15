"""Summarise the matched free/loaded UE trajectories. Distances in mm."""
import csv
import json
import re
import subprocess
import sys
from pathlib import Path

import numpy as np


def summary(directory, failed):
    result = {'case': directory.name}
    log = (directory / 'run.log').read_text(errors='replace')
    masses = re.findall(r'TRP_MASS layer=(\d) count=(\d+) clamped=(\d+) raw=([.\d]+) expected=([.\d]+) actual=([.\d]+)', log)
    for layer, count, clamped, raw, expected, actual in masses:
        np.testing.assert_allclose(float(actual), float(expected), rtol=1.e-5)
        name = 'skin' if layer == '0' else 'garment'
        result[name + '_g'] = round(float(actual) * 1000, 3)
        result[name + '_clamped'] = int(clamped)
    if failed:
        step = re.search(r'unresolved step=(\d+)', log)
        result['status'] = 'failed ' + (step[1] if step else 'see log')
        return result
    assert len(masses) == 4 and 'TRP_WHOLE_COMPLETE' in log and 'LogExit: Exiting.' in log
    subprocess.run(['sha256sum', '--quiet', '-c', 'SHA256SUMS'], cwd=directory, check=True)
    result['status'] = 'complete'
    for kind in ['free', 'loaded']:
        table = np.genfromtxt(directory / (kind + '.csv'), delimiter=',', names=True)
        np.testing.assert_array_equal(table['frame'], np.arange(1, 721))
        for key in ['depth_mm', 'excess_mm', 'sphere_overlap_mm', 'slide_mm', 'excess_count', 'inside_count']:
            assert np.isfinite(table[key]).all()
            result[kind + '_' + key] = round(float(table[key].max()), 4)
        result[kind + '_over_frames'] = int((table['excess_count'] > 0).sum())
    result['opposite_pair_steps'] = int(table['wrong_side'].sum())
    result['pair_steps'] = int(table['pairs'].sum())
    if directory.name.startswith('Bands'):
        hits = np.loadtxt(directory / 'bands.csv', delimiter=',')
        assert hits.shape == (721, 7)
        result['band_self'] = int(hits[:, 3:].any(1).sum())
        body = hits[:, :3].any(1)
        result['dressing'] = int(body[:91].sum())
        result['motion'] = int(body[91:].sum())
        result['cuff'] = int((hits[:, 1] > 0).sum())
    else:
        motion = json.loads((directory / 'motion.json').read_text())
        for part in ['dressing', 'motion']:
            result[part] = motion['shirt_body'][part + '_frames']
            result['fold_' + part] = motion['shirt_self'][part + '_frames']
            result['skin_' + part] = motion['skin_new'][part + '_frames']
        result['chest_mean_mm'] = round(motion['chest_inward_mm_at_90'], 4)
        result['max_length_ratio'] = motion['peak_over_limit']
    with (directory / 'whole.bin').open('rb') as f:
        n, m = np.fromfile(f, '<i4', 2)
        mobile = np.fromfile(f, '<f4', 4*n).reshape(n, 4)[:, 3] > 0
        tri = np.fromfile(f, '<i4', 3*m).reshape(m, 3)
    def data(file):
        return np.memmap(directory/file, '<f4', 'r').reshape(721, -1, 3)[:, :n]
    free, loaded = data('control.raw'), data('belt.raw')
    def volume(frame):
        a, b, c = frame.astype(float)[tri].transpose(1, 0, 2)
        return (a * np.cross(b, c)).sum()/6
    for i in (90, 540, 720):
        result[f'loss_{i}_ml'] = round(volume(free[i]) - volume(loaded[i]), 3)
        if i == 90:
            a, b, c = free[i].astype(float)[tri].transpose(1, 0, 2)
            area = np.cross(b-a, c-a)
            normals = np.zeros((n, 3))
            for col in tri.T:
                np.add.at(normals, col, area)
            normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1.e-12)
            inward = (10 * (free[i]-loaded[i]) * normals).sum(1)
            result['peak_inward_90_mm'] = round(inward[mobile].max(), 3)
    return result


rows = []
for root in map(Path, sys.argv[1:]):
    failures = root/'failed.txt'
    failed = failures.read_text().splitlines() if failures.exists() else []
    for line in (root/'inputs.txt').read_text().splitlines():
        name = line.split()[0]
        rows.append(summary(root/name, name in failed))
writer = csv.DictWriter(sys.stdout, lineterminator='\n', fieldnames=list(dict.fromkeys(key for row in rows for key in row)))
writer.writeheader()
writer.writerows(rows)
