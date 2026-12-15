"""T1. Reconstruct the kinematic surface, check contact and solve the idealized ring separately."""
import csv
import os
from pathlib import Path
import subprocess
import sys
import numpy as np
from warp.examples.benchmarks.benchmark_cloth_numpy import eval_springs

out=Path(sys.argv[1]).resolve()
root=Path((out/'cylinder.path').read_text().strip())
assert 'TRP_WHOLE_COMPLETE' in (root/'run.log').read_text()
checker=root/'tube-check'
subprocess.run(['g++','-O3','-std=c++17','-fopenmp',Path(__file__).with_name('tube-check.cpp'),'-o',checker],check=True)
angle=2*np.pi*np.arange(32)/32
unit=np.stack([np.cos(angle),np.sin(angle)],axis=1)
normal=np.column_stack((unit,np.zeros(32)))
ids=np.arange(32)
edges=np.stack((ids,np.roll(ids,-1)),axis=1)
chord=2*np.sin(np.pi/32)
# Independent static control. The Warp example supplies Hookean forces.
# Use mm and arbitrary force units. A 32-gon at radius r has radial reaction
# 2*sin(pi/32)*edge tension at each node. Normalize per-node force to strain.
def equilibrium(rest):
    def residual(depth):
        pos=(51-depth)*normal
        force=np.zeros_like(pos)
        eval_springs(pos,np.zeros_like(pos),edges,chord*rest,1/(chord**2*rest),0,force)
        return depth+50*np.mean(np.sum(normal*force,axis=1))
    lo,hi=0.,5.
    for _ in range(45):
        mid=(lo+hi)*.5
        if residual(mid)>0: hi=mid
        else: lo=mid
    value=(lo+hi)/2
    exact=np.clip(50*(51-rest)/(50+rest),0,5)
    assert abs(value-exact)<1e-8
    return value

rows=[]
for percent in (105,96,89,80):
    for mode in (1,2):
        name=f't1_{percent}_{mode}'
        a=np.genfromtxt(root/(name+'-response.csv'),delimiter=',',names=True)
        b=np.genfromtxt(root/(name+'.csv'),delimiter=',',names=True)
        raw=np.memmap(root/(name+'.raw'),mode='r',dtype=[('x','<f4',(5,32,3)),('v','<f4',(5,32,3)),('mask','u1',(5,32))])
        assert len(a)==len(b)==len(raw)==1680
        assert np.all(b['iterations']==5) and np.all(b['substeps']==1)
        assert np.all(b['position_error_mm']<1e-4)
        applied=a['applied_mm']
        np.testing.assert_allclose(applied[1:],0 if mode==1 else a['display_mm'][:-1],atol=5e-6)
        x=10*(raw['x']-[.23,.41,.37])
        assert abs(x[:,:,:,2]).max()<30
        strain=np.linalg.norm(x-np.roll(x,-1,axis=2),axis=3)*32/b['rest_mm'][:,None,None]-1
        np.testing.assert_allclose(strain.mean((1,2)),a['mean_hoop'],atol=1e-6)
        both=np.empty((len(a),18,32,3),np.float32)
        z=np.arange(-6,7)
        radius=50-applied[:,None]*np.clip((6-abs(z))/3,0,1)
        both[:,:13,:,:2]=radius[:,:,None,None]*unit
        both[:,:13,:,2]=10*z[:,None]
        both[:,13:]=x
        tmp=root/(name+'.tmp')
        (both/10).tofile(tmp)
        hits=np.fromstring(subprocess.check_output([checker,'hold',tmp],env={**os.environ,'OMP_NUM_THREADS':'4'}),sep=' ',dtype=int).reshape(len(a),3)
        tmp.unlink()
        hold=slice(720,960)
        rest=percent*.5
        ideal=equilibrium(rest)
        rows.append(dict(size=percent,feedback=mode==2,ideal_mm=round(ideal,4),
            collider_mm=round(applied[hold].mean(),4),display_mm=round(a['display_mm'][hold].mean(),4),
            oscillation_mm=round(np.ptp(applied[hold]),6),mean_pct=round(100*a['mean_hoop'][hold].mean(),4),
            peak_hold_pct=round(100*strain[hold].max(),4),peak_all_pct=round(100*strain.max(),4),
            min_gap_mm=round(a['min_gap_mm'].min(),5),cross_steps=int((hits[:,0]>0).sum()),
            self_steps=int((hits[:,1:]!=0).any(1).sum()),recovery_mm=round(a['display_mm'][-1],6),
            residual_speed_mm_s=round(np.sqrt(np.mean(np.sum((raw['v'][-240:]*10)**2,axis=3))).item(),5)))
with (out/'t1.csv').open('w') as f:
    w=csv.DictWriter(f,list(rows[0]),lineterminator='\n')
    w.writeheader()
    w.writerows(rows)
