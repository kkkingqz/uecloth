"""Repeat the panel's original export. A is only a cutting form for the old patterns."""
from pathlib import Path
import json
import sys
import shutil

import numpy as np

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent / 'BodySizePanel'))
from panel import generate, limbs, c, dump, root
from measure import anny, torch, circumference_section, write


def export(out):
    presets = json.loads((here.parent / 'BodySizePanel/profiles.json').read_text())
    src = out / 'export'
    generate(src, {k: presets[k] for k in 'ABST'})
    hashes = json.loads((here / 'reference.json').read_text())
    for k in ('A', 'B', 'S', 'T', 'topology'):
        assert c.sha(src / f'{k}.npz') == hashes[k], k
    torch.set_num_threads(3)
    model = anny.Anny(rig='anny', topology='anny', skinning_method='lbs',
                      phenotypes='all', local_changes='default').float()
    waist = anny.Anthropometry(model).waist_vertex_indices
    reference = root / 'Docs/Reports/BodySizePanel/measures_cm.csv'
    import csv
    with reference.open() as f:
        old = {r['id']: r for r in csv.DictReader(f)}
    top = dict(np.load(src / 'topology.npz'))
    faces, weights, ids = (top[n] for n in ('faces', 'weights', 'indices'))
    labels, parents = top['labels'].tolist(), top['parents']
    assert len(set(labels)) == len(labels) == 104 and labels[0] == 'root'
    assert parents[0] == -1 and (parents[1:] >= 0).all() and (parents < np.arange(len(labels))).all()
    assert faces.shape == (27420, 3) and faces.min() == 0 and faces.max() == 13717
    assert ids.shape == weights.shape and ids.min() >= 0 and ids.max() < len(labels)
    assert (weights >= 0).all() and np.allclose(weights.sum(1), 1, atol=1e-6, rtol=0)
    assert top['uv_faces'].shape == faces.shape and top['uv_faces'].min() >= 0
    assert top['uv_faces'].max() < len(top['uv']) and np.isfinite(top['uv']).all()
    measures = []
    for k in 'BST':
        folder = out / k
        folder.mkdir()
        shutil.copyfile(src / f'{k}.npz', folder / 'neutral.npz')
        shutil.copyfile(src / 'topology.npz', folder / 'topology.npz')
        dump(folder / 'profile.json', presets[k])
        body = dict(np.load(folder / 'neutral.npz'))
        assert all(np.isfinite(x).all() for x in body.values())
        v, heads, poses = (body[n] for n in ('vertices_cm', 'bone_heads_cm', 'rest_bone_poses_m'))
        assert v.shape == (13718, 3) and len(weights) == len(v) and len(heads) == len(labels)
        assert np.allclose(poses[:, :3, 3] * 100, heads, atol=1e-5)
        assert np.allclose(np.linalg.det(poses[:, :3, :3]), 1., atol=1e-5)
        arm = body['arm_perimeter_cm']
        lengths = limbs(src, k)
        row = dict(height=np.ptp(v[:, 2]), bust=circumference_section(v, faces, body['bust_z']),
                   shoulder_span=heads[labels.index('upperarm01.L'), 0]-heads[labels.index('upperarm01.R'), 0],
                   arm=arm[len(arm)//2], waist=np.linalg.norm(v[waist]-np.roll(v[waist], 1, 0), axis=1).sum(),
                   hips=circumference_section(v, faces, body['hips_z']),
                   arm_length=lengths['arm_length'], leg_length=lengths['leg_length'])
        for name, value in row.items():
            assert round(float(value), 5) == float(old[k][name]), (k, name, value)
        measures.append(dict(id=k, **row))
    write(out / 'measures_cm.csv', measures)
    print('Identical to panel, including topology and all 24 measurements.')


if __name__ == '__main__':
    export(Path(sys.argv[1]))
