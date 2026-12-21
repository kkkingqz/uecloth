"""V04.3 stationary inputs for SF7. Only the initial envelope changes with the rig."""
from pathlib import Path
import sys
import numpy as np
from scipy.spatial import cKDTree

here=Path(__file__).resolve().parents[2]/'BakedWardrobe/SideFX/PatternShowcase'
sys.path.insert(0,str(here))
from place import audit

p,archive,out=map(Path,sys.argv[1:4])
name=sys.argv[4]
path=p/name
src=archive/'S'
controls=dict(np.load(path/'controls.npz'))
rig={**dict(np.load(path/'topology.npz')),**dict(np.load(path/'neutral.npz')),**dict(np.load(path/'dense.npz'))}
old=dict(np.load(src/'rig.npz'))
np.testing.assert_array_equal(old['faces'],rig['faces'])
np.testing.assert_array_equal(old['mobility']>0,controls['mobility']>0)
w=controls['region_weights'][:,1:]
fraction=w.sum(axis=1)
mass=np.divide(w@controls['scale'][1:],fraction,out=np.ones(len(w)),where=fraction>0)
# Private SF7 compatibility slot. No B assets are read from that slot.
rig.update(body_id='B',profile=name,region_weights=controls['region_weights'],zones=controls['zones'],
           mobility=controls['mobility'].astype('f'),target_mm=controls['depth_mm'].astype('f'),
           clearance_mm=controls['gap_mm'].astype('f'),mass_scale=mass.astype('f'),fps=60)
np.savez(out/'rig.npz',**rig)
x=rig['vertices_cm']*10
core=np.load(path/'Reserve.npz')['v']
stand=np.load(path/'stand.npz')['transform_cm'][0]
np.savez(out/'block0/targets.npz',p=(x[None]/1000).astype('f'),c=(core[None]/1000).astype('f'),
         index=np.zeros(122,int),m=np.repeat(stand[None],122,axis=0),tail=np.zeros(122,bool))
print(name,x.shape,core.shape,flush=True)
a=old['vertices_cm']*10
tree=cKDTree(a)
for code in (['W09','W21','W30','W44','W49'] if name=='Mid' else ['W44']):
    g=dict(np.load(src/(code+'.npz')))
    v=g['start']*1000
    d,i=tree.query(v,256)
    weight=1/(d**2+15**2)
    q=v+np.einsum('ij,ijk->ik',weight,(x-a)[i])/weight.sum(1)[:,None]
    hits=audit(x[None],rig['faces'],q[None],g['f'])[0]
    print(name,code,'start',*hits[:2],flush=True)
    if not hits[:2].any():
        np.savez(out/(code+'.npz'),**{**g,'start':q/1000})
