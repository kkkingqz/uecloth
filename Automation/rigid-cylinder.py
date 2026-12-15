"""Per-substep geometry and strain. No solver edits or interpretation as pressure."""
import csv
import os
from pathlib import Path
import subprocess
import sys

import numpy as np

root = Path(sys.argv[1]).resolve()
checker = root/'tube-check'
subprocess.run(['g++','-O3','-std=c++17','-fopenmp',Path(__file__).with_name('tube-check.cpp'),'-o',checker],check=True)
summary = []
ang = 2*np.pi*np.arange(32)/32
unit = np.stack([np.cos(ang),np.sin(ang)],axis=1)
for path in sorted(root.glob('rest*.csv')):
    data = np.genfromtxt(path, delimiter=',', names=True)
    assert (data['iterations']==5).all() and (data['substeps']==1).all()
    n = len(data)
    moving = 'cycle' in path.name
    assert n == (720 if 'out' not in path.name else 5280 if moving else 7680)
    assert (data['step']==np.arange(1,n+1)).all()
    raw = np.memmap(path.with_suffix('.raw'),mode='r',dtype=[('x','<f4',(5,32,3)),('v','<f4',(5,32,3)),('candidate','u1',(5,32))])
    x = 10*(raw['x'] - [.23,.41,.37])
    mask = raw['candidate'].astype(bool)
    assert np.isfinite(x).all() and np.isfinite(raw['v']).all()
    assert (mask.sum((1,2))==data['kin_candidates']).all()
    radius = data['radius_mm']
    assert np.max(abs(x[:,:,:,2])) < 60
    # Reconstruct the verified kinematic prism. Use the project triangle checker
    # and a signed vertex test since an entire cuff can end up inside the prism.
    tmp = root/'tube.tmp'
    with tmp.open('wb') as f:
        for start in range(0,n,240):
            rr = radius[start:start+240]
            both = np.empty((len(rr),18,32,3),np.float32)
            both[:,:13,:,:2] = rr[:,None,None,None]*unit
            both[:,:13,:,2] = 10*np.arange(-6,7)[:,None]
            both[:,13:] = x[start:start+240]
            (both/10).tofile(f)
    report = subprocess.check_output([checker,'hold',tmp],env={**os.environ,'OMP_NUM_THREADS':'6'})
    tmp.unlink()
    hits = np.fromstring(report, dtype=int, sep=' ').reshape(n,3)
    # Distance along the nearest face normal of the regular 32-gon.
    phi = np.arctan2(x[:,:,:,1],x[:,:,:,0])%(np.pi/16) - np.pi/32
    radial = np.linalg.norm(x[:,:,:,:2],axis=3)
    gap = radial*np.cos(phi)-radius[:,None,None]*np.cos(np.pi/32)
    length = np.linalg.norm(x-np.roll(x,-1,axis=2),axis=3)
    strain = 100*(length*32/data['rest_mm'][:,None,None]-1)
    # Dimensionless proxy in percent, using the two neighboring hoop edges.
    local = .5*(strain+np.roll(strain,1,axis=2))
    proxy = np.where(mask & (gap>=0) & (gap<=1.001),np.maximum(local,0),0)
    cross = (hits[:,0]>0) | (gap.min((1,2))<0)
    high = strain.max((1,2))>10
    bad = np.flatnonzero(cross | high | (hits[:,2]>0))
    if len(bad):
        i = bad[0]
        np.savez(root/(path.stem+'-onset.npz'), step=i+1, x_mm=x[i],v_mm_s=raw['v'][i]*10,
                 gap_mm=gap[i],strain_pct=strain[i], candidates=mask[i],radius_mm=radius[i],hits=hits[i])
    # Geometric estimate on the closest prism feature, independent of Chaos
    # timers. A vertex near a corner projects to the finite segment endpoint.
    for step in ([480,720,960] if moving else [n]):
        i = step-1
        angle = np.arctan2(x[i,:,:,1],x[i,:,:,0])
        side = np.floor((angle%(2*np.pi))/(np.pi/16)).astype(int)%32
        a = radius[i]*unit[side]
        ab = radius[i]*unit[(side+1)%32]-a
        alpha = np.clip(((x[i,:,:,:2]-a)*ab).sum(-1)/(ab*ab).sum(-1),0,1)
        closest = x[i].copy()
        closest[:,:,:2] = a+alpha[:,:,None]*ab
        normal = np.zeros_like(closest)
        normal[:,:,:2] = ab[:,:,::-1]*[1,-1]
        normal /= np.linalg.norm(normal,axis=-1,keepdims=True)
        assert ((normal*closest).sum(-1)>0).all()
        np.savez(root/(path.stem+f'-contact-{step}.npz'),cloth_mm=x[i],point_mm=closest,
                 face_normal=normal,side=side,candidates=mask[i],proxy_pct=proxy[i])
    avg = proxy.mean((1,2))
    speeds = np.linalg.norm(raw['v'][-480:]*10,axis=3)
    def first(series):
        found = np.flatnonzero(series)
        return int(found[0]+1) if len(found) else ''
    summary.append(dict(name=path.stem,steps=n,cross=int(cross.sum()),self=int((hits[:,2]>0).sum()),
        first_cross=first(cross),first_over_10=first(high),over_10=int(high.sum()),
        min_vertex_gap_mm=gap.min(),end_radius_mm=radial[-1].mean(),
        peak_edge_pct=strain.max(),mean_end_pct=strain[-1].mean(),
        candidates_max=mask.sum((1,2)).max(),candidate_samples_beyond_1mm=int((mask & (gap>1.001)).sum()),
        proxy_end_pct=avg[-1],proxy_min_radius_pct=avg[719::480].mean() if moving else '',
        vel_error_mm_s=data['velocity_error_mm_s'].max(),pos_error_mm=data['position_error_mm'].max(),
        update_median_us=np.median(data['update_us']),solver_median_us=np.median(data['solver_us']),
        solver_p95_us=np.percentile(data['solver_us'],95),last2s_rms_mm_s=np.sqrt(np.mean(speeds**2))))
    np.savetxt(root/(path.stem+'-steps.txt'),np.c_[data['step'],gap.min((1,2)),hits,strain.max((1,2)),avg],
               header='step min_gap_mm cross skin_self cuff_self max_hoop_strain_pct proxy_pct',fmt='%.7g')
assert len(summary)==10
with (root/'summary.csv').open('w') as f:
    w=csv.DictWriter(f,fieldnames=list(summary[0]),lineterminator='\n')
    w.writeheader()
    for row in summary:
        w.writerow({k:round(float(v),5) if isinstance(v,(float,np.floating)) else v for k,v in row.items()})
