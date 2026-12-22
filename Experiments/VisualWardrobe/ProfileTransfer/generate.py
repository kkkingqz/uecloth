"""Materialize one or more Anny profiles using a shared V01.1 template."""
import json
import re
import shutil
import sys
import time
import traceback
from pathlib import Path
import anny
from anny.shape_distribution import SimpleShapeDistribution
import numpy as np
import torch
from scipy.optimize import brentq
from scipy.sparse import csr_matrix

here=Path(__file__).resolve().parent
sys.path[:0]=[str(here.parent/'Reserve'),str(here.parents[1]/'BakedWardrobe'),str(here.parents[2]/'Automation')]
from sections import chain
from motions import CLIPS,check,matrices,table
from torso_section import circumference_section


def bind(top,n):
    h=n['bone_heads_cm']
    w=n['rest_bone_poses_m'].astype(float)
    w[:,:3,3]*=100
    np.testing.assert_array_equal(w[:,:3,3],h)
    np.testing.assert_allclose(np.linalg.det(w[:,:3,:3]),1,atol=1e-6,rtol=0)
    inverse=np.linalg.inv(w)
    local=w.copy()
    local[1:]=inverse[top['parents'][1:]]@w[1:]
    return dict(world=w,inverse=inverse,local=local,heads=h,parents=top['parents'],labels=top['labels'])


def fit_height(height_of,target,xtol=1e-7):
    """Коэффициент height Anny для роста target см. Зависимость от коэффициента может быть нелинейной."""
    lo,hi=height_of(0.),height_of(1.)
    if not min(lo,hi)<target<max(lo,hi):
        raise ValueError(f'Рост {target} см недостижим для этой фигуры: доступно {min(lo,hi):.1f}…{max(lo,hi):.1f} см')
    return float(brentq(lambda h:height_of(h)-target,0.,1.,xtol=xtol))


def resolve_shape(model,measure,age,profile,top,dense,refine):
    local_key='local_changes_kwargs' if 'local_changes_kwargs' in profile else 'local_changes'
    local=profile[local_key].copy()
    if 'phenotype_kwargs' in profile:
        params=profile['phenotype_kwargs'].copy()
        if age is not None:
            params['age']=age
    else:
        params=dict(age=age,gender=profile.get('gender',1.),**{k:profile[k] for k in ('weight','muscle','proportions','cupsize','firmness')})
    if set(local)-set(model.local_change_labels):
        raise ValueError('unknown Anny channel')
    def pose(values):
        return model(phenotype_kwargs=values,local_changes_kwargs=local)
    def geometry():
        # Прямой коэффициент height передаём без подбора и обратного округления.
        values=params.copy()
        if 'height_cm' in profile:
            values['height']=fit_height(lambda h:float(measure.height(pose(dict(params,height=h))['rest_vertices']))*100,
                                        profile['height_cm'])
        result=pose(values)
        vertices=result['rest_vertices'][0].numpy().astype(float)*100
        heads=result['rest_bone_heads'][0].numpy().astype(float)*100
        if 'height_cm' in profile and abs(np.ptp(vertices[:,2])-profile['height_cm'])>=.05:
            raise ValueError(f"Рост {np.ptp(vertices[:,2]):.2f} см вместо {profile['height_cm']} см: "
                             'рост Anny не совпадает с высотой сетки')
        waist=vertices[measure.waist_vertex_indices,2].mean()
        # У MakeHuman корневая кость расположена позади талии.
        center=np.array([0.,heads[0,1],waist])
        if 'breast.L' in top['labels']:
            center=vertices[measure.waist_vertex_indices].mean(0)
        ring=chain((refine@vertices)*10,dense['faces'],center*10,np.array([0.,0.,1.]))
        if ring is None:
            raise ValueError('Нет замкнутого сечения талии')
        return vertices,heads,result,waist,values,ring
    if 'waist_mm' in profile:
        key='measure-waist-circ-incr'
        def difference(k):
            local[key]=float(k)
            return geometry()[-1][1]['length_mm']-profile['waist_mm']
        ends=[difference(k) for k in (-.95,.95)]
        if ends[0]*ends[1]>0:
            lo,hi=sorted(profile['waist_mm']+e for e in ends)
            raise ValueError(f"Талия {profile['waist_mm']} мм недостижима для этой фигуры: "
                             f'доступно {lo:.0f}…{hi:.0f} мм')
        local[key]=float(brentq(difference,-.95,.95,xtol=1e-6))
    v,h,result,waist,values,ring=geometry()
    poses=result['rest_bone_poses'][0].numpy()
    j=dict(zip(top['labels'],h))
    shoulder=j['upperarm01.L'][2]
    hip=j['upperleg01.L'][2]
    def widest(z0,z1):
        return max((circumference_section(v,top['faces'],z),z) for z in np.linspace(z0,z1,31))[1]
    height=profile.get('height_cm',np.ptp(v[:,2]))
    neutral=dict(vertices_cm=v,bone_heads_cm=h,rest_bone_poses_m=poses,waist_z=waist,
                 bust_z=widest(waist+.35*(shoulder-waist),shoulder-.105*height/2),
                 hips_z=widest(hip-.028*height,hip+.05*height))
    resolved={k:v for k,v in profile.items() if k!='waist_mm'}
    resolved[local_key]=local
    args=dict(phenotype_kwargs=values,local_changes_kwargs=local)
    tails=result['rest_bone_tails'][0].numpy().astype(float)*100
    width,depth=np.ptp(ring[0]['xyz'],axis=0)[:2]
    stats=dict(height_cm=np.ptp(v[:,2]),waist_mm=ring[1]['length_mm'],width_mm=width,depth_mm=depth)
    return neutral,tails,resolved,args,stats


