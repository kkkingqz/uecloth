"""Continuation of the slide estimate, independent of the visual mesh or Blender state."""
import sys
from pathlib import Path
import numpy as np
from history import read,predict
from prepare import write,fresh

base,cache,prediction=map(Path,sys.argv[1:])
out=fresh('Anny_A_length_cache_resume')
keys=read(cache/'pose.csv')
rows=[]
for size in (30,34):
    lines=np.array([[r['line_'+str(i)] for i in range(9)] for r in keys[keys['size']==size]])
    table=lines.reshape(18,3,9)[:,[0,2],:].astype('f')
    for track,stop in [('common',435),('paths',140)]:
        angles=read(base/track/'scenario.csv')['elbow_delta_deg']
        baseline=predict(table,angles)
        for rep in range(1,4):
            t=np.fromfile(prediction/f'{size}_history.bin','f').reshape(18,2,9)
            assert np.array_equal(table,t)
            assert np.array_equal(baseline,predict(t,angles))
            s=0.
            for a in angles[:stop+1]:
                u=15.5*a/68
                s+=(u-s)*(.19 if u>s else .085)
            path=out/f'{track}_{size}_{rep}.bin'
            np.array([s],dtype='<f8').tofile(path)
            resumed=predict(t,angles[stop+1:],np.fromfile(path,'<f8')[0])
            lost=predict(t,angles[stop+1:])
            assert np.array_equal(resumed,baseline[stop+1:])
            rows.append(dict(size=size,track=track,repeat=rep,last_saved=stop,state_mm=s,
                             resume_error_mm=abs(resumed-baseline[stop+1:]).max(),reset_error_mm=abs(resumed-lost).max()))
write(out/'resume.csv',rows)
