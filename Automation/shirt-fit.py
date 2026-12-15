"""Check an undeformed Anny body against the maximum cut before starting UE."""
import ctypes as ct
import json,sys,subprocess,tempfile
from pathlib import Path
import numpy as np
from torso_section import circumference_section

out=Path(sys.argv[1]).resolve()
fabric=sys.argv[2]
tool=Path(sys.argv[3]).resolve()
config=json.loads((out/'pattern.json').read_text())
fabrics=json.loads((out/'fabrics.json').read_text())
params=fabrics[fabric]
across,along=[1+float(params[key]) for key in ('across','along')]
assert 1<=min(across,along)<=max(across,along)<=3
g=np.load(out/'shirt.npz')
with (out/'whole.bin').open('rb') as f:
    n,m=np.fromfile(f,'<i4',2)
    body=np.fromfile(f,'<f4',4*n).reshape(n,4)[:,:3]
    faces=np.fromfile(f,'<i4',3*m).reshape(m,3)
triangles=np.ascontiguousarray(body[faces],dtype=np.float64)
flat=g['rest']
start=np.array(g['start'],dtype=np.float64,order='C',copy=True)
tri=g['faces']
raw=np.stack((tri.ravel(),np.roll(tri,-1,axis=1).ravel()),1)
edge,weld=np.unique(np.sort(raw,axis=1),axis=0,return_inverse=True)
edge=np.ascontiguousarray(edge,dtype='<i4')
# Grain follows the actual panel, including the mirrored sleeves. At a seam
# both fabrics must hold, so take the lesser of the two allowed lengths.
theta=np.deg2rad(config['sleeve']['slope_degrees'])
grain=np.array([[0.,1.],[np.cos(theta),-np.sin(theta)],[-np.cos(theta),-np.sin(theta)]])
axis=grain[np.repeat(g['part']%3,3)]
dx=flat[raw[:,1]]-flat[raw[:,0]]
s=(dx*axis).sum(1)
t=dx[:,0]*axis[:,1]-dx[:,1]*axis[:,0]
cap=np.full(len(edge),np.inf)
np.minimum.at(cap,weld.ravel(),np.hypot(s*along,t*across))
i,j=edge.T
ref=np.linalg.norm(flat[i]-flat[j],axis=1)
assert np.isfinite(cap).all() and (ref>0).all()
# Locate the top of each shoulder above the skeletal landmark on the actual
# undeformed mesh. Limit the ray to the shoulder region, excluding the head.
def shoulder(x,y,z):
    a,b,c=triangles.transpose(1,0,2)
    u,v=b-a,c-a
    det=u[:,0]*v[:,1]-u[:,1]*v[:,0]
    with np.errstate(divide='ignore',invalid='ignore'):
        s=((x-a[:,0])*v[:,1]-(y-a[:,1])*v[:,0])/det
        t=((y-a[:,1])*u[:,0]-(x-a[:,0])*u[:,1])/det
        h=a[:,2]+s*u[:,2]+t*v[:,2]
    valid=(s>=0)&(t>=0)&(s+t<=1)&(det>0)&(h>z)&(h<z+14)
    if not valid.any(): raise ValueError('Shoulder surface missing above support')
    return x,y,h[valid].max()

supports=g['supports']
ids_support=np.ascontiguousarray(supports[:,0],dtype='<i4')
assert np.all((ids_support>=0)&(ids_support<len(start)))
surface=np.array([shoulder(*q) for q in supports[:,1:]],dtype=np.float64).reshape(-1,3)
# Use the same panel orientations for both edge and interior checks.
r=flat[tri[:,1:]]-flat[tri[:,:1]]
directions=grain[g['part']%3]
axes=np.stack((directions,directions[:,::-1]*[1,-1]),axis=1)
coeff=(axes@np.linalg.inv(r))/np.array([along,across])[None,:,None]
weights=np.ascontiguousarray(np.concatenate((-coeff.sum(2,keepdims=True),coeff),axis=2),dtype='<f8')
indices=np.ascontiguousarray(tri,dtype='<i4')
try:
    fit=ct.CDLL(str(tool/'place.so')).place_directional
except AttributeError:
    # Older result directories contain an edge-only binary. Preserve them.
    with tempfile.TemporaryDirectory() as d:
        lib=Path(d)/'place.so'
        subprocess.run(['g++','-std=c++17','-O3','-shared','-fPIC',
                        Path(__file__).with_name('shirt-placement.cpp'),'-o',lib],check=True)
        fit=ct.CDLL(str(lib)).place_directional
