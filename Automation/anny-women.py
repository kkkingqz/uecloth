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

# Centimetres, followed by Anny controls. Local changes are dimensionless.
styles=[
    ('A','Сбалансированная',168,.45,.44,.42,.54,.58,{'measure-waist-circ-incr':-.09}),
    ('B','Миниатюрная',160,.27,.36,.5,.32,.56,{'chin-width-incr':-.14,'measure-waist-circ-incr':-.08}),
    ('C','Спортивная',175,.43,.85,.30,.42,.64,{'measure-shoulder-dist-incr':.17,'torso-vshape-incr':.18,'measure-upperarm-circ-incr':.1}),
    ('D','Широкие бёдра',166,.57,.4,.45,.43,.57,{'measure-hips-circ-incr':.20,'measure-waist-circ-incr':-.16,'buttocks-volume-incr':.16,'measure-thigh-circ-incr':.1}),
    ('E','Полная',170,.80,.36,.50,.64,.48,{'measure-waist-circ-incr':-.06,'measure-hips-circ-incr':.08})]

def circumference_section(vertices,h):
    # Trace the central contour of the torso by connectivity of cut mesh edges.
    t=tri[(vertices[tri,2].min(1)<h)&(vertices[tri,2].max(1)>=h)]
    edges=np.stack([t,np.roll(t,-1,axis=1)],2).reshape(-1,2)
    p,q=vertices[edges.T]
    cross=(p[:,2]<h)!=(q[:,2]<h)
    p,q=p[cross],q[cross]
    points=p+(q-p)*((h-p[:,2])/(q[:,2]-p[:,2]))[:,None]
    links={}
    for i,pair in enumerate(np.sort(edges[cross],axis=1)):
        links.setdefault(tuple(pair),[]).append(i)
    next_index={}
    for i,j in links.values():
        next_index[i]=j
        next_index[j]=i
    start=int(np.argmin(abs(points[:,0])))
    index=start
    ring=[]
    while True:
        ring.append(points[index,:2])
        index=next_index[index^1]
        if index==start: break
        assert len(ring)<=len(points)
    assert min(p[0] for p in ring)<0<max(p[0] for p in ring)
    # A measuring tape bridges concavities. Compute the 2D convex hull.
    def chain(ordered):
        result=[]
        for p in ordered:
            while len(result)>1 and exporter.cross2(result[-1]-result[-2],p-result[-1])<=0:
                result.pop()
            result.append(p)
        return result
    ring.sort(key=tuple)
    hull=np.array(chain(ring)[:-1]+chain(reversed(ring))[:-1])
    return np.linalg.norm(hull-np.roll(hull,1,axis=0),axis=1).sum()

summary={}
for name,description,height,weight,muscle,proportions,cupsize,firmness,local in styles:
    params=dict(age=age,gender=1.,weight=weight,muscle=muscle,proportions=proportions,cupsize=cupsize,firmness=firmness)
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
        return max((circumference_section(v,h),h) for h in np.linspace(a,b,31))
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
