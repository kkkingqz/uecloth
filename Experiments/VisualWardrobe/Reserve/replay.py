"""Check the exported joint terms and interpolated attachment points at clip peaks."""
from pathlib import Path
import sys
import numpy as np
from motion import (ORDER,CLIPS,read_mesh,compose,drive,skin_matrix,column,
                    table,correction)


def restore(data,name,v,rest,t):
    for part in ('knee','elbow'):
        for side in ('L','R'):
            key=f'{name}_{part}_{side}'
            if key+'_indices' not in data:
                continue
            i=data[key+'_indices']
            a,b=data[key+'_bones']
            if np.abs(t[a]-t[b]).max()<=1.e-6:
                continue
            w,k=data[key+'_factors'].T
            p=np.column_stack([rest[i],np.full(len(i),10.)])
            blend=(p@t[a].T)*(1-w[:,None])+(p@t[b].T)*w[:,None]
            v[i]+=k[:,None]*(blend-v[i])
    return v


def check(src,ue,root,b):
    folder=root/b
    data=dict(np.load(folder/'joints.npz'))
    dense=dict(np.load(src/b/'dense.npz'))
    rig=dict(np.load(src/b/'topology.npz'),**dict(np.load(src/b/'neutral.npz')))
    reserve=dict(np.load(folder/'Reserve.npz'))
    cuts=dict(np.load(folder/'sections.npz'))
    pts,ref,weights,_=read_mesh(ue/'shared.bin',True)
    rest=dict(skin=pts[ORDER.index(b)].astype(float)*10,reserve=reserve['v'],core=data['core_vertices_mm'])
    binding=compose(ref[ORDER.index(b)],rig['parents'])
    influences=dict(skin=weights,reserve=reserve,core=dict(indices=data['core_indices'],weights=data['core_weights']))
    matrices={name:skin_matrix(dict(vertices_cm=p/10,labels=data['labels'],indices=influences[name]['indices'],
                                    weights=influences[name]['weights'])) for name,p in rest.items()}
    apply={k:correction(p,rig,k=='skin') for k,p in rest.items()}
    rings=[key[:-6] for key in cuts if key.endswith('_edges')]
    for name in rings:
        layer=name.split('_')[-1]
        v=dense['vertices_cm']*10 if layer=='skin' else rest['reserve']
        np.testing.assert_allclose(interpolate(cuts,name,v),cuts[name+'_xyz'],atol=1e-9,rtol=0)
    for clip in CLIPS:
        track=np.load(src/b/(clip+'.npz'))
        i=int(track['peak'])
        t=drive(track['transform_cm'][i:i+1],rig['parents'],binding)[0][0]
        errors=[]
        vertices={}
        for layer,base in rest.items():
            raw=(matrices[layer]@column(t))*10
            vertices[layer]=restore(data,layer,raw.copy(),base,t)
            errors.append(np.linalg.norm(vertices[layer]-apply[layer](raw,t),axis=1).max())
        for name in rings:
            assert np.isfinite(interpolate(cuts,name,vertices[name.split('_')[-1]])).all()
        yield dict(body=b,clip=clip,frame=i,rings=len(rings),max_delta_mm=max(errors))


def interpolate(cuts,name,v):
    a,b=cuts[name+'_edges'].T
    t=cuts[name+'_fraction']
    return v[a]+t[:,None]*(v[b]-v[a])


if __name__=='__main__':
    src,ue=map(Path,sys.argv[1:3])
    root=Path.cwd()
    table(root/'summary/replay.csv',[r for b in sys.argv[3:] for r in check(src,ue,root,b)])
