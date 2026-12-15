"""Coverage on recorded geometry. Count unique face/time samples, no forces."""
import csv,ctypes as ct,sys
from pathlib import Path
import numpy as np
out,src,sleeves=map(Path,sys.argv[1:])
func=ct.CDLL(str(out/'samples.so')).samples
func.restype=None
func.argtypes=[ct.c_int,ct.c_int,ct.c_void_p,ct.c_int,ct.c_void_p,ct.c_int,ct.c_void_p,ct.c_void_p]
rows=[]
def audit(name,x,body,cloth):
    a=np.zeros((len(x),len(cloth)),np.uint8)
    x=np.ascontiguousarray(x,dtype='<f4')
    body,cloth=[np.ascontiguousarray(v,dtype='<i4') for v in (body,cloth)]
    func(len(x),x.shape[1],x.ctypes.data,len(body),body.ctypes.data,len(cloth),cloth.ctypes.data,a.ctypes.data)
    np.save(out/(name+'-mask.npy'),a)
    cross=(a&1)>0
    onset=cross[1:]&~cross[:-1]
    for label,mask in [('vertex',2),('mid',4),('center',8),('virtual',12),('any',14)]:
        near=(a&mask)>0
        alerts=near[:-1]&~cross[:-1]
        row=[name,label,a.size,cross.sum(),(near&cross).sum(),onset.sum(),(alerts&onset).sum(),alerts.sum(),(alerts&~onset).sum()]
        print(*row,flush=True)
        rows.append(row)
s=np.load(src/'neutral/B03_close.npz')
for label in ['close','loose']:
    x=np.fromfile(sleeves/'fixed'/(label+'-FPS60.f32'),'<f4').reshape(-1,1200,3)
    np.testing.assert_allclose(x[0,:696],s['body_m'][0]*100,atol=.0001)
    audit(label,x,s['body_tri'],s['cloth_tri']+696)
for mode,width in [('Limited','100'),('LargerLimited','116')]:
    d=Path((src/(mode+'.path')).read_text().strip())/('Hold-A-'+width+'-sport')
    x=np.fromfile(d/'fit-projected.raw','<f4').reshape(-1,18608,3)
    s=np.load(src/('neutral/B04_A_'+width+'.npz'))
    audit(width,x,s['body_tri'],s['cloth_tri']+13348)
with (out/'samples.csv').open('w') as f:
    w=csv.writer(f,lineterminator='\n')
    w.writerow('case mask faces_x_time crossed detected onsets predicted alerts no_onset'.split())
    w.writerows(rows)