def make(model,measure,age,profile,top,dense,refine,folder):
    start=time.monotonic()
    neutral,_,resolved,_,stats=resolve_shape(model,measure,age,profile,top,dense,refine)
    (folder/'profile.json').write_text(json.dumps(resolved,indent=2,ensure_ascii=False)+'\n')
    np.savez_compressed(folder/'neutral.npz',**neutral)
    np.savez_compressed(folder/'topology.npz',**top)
    np.savez_compressed(folder/'bind_cm.npz',**bind(top,neutral))
    np.savez_compressed(folder/'dense.npz',**dict(dense,vertices_cm=refine@neutral['vertices_cm']))
    prepared=time.monotonic()
    for name in CLIPS:
        t,u,peak,m=matrices(name,top,neutral)
        check(name,top,neutral,peak,m)
        np.savez_compressed(folder/(name+'.npz'),seconds=t,envelope=u,peak=peak,transform_cm=m)
    return dict(stats,shape_s=prepared-start,tracks_s=time.monotonic()-prepared)


def export(template,out,profiles):
    torch.set_num_threads(3)
    torch.set_grad_enabled(False)
    start=time.monotonic()
    model=anny.Anny(rig='anny',topology='anny',skinning_method='lbs',phenotypes='all',local_changes='default').float()
    age=float(SimpleShapeDistribution(model).morphological_age_mapping.morphological_to_anny_age(torch.tensor([25.])))
    measure=anny.Anthropometry(model)
    print(anny.__version__,torch.__version__,'init_s',time.monotonic()-start,flush=True)
    top=dict(np.load(template/'S/topology.npz'))
    for k,value in dict(faces=model.faces.numpy(),indices=model.vertex_bone_indices.numpy(),
                        weights=model.vertex_bone_weights.numpy(),labels=model.bone_labels,parents=model.bone_parents,
                        uv=model.texture_coordinates.numpy(),uv_faces=model.face_texture_coordinate_indices.numpy()).items():
        np.testing.assert_array_equal(value,top[k])
    dense=dict(np.load(template/'S/dense.npz'))
    s=np.load(template/'stencil.npz')
    refine=csr_matrix((s['weight'],s['ids'],s['start']),shape=(68558,13718))
    shutil.copyfile(template/'stencil.npz',out/'stencil.npz')
    rows=[]
    reserved={'Editor','BodyCache','summary','Precision16','ControlTrial'}
    if reserved.intersection(profiles):
        raise ValueError('profile ID overlaps a working directory')
    for b,profile in profiles.items():
        if not re.fullmatch('[A-Za-z][A-Za-z0-9_]*',b):
            raise ValueError('invalid profile ID')
        folder=out/b
        folder.mkdir()
        try:
            row=make(model,measure,age,profile,top,dense,refine,folder)
            rows.append(dict(body=b,**row))
            table(out/'shapes.csv',rows)
            print(b,row,flush=True)
        except Exception:
            (folder/'generation-error.log').write_text(traceback.format_exc())
            print(b,'generation-error',traceback.format_exc(),flush=True)
    if not rows:
        raise RuntimeError('no generated bodies')


if __name__=='__main__':
    export(Path(sys.argv[1]),Path(sys.argv[2]),json.loads(Path(sys.argv[3]).read_text()))