fit.argtypes=[ct.c_int,ct.c_void_p,ct.c_int,ct.c_void_p,ct.c_int,ct.c_void_p,ct.c_void_p,ct.c_double,ct.c_int,
              ct.c_int,ct.c_void_p,ct.c_void_p,ct.c_int,ct.c_void_p,ct.c_void_p]
fit.restype=ct.c_double
def intersect(points,name):
    path=out/(name+'.raw')
    np.vstack((body,points)).astype('<f4').tofile(path)
    data=subprocess.check_output([tool/'inspect',path],cwd=out,text=True)
    (out/(name+'.csv')).write_text(data)
    pairs=np.fromstring(data.replace('\n',','),dtype=int,sep=',').reshape(-1,3)
    return int(((pairs[:,1]<m)&(pairs[:,2]>=m)).sum()),int((pairs[:,1]>=m).sum())

# A necessary tape-length check at the designated levels of this cut.
# Do not classify numerical non-convergence alone as a sizing error.
src=Path((out/'input.txt').read_text().strip())
base=np.load(src/'base.npz')
tapes={}
for level,row,height in [('chest',24,float(base['bust_z']-base['waist_z'])),('waist',7,0.)]:
    # Body coordinates in the solver have the lateral axis at index 1.
    perimeter=circumference_section(body[:,[1,0,2]].astype(float),faces,height)
    ids=g['weld'][np.r_[g['front'][row,:-1],g['back'][row,:0:-1]]]
    length=np.linalg.norm(flat[ids]-np.roll(flat[ids],1,axis=0),axis=1).sum()
    tapes[level]=dict(body_cm=float(perimeter),flat_cm=float(length),max_cm=float(length*across))

def place():
    (out/'fit.bin').unlink(missing_ok=True)
    short=[k for k,v in tapes.items() if v['max_cm']<v['body_cm']]
    if short:
        return dict(status='short_at_skin',short=short)
    if any(intersect(start,'guide')):
        return dict(status='invalid_guide')
    before=float((np.linalg.norm(start[i]-start[j],axis=1)/cap).max())
    attempts=[]
    status='unresolved'
    # Repeat with a different dressing clearance, keeping the same pattern,
    # body and limits. No contact correction is applied to the body.
    # A seam guide must never make a wearable size impossible. If a guide
    # blocked placement, retry the same clearances with the seams free.
    counts=[len(ids_support),0] if len(ids_support) else [0]
    for count,gap in ((c,g) for c in counts for g in (.44,.30,.55)):
        start[:]=g['start']
        target=surface+[0,0,gap+.08]
        fit(m,triangles.ctypes.data,len(start),start.ctypes.data,len(edge),
            edge.ctypes.data,cap.ctypes.data,gap,1560,
            count,ids_support.ctypes.data,target.ctypes.data,
            len(tri),indices.ctypes.data,weights.ctypes.data)
        # Re-evaluate the serialized positions and limits, including seams.
        start[:]=start.astype('<f4')
        peak=float((np.linalg.norm(start[i]-start[j],axis=1)/cap.astype('<f4')).max())
        ratios=np.linalg.norm(coeff@(start[tri[:,1:]]-start[tri[:,:1]]),axis=2)
        if not np.isfinite(ratios).all(): raise ValueError('Non-finite material map')
        longitudinal,transverse=map(float,ratios.max(0))
        body_hits,self_hits=intersect(start,f'expanded-{count}-{round(100*gap)}')
        attempts.append(dict(supports=count,clearance_cm=gap,peak=peak,along_ratio=longitudinal,across_ratio=transverse,body_hits=body_hits,self_hits=self_hits))
        if max(peak,longitudinal,transverse)<=1 and not body_hits and not self_hits:
            status='ready'
            break
    details=dict(before=before,attempts=attempts,support_ids=ids_support.tolist(),
                 support_targets=target.tolist(),
                 support_error_mm=(10*np.linalg.norm(start[ids_support]-target,axis=1)).tolist())
    if status=='ready':
        with (out/'fit.bin').open('wb') as f:
            np.array([len(start),len(edge)],'<i4').tofile(f)
            start.astype('<f4').tofile(f)
            table=np.empty(len(edge),dtype=[('ids','<i4',2),('cap','<f4')])
            table['ids'],table['cap']=edge,cap
            table.tofile(f)
    return dict(status=status,**details)

result=place()
result.update(check="edge_and_grain",fabric=fabric,tapes=tapes,**params)
print(json.dumps(result),flush=True)
(out/'fit.json').write_text(json.dumps(result,indent=2)+'\n')
