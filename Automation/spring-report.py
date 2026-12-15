"""Additional skin displacement and shoulder diagnostics for Anny. Units in mm."""
import csv
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import numpy as np


def intersections(directory, partial, source="partial"):
    if not partial:
        return directory/'hits.csv'
    out = directory/f'hits-{source}.csv'
    if not out.exists() or out.stat().st_mtime_ns < (directory/f'{source}.raw').stat().st_mtime_ns:
        with out.with_suffix('.tmp').open('w') as stream:
            subprocess.run([directory.parent/'inspect', f'{source}.raw'], stdout=stream, cwd=directory,
                           env={**os.environ, 'OMP_NUM_THREADS': '4'}, check=True)
        out.with_suffix('.tmp').replace(out)
    return out


def skin_motion(row, step, mobile, triangles, rest, loaded):
    a, b, c = rest[triangles].transpose(1, 0, 2)
    face = np.cross(b-a, c-a)
    normal = np.zeros_like(rest)
    for col in triangles.T:
        np.add.at(normal, col, face)
    norm = np.linalg.norm(normal[mobile], axis=1, keepdims=True)
    assert norm.min() > 0
    normal = normal[mobile]/norm
    delta = (rest[mobile]-loaded[mobile])*10
    inward = (delta*normal).sum(1)
    slide = np.linalg.norm(delta-normal*inward[:, None], axis=1)
    for name, array in [('inward', inward), ('tangent', slide)]:
        row[f'{name}_p95_{step}'] = round(np.percentile(array, 95), 4)
        row[f'{name}_max_{step}'] = round(array.max(), 4)


def shirt_motion(row, directory, partial, x, body, tri):
    n, m = len(body), len(tri)
    hits = np.loadtxt(intersections(directory, partial), dtype=int, delimiter=',', ndmin=2)
    garment = hits[(hits[:, 1] < m) & (hits[:, 2] >= m)]
    assert not (garment[:, 0] == 0).any()
    row['cross_frames'] = len(np.unique(garment[:, 0]))
    if len(garment):
        step, face, panel = garment[0]
        row['first_cross'] = step
        with np.load(directory/'shirt.npz') as g:
            row['panel'] = str(g['pieces'][g['part'][panel-m]])
        centroid = body[tri[face], :3].mean(0)*10
        for key, v in zip('xyz', centroid):
            row[f'site_{key}'] = round(v, 2)
        ids = tri[garment[garment[:, 0] == step, 1]]
        row['first_pairs'] = len(ids)
        row['first_fixed_faces_pairs'] = int((body[ids, 3].max(1)*3 < .1).sum())

    if (directory/'before-limit.raw').exists():
        raw = np.memmap(directory/'before-limit.raw', '<f4', 'r').reshape(91, x.shape[1], 3)
        np.testing.assert_array_equal(raw[0], x[0])
        if 'TRP_SHIRT_CONTACT coupled=1' not in (directory/'run.log').read_text(errors='replace'):
            np.testing.assert_array_equal(raw[:, :n], x[:91, :n])
        before = np.loadtxt(intersections(directory, True, 'before-limit'), delimiter=',', dtype=int, ndmin=2)
        before = before[(before[:, 1] < m) & (before[:, 2] >= m)]
        if len(before):
            row['pre_first_cross'] = int(before[0, 0])
        if len(garment) and garment[0, 0] <= 90:
            i = int(garment[0, 0])
            pre = set(map(tuple, before[before[:, 0] == i, 1:]))
            post = set(map(tuple, garment[garment[:, 0] == i, 1:]))
            row['pre_pairs'] = len(pre)
            row['shared_pairs'] = len(pre & post)
            shift = np.linalg.norm(raw[i, n:]-x[i, n:], axis=1)*10
            row['max_projection_mm'] = round(float(shift.max()), 5)
    cloth = x[:, n:]
    supports = json.loads((directory/'fit.json').read_text())['support_ids']
    assert len(set(supports)) == 6
    for i in (5, 15, 30, 60, 90):
        if i >= len(x):
            continue
        drop = (cloth[0, :, 2]-cloth[i, :, 2])*10
        row[f'shoulder_drop_{i}'] = round(float(drop[supports].mean()), 3)
        row[f'mean_drop_{i}'] = round(float(drop.mean()), 3)
    with (directory/'fit.bin').open('rb') as f:
        size, count = np.fromfile(f, '<i4', 2)
        start = np.fromfile(f, '<f4', 3*size).reshape(size, 3)
        edges = np.fromfile(f, [('i', '<i4'), ('j', '<i4'), ('cap', '<f4')])
    assert len(edges) == count
    np.testing.assert_allclose(cloth[0], start, atol=.0001)
    peak = 0.
    for k in range(0, len(x), 16):
        chunk = cloth[k:k+16]
        lengths = np.linalg.norm(chunk[:, edges['i']]-chunk[:, edges['j']], axis=-1)
        peak = max(peak, float((lengths/edges['cap']).max()))
    row['max_saved_ratio'] = round(peak, 7)


def measure(directory, partial):
    log = (directory/'run.log').read_text(errors='replace')
    row = dict(case=directory.name)
    with (directory/'whole.bin').open('rb') as f:
        n, m = np.fromfile(f, '<i4', 2)
        body = np.fromfile(f, '<f4', 4*n).reshape(n, 4)
        tri = np.fromfile(f, '<i4', 3*m).reshape(m, 3)
    mobile = body[:, 3]*3 >= .1
    control = np.memmap(directory/'control.raw', '<f4', 'r').reshape(721, -1, 3)
    path = 'partial.raw' if partial else 'belt.raw'
    x = np.memmap(directory/path, '<f4', 'r').reshape(-1, control.shape[1], 3)
    assert np.isfinite(x).all() and np.isfinite(control).all()
    row['last_saved'] = len(x)-1
    if partial:
        failed = re.search(r'TRP_SHIRT_LIMIT unresolved step=(\d+) substep=(\d+)', log)
        assert failed and int(failed[1]) == len(x)
        row['failed_step'], row['failed_substep'] = failed.groups()
    else:
        assert len(x) == 721 and 'TRP_WHOLE_COMPLETE' in log
    for step in (90, 540, 720):
        if step < len(x):
            skin_motion(row, step, mobile, tri, control[step, :n].astype(float), x[step, :n])
    loaded_log = log.split("TRP_WHOLE contact=0 time=")[-1]
    for step, active, peak in re.findall(r'TRP_LINKS step=(\d+) active=(\d+) peak=([.\d]+)', loaded_log):
        row[f'links_{step}'] = active
        row[f'peak_k_{step}'] = float(peak)
    if not directory.name.startswith('Bands'):
        shirt_motion(row, directory, partial, x, body, tri)
    return row


rows = []
for root in map(Path, sys.argv[1:]):
    failures = root/'failed.txt'
    failed = failures.read_text().splitlines() if failures.exists() else []
    for line in (root/'inputs.txt').read_text().splitlines():
        name = line.split()[0]
        rows.append(measure(root.resolve()/name, name in failed))
writer = csv.DictWriter(sys.stdout, lineterminator='\n', fieldnames=list(dict.fromkeys(k for r in rows for k in r)))
writer.writeheader()
writer.writerows(rows)
