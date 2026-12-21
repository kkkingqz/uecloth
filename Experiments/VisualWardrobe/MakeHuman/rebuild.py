"""Однократное воспроизведение исходных B/S/T на стандартном риге MakeHuman."""
from pathlib import Path
import argparse
import json
import shutil
import sys

import anny
import numpy as np
import torch

here = Path(__file__).resolve().parent
sys.path[:0] = [str(here.parent/'Body'), str(here.parents[1]/'BakedWardrobe')]
from audit import rig
from motions import table, generate
from SideFX.BodyTuning.surface import transfer, apply


def check_weights(mesh, names):
    indices, w = mesh['indices'], mesh['weights']
    assert indices.shape == w.shape and indices.min() >= 0 and indices.max() < len(names)
    assert np.isfinite(w).all() and w.min() >= 0
    np.testing.assert_allclose(w.sum(1), 1, atol=1e-6, rtol=0)
    return {n: int(np.sum((indices == names.index(n)) & (w > 0))) for n in ('breast.L','breast.R')}


def rebuild(src, dst, rig_name):
    torch.set_num_threads(3)
    torch.set_grad_enabled(False)
    model = anny.Anny(rig=rig_name, topology='anny', skinning_method='lbs',
                      phenotypes='all', local_changes='default').float()
    names = list(model.bone_labels)
    assert names[0] == 'root' and names[100:104] == ['neck01', 'neck02', 'neck03', 'head']
    assert len(names) == (104 if rig_name == 'makehuman-noexpression' else 163)
    assert {'breast.L','breast.R'} <= set(names)
    print(rig_name, len(names), flush=True)
    print(anny.__version__, torch.__version__, model.bone_orientation, flush=True)
    top = dict(labels=np.array(names), parents=np.array(model.bone_parents),
               indices=model.vertex_bone_indices.numpy(), weights=model.vertex_bone_weights.numpy(),
               uv=model.texture_coordinates.numpy(), uv_faces=model.face_texture_coordinate_indices.numpy(),
               faces=model.faces.numpy())
    print('coarse', check_weights(top, names), flush=True)
    profiles = json.loads((src/'export/profiles.json').read_text())
    profiles = {k: profiles[k] for k in 'BST'}
    (dst/'export').mkdir(parents=True)
    shutil.copyfile(src/'stencil.npz', dst/'stencil.npz')
    (dst/'export/profiles.json').write_text(json.dumps(profiles, ensure_ascii=False, indent=2)+'\n')
    np.savez_compressed(dst/'export/topology.npz', **top)
    stencil = np.load(src/'stencil.npz')
    mapping = tuple(stencil[k] for k in ('start','ids','weight'))
    rows, bones = [], []
    for key in 'SBT':
        folder = dst/key
        folder.mkdir()
        old = src/key
        shutil.copyfile(old/'profile.json',folder/'profile.json')
        profile = profiles[key]
        result = model(**{k:profile[k] for k in ('phenotype_kwargs','local_changes_kwargs')})
        neutral = dict(np.load(old/'neutral.npz'))
        original = np.load(old/'topology.npz')
        for field in ('faces','uv','uv_faces'):
            np.testing.assert_array_equal(top[field], original[field])
        vertices = result['rest_vertices'][0].numpy().astype(float)*100
        # Оставляем точные координаты исходной геометрии при округлении float32.
        diff = np.linalg.norm(vertices-neutral['vertices_cm'], axis=1)*10
        print(key,'max rest vertex delta mm',diff.max(), flush=True)
        np.testing.assert_allclose(vertices,neutral['vertices_cm'],atol=0.0001,rtol=0)
        heads = result['rest_bone_heads'][0].numpy().astype(float)*100
        ends = dict(heads=heads, tails=result['rest_bone_tails'][0].numpy().astype(float)*100)
        old_heads = neutral['bone_heads_cm']
        shared = [(names.index(n), j) for j,n in enumerate(original['labels']) if n in names]
        now, before = np.array(shared).T
        delta = np.linalg.norm(heads[now]-old_heads[before],axis=1)*10
        neutral.update(bone_heads_cm=heads,rest_bone_poses_m=result['rest_bone_poses'][0].numpy())
        np.savez_compressed(folder/'neutral.npz', **neutral)
        shutil.copyfile(folder/'neutral.npz', dst/'export'/f'{key}.npz')
        shutil.copyfile(dst/'export/topology.npz', folder/'topology.npz')
        np.savez_compressed(folder/'bone_ends_cm.npz', **ends)
        items, summary = rig(key,top,neutral,ends,folder)
        bones.extend(items)
        template = dict(np.load(old/'dense.npz'))
        np.testing.assert_array_equal(apply(mapping, neutral['vertices_cm']),template['vertices_cm'])
        if key == 'S':
            dummy = {k:np.ones((len(vertices),1)) for k in ('region_weights','mobility','target_mm','clearance_mm')}
            dense = transfer({**neutral,**top,**dummy},mapping,{})
        template.update(indices=dense['indices'],weights=dense['weights'])
        coverage = check_weights(template,names)
        print(key,'dense',template['weights'].shape,coverage,flush=True)
        np.savez_compressed(folder/'dense.npz',**template)
        rows.append(dict(body=key,bones=len(names),height_cm=round(np.ptp(vertices[:,2]),5),
                         generated_delta_mm=diff.max(),root_delta_mm=delta[0],other_delta_mm=delta[1:].max(),
                         slots=dense['weights'].shape[1],**coverage,bind_mm=summary['bind_round_trip_mm']))
    table(dst/'bodies.csv',rows)
    table(dst/'bones.csv',bones)
    shutil.copyfile(src/'measures_cm.csv',dst/'measures_cm.csv')
    generate(dst)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('src', type=Path)
    parser.add_argument('dst', type=Path)
    parser.add_argument('--rig', choices=['makehuman','makehuman-noexpression'], default='makehuman-noexpression')
    args = parser.parse_args()
    rebuild(args.src, args.dst, args.rig)
