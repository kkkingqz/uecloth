"""Перенос калибровки по вершинам и повторный расчёт целей на новом скелете."""
from pathlib import Path
import shutil
import sys
import numpy as np

lab = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(lab/'Reserve'),str(lab),str(lab.parent/'BakedWardrobe')]
from motion import correction
from motions import skinner
from SideFX.BodyTuning.surface import apply
from SecondaryMotion.prepare import anchors


def targets(source, output, rig, coarse, reserve, stencil):
    # Переносим мировое вращение общих костей. Новые ветки следуют за родителями.
    track = np.load(source/'targets.npz')
    names = np.load(source/'rig.npz')['labels'].tolist()
    h, parents = rig['bone_heads_cm'], rig['parents']
    index = track['index'].reshape(-1)
    first = np.unique(index,return_index=True)[1]
    old = track['m'][first]
    np.testing.assert_array_equal(old[index],track['m'])
    mat = np.empty((len(old),len(h),3,4))
    for i,name in enumerate(rig['labels']):
        if name in names:
            r=old[:,names.index(name),:,:3]
            mat[:,i,:,:3]=r
            # Геометрический центр вращения исходной дорожки остаётся на месте.
            if i==0:
                mat[:,i,:,3]=old[:,0,:,3]
            else:
                mat[:,i,:,3]=mat[:,parents[i]]@np.r_[h[i],1.] - r@h[i]
        else:
            mat[:,i]=mat[:,parents[i]]
    surface=skinner(coarse,coarse['vertices_cm'])
    inner=skinner(reserve,reserve['v']/10)
    knee=correction(coarse['vertices_cm']*10,rig)
    inner_knee=correction(reserve['v'],rig)
    p=np.empty((len(old),len(rig['vertices_cm']),3),'f')
    c=np.empty((len(old),len(reserve['v']),3),'f')
    raw={}
    if 'raw' in track.files:
        raw=dict(raw=np.empty_like(p),raw_core=np.empty_like(c))
    for j,m in enumerate(mat):
        skin=surface(m)*10
        core=inner(m)*10
        if raw:
            raw['raw'][j]=apply(stencil,skin)/1000
            raw['raw_core'][j]=core/1000
        p[j]=apply(stencil,knee(skin,m))/1000
        c[j]=inner_knee(core,m)/1000
    assert np.isfinite(p).all() and np.isfinite(c).all()
    np.testing.assert_allclose(p[index[0]],rig['vertices_cm']/100,atol=1.e-7)
    np.savez(output/'targets.npz',p=p,c=c,m=mat[index],index=index,tail=track['tail'],**raw)
    print(output,len(index),len(old),flush=True)


def build(root, motion, roll, basis, key):
    folder=root/'body'/key
    coarse=dict(np.load(folder/'topology.npz'),**dict(np.load(folder/'neutral.npz')))
    dense=dict(np.load(folder/'dense.npz'))
    reserve=dict(np.load(root/'reserve'/key/'Reserve.npz'))
    original=np.load(motion/key/'rig.npz')
    props={k:original[k] for k in ('zones','region_weights','mobility','target_mm','clearance_mm','mass_scale','fps') if k in original}
    np.testing.assert_array_equal(original['vertices_cm'],dense['vertices_cm'])
    rig={**coarse,**dense,**props,'body_id':key}
    sphere=np.load(root/'spheres'/key/'rig.npz')
    for field in sphere.files:
        if field.startswith('core_') or field in ('lookup','transform_cm'):
            rig[field]=sphere[field]
    np.testing.assert_array_equal(rig['labels'],reserve['labels'])
    base=root/'rigs'/key
    base.mkdir(parents=True,exist_ok=True)
    np.savez_compressed(base/'rig.npz',**rig)
    s=dict(np.load(root/'body/stencil.npz'))
    np.savez_compressed(base/'surface.npz',**s,**{k:dense[k] for k in ('vertices_cm','faces','uv','uv_faces')})
    shutil.copyfile(root/'reserve'/key/'Reserve.npz',base/'Reserve.npz')
    cache=dict(np.load(basis/key/'basis.npz'))
    # Физические поля записаны на материальных точках. Числовые ID восстановить по именам.
    cache['reps']=np.array([list(rig['labels']).index(n) for n in cache['bones']],dtype='i')
    np.savez_compressed(base/'basis.npz',**cache)
    np.save(base/'coeff.npy',anchors(rig,cache))
    for source,dest in ((motion,base),(roll,root/'roll'/key)):
        dest.mkdir(parents=True,exist_ok=True)
        targets(source/key,dest,rig,coarse,reserve,(s['start'],s['ids'],s['weight']))


if __name__ == '__main__':
    build(*map(Path,sys.argv[1:5]),sys.argv[5])
