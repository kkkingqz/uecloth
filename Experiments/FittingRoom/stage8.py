"""Append the verified resources of 8.1–8.7 to a fresh skirt export."""
import csv
import hashlib
import json
from pathlib import Path
import shutil
import sys

import numpy as np

sys.path.insert(0, 'Automation')
import swimwear

dst, fixed, release, bands, volume, motion, slide, combo, panel = map(Path, sys.argv[1:])
assert (dst / 'catalog.txt').exists()


def rows(path):
    with path.open() as file:
        return list(csv.DictReader(file))


def copy(folder, source, key, extensions):
    for ext in extensions.split():
        shutil.copyfile(folder / (source + '.' + ext), dst / (key + '.' + ext))


measures = {r['id']: r for r in rows(Path('Docs/Reports/BodySizePanel/measures_cm.csv'))}
inputs = rows(fixed / 'inputs.csv')
names = dict(teagan30='Teagan 30', teagan32='Teagan 32', teagan34='Teagan 34',
             simon34='Simon 34', bare='Без одежды', slide='Сдвиг полосы', band='Две полосы')
labs = ['catalog|9  Юбки']


def catalog(mode, title, pairs, clips=()):
    lines = ['TRP_ROOM_1']
    for body in sorted({p[0] for p in pairs}):
        r = measures[body]
        sizes = ' / '.join(f"{float(r[k]):.1f}" for k in ('bust', 'waist', 'hips'))
        lines.append(f'body|{body}|Anny {body}|{sizes}')
    for cut in dict.fromkeys(p[1] for p in pairs):
        lines.append(f'garment|{cut}|{names[cut]}')
    for body, cut, key in pairs:
        lines.append(f'pair|{body}|{cut}|{key}')
    for key, label, start, end in clips:
        lines.append(f'clip|{key}|{label}|{start}|{end}')
    (dst / (mode + '.txt')).write_text('\n'.join(lines) + '\n')
    labs.append(f'{mode}|{title}')
    print(mode, len(pairs), len(clips))


for r in inputs:
    body = r['id']
    out = dst / (body + '.surface')
    if out.exists():
        continue
    av = Path(r['avatar'])
    a, t = np.load(av / 'base.npz'), np.load(av / 'topology.npz')
    links = []
    v = a['vertices_cm']
    pts, parts = swimwear.surface(v, t['faces'].astype(int), a, list(t['labels']), links)
    assert len(pts) == len(v) + len(links) and np.isfinite(pts).all()
    with out.open('wb') as f:
        np.array([len(v), len(links), len(parts)], '<i4').tofile(f)
        np.array(links, '<f4').tofile(f)
        np.array(parts, '<i4').tofile(f)

for mode, title, count in [('search', '8.1–3  Поиск', 71), ('bounded', '8.2  Раскрытие', 72)]:
    pairs = []
    for r in rows(release / 'selected.csv'):
        if r['mode'] != mode:
            continue
        key = r['case'] + '_' + mode
        copy(release, key, key, 'bin skin')
        pairs.append((r['id'], r['garment'] + r['size'], key))
    assert len(pairs) == count
    catalog(mode, title, pairs, [('release', 'Отпустить ткань', 0, 330)])

pairs = []
for src, prefix in [(bands, 'band'), (volume, 'vol')]:
    for file in sorted(src.glob('*.skin.zones')):
        base = file.name.split('.')[0]
        garment, body, _ = base.split('_')
        key = prefix + '_' + base
        copy(src, base, key, 'bin skin skin.zones')
        pairs.append((body, 'band' if src == bands else garment, key))
assert len(pairs) == 12
catalog('volume', '8.4  Объём', pairs, [('load', 'Прижим и снятие', 0, 450)])

