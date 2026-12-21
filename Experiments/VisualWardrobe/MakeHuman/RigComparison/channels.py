"""Check relative bone motion in the stored wardrobe inputs, not only the joint names."""
import sys
from pathlib import Path
import numpy as np
from MotionHistory.prepare import unpack
from package_io import Package
from costs import save


def measure(out, resources):
    rows=[]
    for profile in 'BST':
        p = Package(out/profile/'fit/package')
        rig = p.get('body')
        names=list(rig['labels'])
        with (resources/'idle'/('Idle_'+profile+'.bin')).open('rb') as f:
            magic,n,j,_,_=np.fromfile(f,'<i4',5)
            assert magic==0x314c4449 and j==104
            idle=np.fromfile(f,'<f4',n*j*12).reshape(n,j,3,4).astype(float)
            idle[:,:,:,3]*=100 # Idle positions in metres. Other streams use cm.
        for source,clips in [('pack',unpack(resources/'pack',profile)[2]),
                             ('gait',unpack(resources/'gait/parts',profile)[2]),
                             ('idle',{'idle':idle}),
                             ('joined',{'joined':np.load(out/profile/'live/joined.npy')})]:
            for clip,t in clips.items():
                for side in 'LR':
                    i = names.index('breast.'+side)
                    j = rig['parents'][i]
                    assert names[j]=='spine02'
                    delta=t[:,i].astype(float)-t[:,j]
                    # Upper bound for a point up to 2 m from origin in rest space.
                    bound=2000*np.linalg.norm(delta[:,:,:3],axis=(1,2))+10*np.linalg.norm(delta[:,:,3],axis=1)
                    tip = rig['bone_heads_cm'][i]
                    head = delta@np.r_[tip,1.]
                    rows.append(dict(body=profile,source=source,clip=clip,side=side,n=len(t),
                                     head_mm=np.linalg.norm(head,axis=1).max()*10,
                                     basis_error=np.abs(delta[:,:,:3]).max(),bound_mm=bound.max()))
    save(out/'channels.csv',rows)


if __name__=='__main__':
    measure(*map(Path,sys.argv[1:]))
