"""Export only tested waistpin pairs. No precomputed garment animation in the product."""
import csv
from pathlib import Path
import shutil
import sys

import numpy as np
sys.path.insert(0, 'Automation')
import swimwear

src, dst = map(Path, sys.argv[1:])
dst.mkdir(parents=True)
license_file, = Path('.venv-anny/lib').glob('python*/site-packages/anny-*.dist-info/licenses/LICENSE')
shutil.copy(license_file, dst / 'Anny-LICENSE')
resources = ['TRP_ROOM_1',
             'clip|walk|Ходьба|300|540', 'clip|wide|Широкий шаг|600|840',
             'clip|side|Отведение ног|870|960', 'clip|lift|Наклон и колено|990|1152']
# Waist / hips, centimetres, from Docs/Reports/SkirtMotion
sizes = dict(A='71.9 / 98.0', B='67.5 / 91.1', M='65.9 / 98.0', N='80.9 / 98.0',
             O='71.9 / 110.0', S='84.1 / 107.6')
cuts = dict(narrow70='Узкая · 70', flare70='Клёш · 70')
seen = set()
for r in csv.DictReader((src / 'selected.csv').open()):
    body, key = r['id'], r['case']
    garment = r['garment'] + r['size']
    assert r['action'] == 'waistpin' and (body, garment) not in seen
    n, b, nf, ng = np.fromfile(src / (key + '.bin'), '<i4', 4)
    with (src / (key + '.bin')).open('rb') as f:
        f.seek(16)
        garment_rest = np.fromfile(f, '<f4', n*3).reshape(n, 3)
        body_rest = np.fromfile(f, '<f4', b*3).reshape(b, 3)
    rig = dst / (body + '.input')
    if not rig.exists():
        resources.append(f'body|{body}|Anny {body}|{sizes[body]}')
        shutil.copy(src / (key + '.input'), rig)
        avatar = Path(r['avatar'])
        a, t = np.load(avatar / 'base.npz'), np.load(avatar / 'topology.npz')
        assert np.allclose(a['vertices_cm'], body_rest, atol=.0001)
        links = []
        pts, parts = swimwear.surface(a['vertices_cm'], t['faces'].astype(int), a, list(t['labels']), links)
        assert len(pts) == b + len(links) and np.isfinite(pts).all()
        with (dst / (body + '.surface')).open('wb') as f:
            np.array([b, len(links), len(parts)], '<i4').tofile(f)
            np.array(links, '<f4').tofile(f)
            np.array(parts, '<i4').tofile(f)
    assert rig.read_bytes() == (src / (key + '.input')).read_bytes()
    if not any(g == garment for _, g in seen):
        resources.append(f'garment|{garment}|{cuts[garment]}')
    seen.add((body, garment))
    resources.append(f'pair|{body}|{garment}|{key}')
    for suffix in ['.bin', '.skin']:
        shutil.copy(src / (key + suffix), dst)
    raw = np.fromfile(src / (key + '.spacer'), '<f4')
    idx = np.flatnonzero(raw[:n])
    anchors = raw[n:].reshape(1261, n, 3)[:, idx]
    assert len(idx) == 56 and (raw[idx] == 1).all() and np.isfinite(anchors).all()
    assert np.allclose(anchors[0], garment_rest[idx], atol=.0001)
    for t0 in [300, 540, 600, 840, 870, 960, 990, 1152]:
        assert np.allclose(anchors[0], anchors[t0], atol=.0001)
    # Rest from repeat 1. The experiment records positions but not particle velocities.
    frames = np.memmap(src / (key + '_moving_1.bin'), '<f4', 'r').reshape(1261, 3*n + 4*b + 28)
    assert np.isfinite(frames[300]).all()
    with (dst / (key + '.start')).open('wb') as f:
        np.array([len(idx)], '<i4').tofile(f)
        idx.astype('<i4').tofile(f)
        anchors.tofile(f)
        frames[300, :3*n+b].tofile(f)
        frames[300, -3*b:].tofile(f)
    print(key, n, b, nf, ng)
assert len(seen) == len(sizes) * len(cuts)
(dst / 'catalog.txt').write_text('\n'.join(resources) + '\n')
