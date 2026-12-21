"""Обратное чтение геометрии из UE и локальных поправок из MRA3."""
import json
from pathlib import Path
import re
import sys

import numpy as np

from verify import digest, surface

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'BodyVariants'))
from compare import read_mesh, compose
sys.path.insert(0, str(HERE.parent / 'MetaHumanHead'))
from check_neck import recording, normals


def check_replay(path, before, after, faces, catalog, key):
    with path.open('rb') as stream:
        def read(n, dtype='<i4'):
            return np.fromfile(stream, dtype, n)

        magic, count, n, _, size, render, corners = map(int, read(7))
        assert magic == 0x3341524d and count == len(before)
        stream.seek(4 * (5*render + corners + 16), 1)
        source = read(2*n).reshape(n, 2)[:, 0]
        blend = read(n, '<f4')
        read(n)
        follow = read(n, '<f4')
        stream.seek(4 * (3*size + 3*(size-n) + 2*render), 1)
        length = int(read(1)[0])
        points = read(length)
        edges = read(length*2).reshape(length, 2)
        offsets = read(length*3, '<f4').reshape(length, 3)
        assert not stream.read(1)
    assert not blend[points].any() and not follow[points].any()
    ids = source[points]
    np.testing.assert_array_equal(np.sort(ids), np.flatnonzero((before != after).any(axis=1)))

    def shift(pose):
        a, b = (pose[edges] - pose[ids, None]).transpose(1, 0, 2)
        z = np.cross(a, b)
        z /= np.linalg.norm(z, axis=1, keepdims=True)
        a /= np.linalg.norm(a, axis=1, keepdims=True)
        return np.einsum('ni,nij->nj', offsets, np.stack([a, np.cross(z, a), z], axis=1))

    np.testing.assert_allclose(before[ids] + shift(before)*100, after[ids], rtol=0, atol=1.e-5)
    selected = faces[np.isin(faces, ids).any(axis=1)]
    for garment in ('W21', 'W44'):
        uid = f'{garment}_{key}_top'
        frames = recording(catalog, uid)
        worst = 1.
        for pose in frames:
            updated = pose[:count].copy()
            updated[ids] += shift(pose)
            dots = (normals(pose, selected) * normals(updated, selected)).sum(1)
            assert np.all(dots > 0), uid
            worst = min(worst, dots.min())
        print(uid, len(frames), 'кадров, минимум скалярного произведения нормалей', worst)
    return length


def check(src, out):
    report = json.loads((out / 'bst-report.json').read_text())
    run = Path((out / 'demo.log').read_text().splitlines()[0])
    log = (run / 'run.log').read_text()
    updates = json.loads((HERE / 'bst.json').read_text())
    for key in 'BST':
        folder = out / 'body' / key
        previous = src / 'body' / key
        new = json.loads((folder / 'parameters.json').read_text())
        old = json.loads((previous.parent / 'export/profiles.json').read_text())[key]
        assert new['local_changes_kwargs'] == {**old['local_changes_kwargs'], **updates[key]}
        assert new['phenotype_kwargs'] == old['phenotype_kwargs']
        assert report[key]['rotations'] == ['breast.L', 'breast.R']
        assert surface(out, key) == 180
        before = np.load(previous / 'dense.npz')['vertices_cm']
        dense = np.load(folder / 'dense.npz')['vertices_cm']
        faces = np.load(folder / 'dense.npz')['faces']
        count = check_replay(out / f'Anny_{key}.bin', before, dense, faces, out / 'play/catalog', key)
        (vertices,), (pose,), inf, _ = read_mesh(out / 'Editor' / key / 'mesh.bin')
        rig = np.load(folder / 'bind_cm.npz')
        world, _ = compose(pose, rig['parents'])
        np.testing.assert_array_equal(vertices, dense.astype('f'))
        np.testing.assert_allclose(world, rig['world'], atol=5e-5, rtol=0)
        assert len(world) == 104 and inf['weights'].shape == (68558, 12)
        values = re.findall(rf'TRP_MIRA_SHAPE W\d+_{key}_\w+ points={count} max_mm=([\d.]+)', log)
        assert len(values) == 2, (key, values)
        np.testing.assert_allclose(np.array(values, float), report[key]['max_mm'], atol=0.0002, rtol=0)
        print(key, count, 'вершин, максимум в UE (мм)', values)
    paths = sorted([*out.glob('*.bin'), *(out/'body').glob('*/*'), *(out/'Editor').glob('*/mesh.bin')])
    assert len(list(out.glob('Idle_*.bin'))) == 21
    (out / 'sha256.txt').write_text(''.join(f'{digest(p)}  {p.relative_to(out)}\n' for p in paths))


if __name__ == '__main__':
    check(*map(Path, sys.argv[1:]))
