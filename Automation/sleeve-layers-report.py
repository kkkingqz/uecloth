"""Analyze the two garment surfaces separately in the moving forearm frame."""
import csv
import sys
from pathlib import Path

import numpy as np

out = Path(sys.argv[1])
cases = list(csv.DictReader((out/'trials.csv').open()))
pairs = {}
for filename,*counts in csv.reader((out/'pairs.csv').open()):
    pairs.setdefault(Path(filename).stem,[]).append([int(n) for n in counts])

def ramp(a,b):
    t=np.clip((np.arange(356)-a)/(b-a),0,1)
    return t*t*(3-2*t)

phase=ramp(60,120)-ramp(150,210)+ramp(240,260)-ramp(275,295)
def positions(case):
    return np.fromfile(out/(case['name']+'.f32'),'<f4').reshape(356,-1,24,3)

def perim(row):
    return 10*np.linalg.norm(row-np.roll(row,1,axis=1),axis=-1).sum(1)

def axes(angle,axis):
    c,s = np.cos(angle),np.sin(angle)
    r = np.tile(np.eye(3),(356,1,1))
    i,j = (axis+1)%3,(axis+2)%3
    r[:,i,i],r[:,j,j],r[:,i,j],r[:,j,i] = c,c,-s,s
    return r

def pose(x,r):
    return np.einsum('fij,f...j->f...i',r,x)

def key(case):
    return tuple(case[k] for k in ('raise_deg','peak_delta','drive','substeps','iterations'))

controls={key(c):perim(positions(c)[:,23]) for c in cases if c['contact']=='0' and c['name'] in pairs}
summary=[]
names=['outer_skin','outer_self','skin_self','inner_skin','outer_inner','inner_self']
print('trial                      skin   self   inter   hem@150 mm   peak mm  return mm   band mm   skin dr mm')
with (out/'motion.csv').open('w') as file:
    writer=csv.writer(file)
    writer.writerow(['name','step','elbow','lift','shift_mm','band_mm','skin_mm','compression_mm']+names)
    for case in cases:
        tag=case['name']
        if tag not in pairs and '--partial' in sys.argv: continue
        model=np.load(out/(case['fit']+'.npz'))
        x=positions(case)
        hits=np.array(pairs[tag])
        assert hits.shape==(356,6) and not hits[0].any(), (tag,hits[0])
        assert np.isfinite(x).all() and np.allclose(x[0],model['placed'],atol=1.e-5)
        assert x.shape[1]==29+21*int(model['layers'])
        lift=phase*np.radians(float(case['raise_deg']))
        flex=phase*np.radians(float(case['peak_delta']))
        shoulder=axes(lift,0)
        elbow=axes(flex,1)
        pivot=np.array([0.,0.,-float(case['upper_cm'])])
        local=pose(x-pivot,shoulder.transpose(0,2,1))+pivot
        # Check every vertex of the supported rings, not just their centres.
        fixed=[0,29]+([50] if x.shape[1]==71 else [])
        assert np.abs(local[:,fixed]-x[0,fixed]).max()<.001,tag
        assert np.abs(local[:,28]-pose(np.broadcast_to(x[0,28],x[:,28].shape),elbow)).max()<.001,tag
        angle=flex+float(model['angle'])
        distal=np.stack([np.sin(angle),np.zeros_like(angle),np.cos(angle)],1)
        along=(local[:,48].mean(1)*distal).sum(1)
        shift=10*(along-along[60])
        band,skin=perim(x[:,48]),perim(x[:,23])
        compression=(controls[key(case)]-skin)/(2*np.pi) if key(case) in controls else np.full(356,np.nan)
        valid=hits[60:]
        body=((valid[:,0]+valid[:,3])>0)
        own=((valid[:,1]+valid[:,5])>0)
        inter=valid[:,4]>0
        result=dict(name=tag,layers=int(model['layers']),rest_cuff_mm=int(model['cuff']),
                    mount_frames=(hits[:60].sum(1)>0).sum(),skin_frames=body.sum(),
                    self_frames=own.sum(),between_frames=inter.sum(),any_frames=(valid.sum(1)>0).sum(),
                    **{name+'_frames':n for name,n in zip(names,(valid>0).sum(0))},
                    shift_bent_mm=shift[150],peak_shift_mm=abs(shift[60:]).max(),return_mm=shift[-1],
                    band_mm=band[60],band_bent_mm=band[150],compression_mm=compression[60],
                    compression_bent_mm=compression[150])
        summary.append(result)
        print(f'{tag:26} {body.sum():4d} {own.sum():6d} {inter.sum():7d} {shift[150]:11.2f} {result["peak_shift_mm"]:10.2f} {shift[-1]:9.2f} {band[60]:9.2f} {compression[60]:9.2f}')
        for i in range(356):
            writer.writerow([tag,i,*(round(float(v[i]),4) for v in
                (np.degrees(angle),np.degrees(lift),shift,band,skin,compression)),*hits[i]])
with (out/'summary.csv').open('w') as f:
    writer=csv.DictWriter(f,fieldnames=summary[0].keys())
    writer.writeheader()
    writer.writerows(summary)
