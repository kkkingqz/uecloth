"""Transfer the rest-pose Anny regional map onto the 13 by 32 section mesh."""
import sys
from pathlib import Path
import numpy as np
zones,model,out=map(Path,sys.argv[1:4])
torso=sys.argv[4:]==["waist"]
with zones.open('rb') as f:
    _,arm,_,waist=[np.fromfile(f,'<f4',3*(13*c+4)).reshape(-1,3) for c in (32,32,32,64)]
if torso:arm=waist
p=arm[4:]
world=(arm[0]-waist[0]+p@arm[1:4])@waist[1:4].T
n,k=np.fromfile(model/'regions.bin','<i4',2)
skin=np.fromfile(model/'whole.bin','<f4',4*n,offset=8).reshape(n,4)[:,:3]
weights=np.fromfile(model/'regions.bin','<f4',offset=8).reshape(n,k)
labels=[l.split() for l in (model/'regions.txt').read_text().splitlines()]
dist=((world[:,None]-skin)**2).sum(2)
ids=dist.argpartition(3)[:,:4]
w=1/(.01+np.take_along_axis(dist,ids,axis=1))
mix=(weights[ids]*w[:,:,None]).sum(1)/w.sum(1)[:,None]
np.testing.assert_allclose(mix.sum(1),1,atol=2e-5)
levels=mix@np.array([float(l[1]) for l in labels])
depths=dict(innerarm=6,outerarm=4,upperarm=8,elbow=2)
if torso:depths.update(abdomen=12,flank=9,back=6,spine=2,ribcage=4,pelvis=4,gluteal=13,breast=14,sternum=2,frontthigh=8,backthigh=11)
depth=mix@np.array([depths.get(l[0],5) for l in labels])
print('distance cm',np.sqrt(dist.min(1)).max(),'weights',[(l[0],round(float(v),3)) for l,v in zip(labels,mix.mean(0)) if v>.001])
print('level',levels.min(),levels.max(),'depth mm',depth.min(),depth.max())
print(p[:2],p[-1])
np.column_stack((p,levels,depth*.1)).astype('<f4').tofile(out)
if torso:
    # Initial placement only. All rows share an equally sampled outer envelope.
    pts=p.reshape(13,64,3)
    a=np.arange(64)*np.pi/32
    ray=np.column_stack([np.cos(a),np.sin(a)])
    radius=np.linalg.norm(pts[:,:,:2],axis=-1)
    np.testing.assert_allclose(radius[:,:,None]*ray,pts[:,:,:2],atol=2e-5)
    envelope=(radius[4:9].max(0)+.85)[:,None]*ray
    loop=np.vstack([envelope,envelope[:1]])
    lengths=np.r_[0,np.cumsum(np.linalg.norm(np.diff(loop,axis=0),axis=1))]
    xy=np.column_stack([np.interp(np.arange(64)*lengths[-1]/64,lengths,y) for y in loop.T])
    start=np.empty((5,64,3),'<f4')
    start[:,:,:2]=xy
    start[:,:,2]=np.arange(-2,3)[:,None]
    size=64*np.linalg.norm(xy-np.roll(xy,1,0),axis=1)
    print('equivalent start circumference cm',size.min(),size.max())
    assert size.max()<81
    start.tofile(out.with_name('belt-start.bin'))
