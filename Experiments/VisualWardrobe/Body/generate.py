"""Regenerate neutral skins and true bone ends. S defines the shared dense IDs."""
import json
from pathlib import Path
import sys

import anny
from anny.models.model_data import RigConfig
from dataclasses import replace
import numpy as np
import torch

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'BakedWardrobe/SideFX'))
from BodyTuning.surface import refine, transfer, apply


def same(a,b):
    np.testing.assert_array_equal(a,b)


def generate(out, matrix):
    torch.set_num_threads(3)
    torch.set_grad_enabled(False)
    m = anny.Anny(rig='anny',topology='anny',skinning_method='lbs',
                  phenotypes='all',local_changes='default').float()
    config = replace(RigConfig.from_string("anny"),bone_orientation="blender")
    ends = anny.Anny(rig=config, topology="anny", skinning_method="lbs",
                   phenotypes="all", local_changes="default").float()
    print(anny.__version__, torch.__version__, m.bone_orientation, flush=True)
    profiles = json.loads((out/'export/profiles.json').read_text())
    for body in 'SBT':
        folder = out/body
        args = {k:profiles[body][k] for k in ('phenotype_kwargs','local_changes_kwargs')}
        model = m(**args)
        neutral = dict(np.load(folder/'neutral.npz'))
        top = dict(np.load(folder/'topology.npz'))
        same(model['rest_vertices'][0].numpy().astype(float)*100,neutral['vertices_cm'])
        same(model['rest_bone_heads'][0].numpy().astype(float)*100,neutral['bone_heads_cm'])
        same(model['rest_bone_poses'][0].numpy(),neutral['rest_bone_poses_m'])
        same(m.bone_labels,top['labels'])
        same(m.bone_parents,top['parents'])
        aux = ends(**args)
        same(ends.bone_labels,m.bone_labels)
        # The cached rig relocates root to pelvis. Never replace bind transforms by
        # auxiliary Blender poses. Retain endpoints separately for length diagnostics.
        aux_head = aux['rest_bone_heads'][0].numpy().astype(float)*100
        tails = aux['rest_bone_tails'][0].numpy().astype(float)*100
        np.savez(folder/'bone_ends_cm.npz', heads=aux_head,tails=tails)
        print(body,'head differences mm',10*np.linalg.norm(aux_head-neutral['bone_heads_cm'],axis=1)[:3],flush=True)
    build_meshes(out,matrix)


def build_meshes(out,matrix):
    rows = {}
    for body in 'SBT':
        folder = out/body
        neutral = dict(np.load(folder/'neutral.npz'))
        top = dict(np.load(folder/'topology.npz'))
        coarse = {**top, **neutral}
        individual, individual_mesh = refine(coarse)
        if body=='S':
            shared = individual
            template = {k:individual_mesh[k] for k in ('faces','uv_faces','uv')}
            # Reproduce the skinning weights using SF7's original transfer routine.
            # Neutral placeholders satisfy the unrelated tissue channels in transfer().
            # Only the resulting bone IDs and skinning weights are consumed here.
            rig = dict(np.load(matrix/body/'rig.npz'))
            for k in ('region_weights','mobility','target_mm','clearance_mm'):
                coarse[k] = np.ones((len(neutral['vertices_cm']),1))
            dense = transfer(coarse,shared,individual_mesh)
            for key in ('weights','indices'):
                same(dense[key],rig[key])
            np.savez_compressed(out/'stencil.npz',start=shared[0],ids=shared[1],weight=shared[2])
        vertices = apply(shared,neutral['vertices_cm'])
        reference = np.load(matrix/body/'surface.npz')
        rig = np.load(matrix/body/'rig.npz')
        for key,value in zip(['start','ids','weight'],shared):
            same(value,reference[key])
        for key,value in {**template,'vertices_cm':vertices}.items():
            same(value,reference[key])
            same(value,rig[key])
        for key in ('indices','weights'):
            same(dense[key],rig[key])
        for key in ('bone_heads_cm','rest_bone_poses_m','labels','parents'):
            same(coarse[key],rig[key])
        np.savez_compressed(folder/'dense.npz', **template, vertices_cm=vertices,
                            indices=dense['indices'],weights=dense['weights'])
        # The extra Loop stencils are not IDs. Count changed rows directly.
        equal = np.array_equal(individual_mesh['faces'], template['faces'])
        rows[body] = dict(own_faces_equal=equal,
            own_changed_triangle_rows=int(np.any(individual_mesh['faces']!=template['faces'],axis=1).sum()),
            own_changed_uv_triangle_rows=int(np.any(individual_mesh['uv_faces']!=template['uv_faces'],axis=1).sum()),
            shared_vertices_equal=True, shared_faces_equal=True, shared_weights_equal=True)
        print(body,rows[body],flush=True)
    (out/'subdivision.json').write_text(json.dumps(rows,indent=2)+'\n')


if __name__=='__main__':
    generate(Path(sys.argv[1]),Path(sys.argv[2]))
