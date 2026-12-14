"""Cut an integral 30 mm cuff and optionally insert a separate tight undersleeve."""
import csv
import sys
from pathlib import Path
import numpy as np

out, series = Path(sys.argv[1]), sys.argv[2]
loose = np.load(out/'loose.npz')
close = np.load(out/'close.npz')
arm, weights = loose['placed'][:29], loose['weights']
centers, normals = loose['centers'][4:-4,None,:], loose['normals'][4:-4]
surface = arm[4:-4]
sides = surface.shape[1]
circ = 2*sides*np.sin(np.pi/sides)
cache = set()

def garment(cuff, layers, transition=4):
    key = f'c{cuff}-l{layers}-t{transition}'
    if key in cache:
        return key
    cache.add(key)
    # The cut blends into the last two bands. No pins or drive on the cuff.
    rest = loose['rest'].copy()
    placed = loose['placed'].copy()
    outer = rest[29:] - [0,32,0]
    if cuff:
        taper = np.clip((np.arange(21)-18+transition)/transition,0,1)[:,None,None]
        outer += taper*(centers+normals*(cuff/10/circ)-outer)
    if layers==2:
        # The outer shoulder seam must start outside both inner surfaces.
        outer[:3] += normals[:3]*np.array([.68,.45,.22])[:,None,None]
    rest[29:] = outer+[0,32,0]
    gap = .72 if layers==1 else 1.45
    radii = np.maximum(np.linalg.norm(surface-centers,axis=2)+gap,np.linalg.norm(outer-centers,axis=2))
    placed[29:] = centers+normals*radii[:,:,None]
    placed[29] = outer[0]
    if layers==2:
        rest = np.concatenate((rest,close['rest'][29:]-[0,64,0]))
        placed = np.concatenate((placed,close['placed'][29:]))
    limits = np.full(rest.shape[:2],80.)
    limits[:29] = 1.8
    limits[[0,28,29]]=0.
    if layers==2:
        limits[50]=0.
    skin = np.zeros_like(limits)
    skin[:29] = weights
    with (out/(key+'.bin')).open('wb') as f:
        np.array([sides,29,21*layers],'<i4').tofile(f)
        np.array(-981*loose['basis'][:,2],'<f4').tofile(f)
        np.concatenate([rest,placed,skin[...,None],limits[...,None]],-1).astype('<f4').tofile(f)
    np.savez(out/(key+'.npz'),rest=rest,placed=placed,angle=loose['angle'],cuff=cuff,layers=layers)
    return key

with (out/'trials.csv').open() as f:
    fields=next(csv.reader(f))+['raise_deg','upper_cm']
with (out/'trials.csv').open('w') as f:
    writer=csv.writer(f,lineterminator='\n')
    writer.writerow(fields)
    def trial(name,cuff,layers,lift=30,delta=55,k=.995,bend=.97,friction=.45,thick=.20,sub=4,contact=1,transition=4):
        fit=garment(cuff,layers,transition)
        writer.writerow([name,fit,k,bend,friction,6,sub,delta,contact,.91,40,thick,1,0,lift,float(loose['upper_cm'])])
    for layers in (1,2):
        tag=f'l{layers}-'
        if series=='survey':
            for cuff in (0,210,240,270):
                for motion,lift in [('elbow',0),('both',30)]:
                    trial(tag+f'c{cuff}-'+motion,cuff,layers,lift)
            trial(tag+'shoulder',240,layers,delta=0)
            trial(tag+'control',240,layers,contact=0)
        elif series=='tune':
            for cuff in (210,240):
                for bend in (.99,1.):
                    trial(tag+f'c{cuff}-b{round(bend*100)}',cuff,layers,bend=bend)
            trial(tag+'more-grip',210,layers,friction=.65)
            trial(tag+'less-grip',210,layers,friction=.25)
            trial(tag+'short',210,layers,transition=2)
            trial(tag+'long',210,layers,transition=6)
            trial(tag+'thin',210,layers,thick=.15)
            trial(tag+'control',210,layers,contact=0)
        elif series=='repeat':
            for rep in range(1,4):
                for cuff in (0,210,240):
                    trial(tag+f'c{cuff}-run{rep}',cuff,layers,bend=1.)
            trial(tag+'long',210,layers,transition=6)
            trial(tag+'control',210,layers,contact=0)
        else:
            raise ValueError(series)
