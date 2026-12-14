"""Produce editable Anny presets in the same coordinates as the original TRP export."""
import csv
import importlib.util
import json
import sys
from pathlib import Path

import anny
from anny.shape_distribution import SimpleShapeDistribution
import numpy as np
import torch
from torso_section import circumference_section

out=Path(sys.argv[1])
spec=importlib.util.spec_from_file_location('exporter',Path(__file__).with_name('anny-export.py'))
exporter=importlib.util.module_from_spec(spec)
spec.loader.exec_module(exporter)
torch.set_num_threads(4)
torch.set_grad_enabled(False)
m=anny.Anny(rig='anny',topology='anny',skinning_method='lbs',phenotypes='all',local_changes='default').float()
mapping=SimpleShapeDistribution(m).morphological_age_mapping
age=float(mapping.morphological_to_anny_age(torch.tensor([25.])))
assert abs(float(mapping.anny_to_morphological_age(torch.tensor([age])))-25)<.001
measure=anny.Anthropometry(m)
tri=m.faces.numpy()
labels=m.bone_labels
np.savez_compressed(out/'topology.npz',faces=tri,indices=m.vertex_bone_indices.numpy(),
    weights=m.vertex_bone_weights.numpy(),labels=labels,parents=m.bone_parents,
    uv=m.texture_coordinates.numpy(),uv_faces=m.face_texture_coordinate_indices.numpy())

config=json.loads((exporter.SOURCE/'women.json').read_text())
styles=config['profiles']
selected=sys.argv[2] if len(sys.argv)>2 else config['primary']
if selected not in styles:
    raise ValueError(f'Unknown Anny profile {selected}')
if len(sys.argv)>2:
    styles={selected:styles[selected]}

summary={}
for name,style in styles.items():
    description=style['description']
    height=style['height_cm']
    local=style['local_changes']
    params=dict(age=age,gender=1.)
    params.update((k,style[k]) for k in ('weight','muscle','proportions','cupsize','firmness'))
    def compute(h):
        return m(phenotype_kwargs={**params,'height':h},local_changes_kwargs=local)
    low,high=(float(measure.height(compute(t)['rest_vertices']))*100 for t in (0.,1.))
    params['height']=(height-low)/(high-low)
    assert 0<params['height']<1
    data=compute(params['height'])
    v=data['rest_vertices'][0].numpy().astype(float)*100
    heads=data['rest_bone_heads'][0].numpy().astype(float)*100
    def joint(label): return heads[labels.index(label)]
    actual=np.ptp(v[:,2])
    assert abs(actual-height)<.05 and np.isfinite(v).all()
    r,perimeters,origin,basis=exporter.arm(v,tri,joint('upperarm01.L'),joint('lowerarm01.L'))
    waist_z=float(v[measure.waist_vertex_indices,2].mean())
    shoulder_z=joint('upperarm01.L')[2]
    hip_z=joint('upperleg01.L')[2]
    def widest(a,b):
        return max((circumference_section(v,tri,h),h) for h in np.linspace(a,b,31))
    chest=widest(waist_z+.35*(shoulder_z-waist_z),shoulder_z-.105*height/2)
    hips=widest(hip_z-.028*height,hip_z+.05*height)
    dims=dict(height=actual,bust=chest[0],waist=float(measure.waist_circumference(data['rest_vertices']))*100,
              hips=hips[0],arm=perimeters[len(r)//2],shoulder_span=2*joint('upperarm01.L')[0])
    record=dict(description=description,morphological_age=25,phenotype_kwargs=params,local_changes_kwargs=local,
                measures_cm={key:round(float(value),1) for key,value in dims.items()})
    summary[name]=record
    print(name,record['measures_cm'],'planes',chest[1],waist_z,hips[1],flush=True)
    np.savez_compressed(out/f'{name}.npz',vertices_cm=v,bone_heads_cm=heads,
        rest_bone_poses_m=data['rest_bone_poses'][0].numpy(),arm_center_cm=origin,arm_basis=basis,arm_radius_cm=r,
        arm_perimeter_cm=perimeters,waist_z=waist_z,bust_z=chest[1],hips_z=hips[1])
(out/'profiles.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
with (out/'measurements.csv').open('w') as f:
    writer=csv.writer(f)
    writer.writerow(['id','description',*dims])
    for name,g in summary.items(): writer.writerow([name,g['description'],*g['measures_cm'].values()])

# Keep an independent copy so that a later experiment cannot edit the source preset.
(out/'base.npz').write_bytes((out/f'{selected}.npz').read_bytes())
(out/'profile.txt').write_text(selected+'\n')