for mode, src, title in [('motion', motion, '8.5–6  Движение'), ('combo', combo, '8.7  Совмещение')]:
    pairs = []
    for body in 'ABHLNOT':
        stem = 'teagan32_' + body
        rig = stem + ('1' if mode == 'combo' else '')
        copy(src, rig, mode + body, 'input')
        pairs.append((body, 'bare', mode + '_bare_' + body))
        copy(src, rig, pairs[-1][2], 'bin skin')
        if mode == 'motion':
            key = 'slide_' + body
            copy(slide, stem, key, 'bin skin band')
            pairs.append((body, 'slide', key))
        cuts = ['teagan32', 'teagan34'] if mode == 'motion' else ['teagan32'] + (['simon34'] if body in 'AB' else [])
        for cut in cuts:
            base = cut + '_' + body
            key = mode + '_' + base
            file = base + ('1' if mode == 'combo' else '')
            copy(src, file, key, 'bin skin')
            assert (src / (file + '.input')).read_bytes() == (dst / (mode + body + '.input')).read_bytes()
            n, b = np.fromfile(dst / (key + '.bin'), '<i4', 2)
            label = base + '_moving_1'
            if mode == 'combo':
                p = src / (label + '.rest')
                assert hashlib.sha256(p.read_bytes()).hexdigest() == json.loads(p.with_suffix('.json').read_text())['hash']
                assert list(np.fromfile(p, '<i4', 4)) == [87, 300, n, b]
                copy(src, label, key, 'rest')
            else:
                a = np.memmap(src / (label + '.bin'), '<f4', 'r').reshape(1261, 3*n + 4*b + 28)[300]
                assert np.isfinite(a).all()
                with (dst / (key + '.rest')).open('wb') as f:
                    for x in [np.array([87, 300, n, b], '<i4'), a[:3*n], np.zeros(3*n, '<f4'),
                              a[-3*b:], a[3*n:3*n+b], a[3*n+b:3*n+b+28]]:
                        x.tofile(f)
            pairs.append((body, cut, key))
    clips = [('slow', 'Сгиб руки', 300, 480), ('fast', 'Быстрый сгиб', 540, 576),
             ('lean', 'Наклон' if mode == 'motion' else 'Наклон + рука', 636, 792),
             ('turn', 'Поворот' if mode == 'motion' else 'Поворот + рука', 816, 924),
             ('leg', 'Подъём ноги', 954, 1056), ('shift', 'Сдвиг и стоп', 1104, 1260),
             ('all', 'Вся серия', 300, 1260)]
    catalog(mode, title, pairs, clips)

copy(combo, 'flat32_L1', 'straightL', 'input')

# Only measured openings. The four stretch envelopes do not define Chaos stiffness.
pairs = []
valid = 0
for r in inputs:
    body = r['id']
    cut = r['garment'] + r['size']
    base = cut + '_' + body
    key = 'map_' + base
    avatar = Path(r['avatar'])
    v = np.load(avatar / 'A.npz')['vertices_cm']
    g = np.load(fixed / (cut + '.npz'))
    tri = g['tri'][:, [0, 2, 1]]
    entries = {s['material']: s for s in rows(panel / (base + '.csv')) if s['rep'] == '1'}
    with (dst / (key + '.map')).open('wb') as f:
        n = int(tri.max())+1
        np.array([n, len(v), len(tri)], '<i4').tofile(f)
        v.astype('<f4').tofile(f)
        tri.astype('<i4').tofile(f)
        for material in ['woven', 'cotton', 'stretch', 'sport']:
            x = np.load(panel / f'{base}_{material}_1.npy')
            s = entries[material]
            assert x.shape == (n, 3) and hashlib.sha256(x.tobytes()).hexdigest() == s['sha']
            ok = int(s['ok'])
            valid += ok
            np.array([ok, int(s['pairs']), int(s['rings'])], '<i4').tofile(f)
            np.array([float(s['peak'])], '<f4').tofile(f)
            if ok:
                (x.astype(float)*100).astype('<f4').tofile(f)
    pairs.append((body, cut, key))
assert len(pairs) == 80 and valid == 270
catalog('map', '8.7  Размеры', pairs)
(dst / 'labs.txt').write_text('\n'.join(labs) + '\n')
