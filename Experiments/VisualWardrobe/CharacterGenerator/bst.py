"""Смена двух локальных параметров у записанных B, S, T без нового подбора роста."""
import json
from pathlib import Path
import shutil
import sys

import numpy as np
import torch

from verify import surface
from body import inputs, audit, editor_input, fit_mira
from profile_input import validate
import body_idle

HERE = Path(__file__).resolve().parent
ORIGINAL = Path('Docs/Reports/VisualWardrobe/MakeHuman/profiles.json')


def generate(key, update, source, frozen, template, model, top, ref, refine, out):
    old = template / key
    profile = json.loads((old / 'profile.json').read_text())
    if profile['local_changes'] != frozen['local_changes_kwargs'] or source != frozen:
        raise ValueError(f'{key}: требуется исходный профиль 2403')
    profile['local_changes'].update(update)
    profile = validate(profile, key)
    args = dict(phenotype_kwargs=frozen['phenotype_kwargs'], local_changes_kwargs=profile['local_changes'])
    original = model(**dict(args, local_changes_kwargs=frozen['local_changes_kwargs']))
    result = model(**args)
    neutral = dict(np.load(old / 'neutral.npz'))
    before = original['rest_vertices'][0].numpy().astype(float)
    after = result['rest_vertices'][0].numpy().astype(float)
    # В старых записях сохранены координаты до округления при повторном экспорте.
    np.testing.assert_allclose(before*100, neutral['vertices_cm'], atol=.0001, rtol=0)
    delta = (after - before)*100
    neutral['vertices_cm'] += delta
    ends = {name: result['rest_bone_'+name][0].numpy().astype(float)*100 for name in ('heads', 'tails')}
    neutral.update(bone_heads_cm=ends['heads'], rest_bone_poses_m=result['rest_bone_poses'][0].numpy())
    dense = dict(np.load(old / 'dense.npz'))
    for field in ('faces', 'uv', 'uv_faces', 'weights', 'indices'):
        np.testing.assert_array_equal(dense[field], ref[field])
    displacement = refine @ delta
    dense['vertices_cm'] += displacement
    folder = out / 'body' / key
    folder.mkdir(parents=True)
    for name, values in [('profile', profile), ('parameters', args)]:
        (folder / f'{name}.json').write_text(json.dumps(values, indent=2, ensure_ascii=False)+'\n')
    for name, data in [('neutral', neutral), ('bone_ends_cm', ends), ('topology', top), ('dense', dense)]:
        np.savez_compressed(folder / f'{name}.npz', **data)
    _, bind = audit.rig(key, top, neutral, ends, folder)
    mesh = audit.geometry(key, 'dense', dense, ref, 104)
    old_bind = np.load(old / 'bind_cm.npz')
    rig = np.load(folder / 'bind_cm.npz')
    for name in ('labels', 'parents'):
        np.testing.assert_array_equal(old_bind[name], rig[name])
    np.testing.assert_allclose(old_bind['heads'], rig['heads'], rtol=0, atol=1.e-5)
    changed = np.flatnonzero(np.any(old_bind['world'][:,:3,:3] != rig['world'][:,:3,:3], axis=(1,2)))
    names = rig['labels'][changed].tolist()
    print(key, 'rotations', names, 'vertices', np.count_nonzero(displacement.any(1)), flush=True)
    return dict(bind=bind, mesh=mesh, rotations=names, max_mm=float(np.linalg.norm(displacement,axis=1).max()*10))


@torch.no_grad()
def build(src, catalog, out):
    torch.set_num_threads(2)
    template = src / 'body'
    model, top, ref, refine = inputs(template)
    updates = json.loads((HERE / 'bst.json').read_text())
    profiles = json.loads((template / 'export/profiles.json').read_text())
    frozen = json.loads(ORIGINAL.read_text())
    report = {}
    for key in 'BST':
        report[key] = generate(key, updates[key], profiles[key], frozen[key], template,
                               model, top, ref, refine, out)
    editor_input.write(out / 'body', out / 'Editor', 'BST', poses=False)
    shutil.copyfile(src / 'head/head.bin', out / 'head.bin')
    head = fit_mira.read_head(out / 'head.bin')
    poses = body_idle.source(src / 'idle')
    for key in 'BST':
        before = np.load(template / key / 'dense.npz')['vertices_cm']
        report[key]['seam'] = fit_mira.fit(out, out / 'body', key, head, replay_cm=before)
        surface(out, key)
        report[key]['idle'] = body_idle.prepare(out, out / 'body', catalog, key, poses)
    (out / 'bst-report.json').write_text(json.dumps(report, indent=2, allow_nan=False)+'\n')


if __name__ == '__main__':
    build(*map(Path, sys.argv[1:]))
