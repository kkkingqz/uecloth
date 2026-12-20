"""Export rest-space support and per-vertex joint terms for future playback trials."""
from pathlib import Path
import sys
import numpy as np
from motion import ORDER,read_mesh,knee_weights,elbow_weights,table


def export(src,ue,root,bodies):
    rows=[]
    for b in bodies:
        folder=root/b
        rig=dict(np.load(src/b/'topology.npz'),**dict(np.load(src/b/'neutral.npz')))
        original=np.load(src/b/'dense.npz')
        reserve=np.load(folder/'Reserve.npz')
        core=np.load(folder/'bound.npz')
        pts,ref,weights,_=read_mesh(ue/'shared.bin',True)
        skin=pts[ORDER.index(b)].astype(float)*10
        np.testing.assert_allclose(skin,original['vertices_cm']*10,atol=.0002,rtol=0)
        data=dict(labels=rig['labels'],core_vertices_mm=core['minimum_mm'],core_faces=core['minimum_faces'],
                  core_weights=core['minimum_weights'],core_indices=core['minimum_indices'])
        for name,vertices in [('skin',skin),('reserve',reserve['v']),('core',core['minimum_mm'])]:
            for part,fn,gain in [('knee',knee_weights,1.),('elbow',elbow_weights,.94)]:
                if part=='elbow' and name!='skin':
                    continue
                for side,term in zip(('L','R'),fn(vertices,rig)):
                    ids,upper,lower,w,mix=term
                    prefix='_'.join((name,part,side))
                    data[prefix+'_indices']=ids.astype('i')
                    data[prefix+'_bones']=np.array([upper,lower],dtype='i')
                    data[prefix+'_factors']=np.stack((w,mix*gain),1)
                    rows.append(dict(body=b,surface=name,part=part,side=side,vertices=len(ids),
                                     upper=rig['labels'][upper],lower=rig['labels'][lower],gain=gain))
        np.savez_compressed(folder/'joints.npz',**data)
    table(root/'summary/joints.csv',rows)


if __name__=='__main__':
    export(Path(sys.argv[1]),Path(sys.argv[2]),Path.cwd(),sys.argv[3:])
