"""Summarize recorded Chaos frames. Local diagnostics, not G0/G2 scoring."""
from pathlib import Path
import csv
import sys
import numpy as np

out = Path(sys.argv[1])
cases = list(csv.DictReader((out/'trials.csv').open()))
crossings = {}
for line in (out/'pairs.csv').read_text().splitlines():
    filename, *counts = line.split(',')
    crossings.setdefault(Path(filename).stem,[]).append(list(map(int,counts)))
norm = lambda a: np.linalg.norm(a,axis=-1)
perim = lambda a: norm(np.roll(a,1,axis=-2)-a).sum(-1)
def edges(a):
    # Exclude the three transition strips at the top fixing.
    a = a[...,3:,:,:]
    return np.concatenate([norm(b).reshape(*a.shape[:-3],-1) for b in (
        np.roll(a,1,axis=-2)-a, np.diff(a,axis=-3),
        np.roll(a[...,1:,:,:],-1,axis=-2)-a[...,:-1,:,:])],axis=-1)

def trajectory(name):
    return np.fromfile(out/(name+'.f32'),'<f4').reshape(356,50,24,3)

def ramp(a,b):
    t=np.clip((np.arange(356)-a)/(b-a),0,1)
    return t*t*(3-2*t)

def control_key(case):
    return tuple(case[k] for k in ['fit','iterations','substeps','peak_delta','drive'])

controls={control_key(c):trajectory(c['name']) for c in cases if c['contact']=='0'}
results=[]
print('case               body/cloth self skin   P95 %   hem mm   return mm    peak pairs')
with (out/'motion.csv').open('w') as file:
    w=csv.writer(file)
    w.writerow(['case','step','degrees','arm_cloth_pairs','cloth_self_pairs','arm_self_pairs',
                'edge_p95_pct','hem_shift_mm','skin_perim_mm','sleeve_perim_mm','compression_mm'])
    for c in cases:
        fit, name = c['fit'],c['name']
        model=np.load(out/(fit+'.npz'))
        x=trajectory(name)
        hits=np.asarray(crossings[name])
        assert hits.shape==(356,3) and not hits[0].any()
        assert np.isfinite(x).all() and np.allclose(x[0],model['placed'],atol=1e-5)
        assert np.max(norm(x[:,29]-x[0,29]))<.001
        a=np.radians(float(c['peak_delta']))*(ramp(60,120)-ramp(150,210)+ramp(240,260)-ramp(275,295))
        axis=np.stack([np.sin(a+model['angle']),np.zeros_like(a),np.cos(a+model['angle'])],1)
        p=x[0,28].mean(0)
        target=np.stack([p[0]*np.cos(a)+p[2]*np.sin(a),np.full_like(a,p[1]),p[2]*np.cos(a)-p[0]*np.sin(a)],1)
        assert np.max(norm(x[:,28].mean(1)-target))<.001
        sleeve=x[:,29:]
        change=100*(edges(sleeve)/edges(model['rest'][29:])-1)
        stretch=np.percentile(change,95,axis=1)
        hem=10*(sleeve[:,-1].mean(1)*axis).sum(1)
        hem-=hem[60]
        skin=10*perim(x[:,8])
        fabric=10*perim(sleeve[:,4])
        control = controls.get(control_key(c))
        compression=(10*perim(control[:,8])-skin)/(2*np.pi) if control is not None else np.full(356,np.nan)
        for t in range(356):
            w.writerow([name,t,round(float(np.degrees(a[t]+model['angle'])),2),*hits[t],
                        *(round(float(v[t]),4) for v in [stretch,hem,skin,fabric,compression])])
        stats=dict(name=name,first_hit=next(iter(np.where(hits[:,0]>0)[0]),-1),
            mount_hits=(hits[:60,0]>0).sum(),motion_hits=(hits[60:,0]>0).sum(),
            self_cloth=(hits[60:,1]>0).sum(),self_skin=(hits[60:,2]>0).sum(),
            peak_pairs=hits[60:,0].max(),p95_pct=np.percentile(change[60:],95),
            p99_pct=np.percentile(change[60:],99),max_pct=change[60:].max(),
            hem_bent_mm=hem[150],hem_max_mm=np.max(np.abs(hem[60:])),hem_return_mm=hem[-1],
            compression_mm=compression[60],compression_bent_mm=compression[150],
            sleeve_return_rms_mm=10*np.sqrt(np.mean(norm(sleeve[-1]-sleeve[60])**2)))
        results.append(stats)
        print(f"{name:21} {stats['motion_hits']:5} {stats['self_cloth']:4} {stats['self_skin']:4} {stats['p95_pct']:8.2f} {hem[150]:9.2f} {hem[-1]:9.2f} {stats['peak_pairs']:7}")
with (out/'summary.csv').open('w') as f:
    w=csv.DictWriter(f,fieldnames=results[0].keys())
    w.writeheader()
    w.writerows(results)
