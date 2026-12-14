"""Inspect whole-skin sub-sampled traces. Only belt vs body is checked here."""
import sys,csv,subprocess
from pathlib import Path
import numpy as np

out=Path(sys.argv[1]).resolve()
subprocess.run(['sha256sum','--quiet','-c','SHA256SUMS'],cwd=out,check=True)
with (out/'whole.bin').open('rb') as src:
    n,m=np.fromfile(src,'<i4',2)
    body=np.fromfile(src,'<f4',n*4).reshape(n,4)
    faces=np.fromfile(src,'<i4',m*3).reshape(m,3)
    start=np.fromfile(src,'<f4').reshape(320,3)
a=np.arange(4*64)
b=a-a%64+(a+1)%64
belt=np.vstack([np.stack([a,b,b+64],1),np.stack([a,b+64,a+64],1)])+n
frames={}
for name in ('control','belt'):
    x=np.fromfile(out/(name+'.raw'),'<f4').astype(float).reshape(37,n+320,3)
    assert np.isfinite(x).all()
    np.testing.assert_allclose(x[0,:n],body[:,:3],atol=1.e-5)
    np.testing.assert_allclose(x[0,n:],start,atol=1.e-5)
    assert abs(x[:,:n][:,body[:,3]==0]-body[body[:,3]==0,:3]).max()<1e-5
    frames[name]=x

def crosses(t,s):
    # Each edge vs the opposite triangle, Moller-Trumbore.
    a,b,c=s.transpose(1,0,2)
    e,f=b-a,c-a
    hit=np.zeros(len(t),bool)
    for j in range(3):
        d=t[:,(j+1)%3]-t[:,j]
        r=t[:,j]-a
        p,q=np.cross(d,f),np.cross(r,e)
        det=(p*e).sum(1)
        det[abs(det)<1e-11]=np.nan
        u,v,h=(r*p).sum(1)/det,(d*q).sum(1)/det,(f*q).sum(1)/det
        hit|=(u>=0)&(v>=0)&(u+v<=1)&(h>0)&(h<1)
    return hit

def hits(x):
    s,t=x[faces],x[belt]
    s=s[(s.max(1)>=t.min((0,1))).all(1)&(s.min(1)<=t.max((0,1))).all(1)]
    i,j=np.where(((s.max(1)[:,None]>=t.min(1)).all(2))&((s.min(1)[:,None]<=t.max(1)).all(2)))
    return int((crosses(s[i],t[j])|crosses(t[j],s[i])).sum())

mask=(abs(body[:,2])<1.6)&(abs(body[:,1])<20)
rows=[]
for step,(control,test) in enumerate(zip(frames['control'],frames['belt'])):
    norm=lambda x:np.linalg.norm(x,axis=-1)
    delta=10*(norm(control[:n][mask,:2])-norm(test[:n][mask,:2]))
    mid=test[n+128:n+192]
    row=[step*5,hits(control),hits(test),delta.mean(),delta.max(),norm(mid-np.roll(mid,1,axis=0)).sum()*10]
    rows.append(row)
    if step in (0,12,18,30,36): print(row[:3],np.round(row[3:],4))
print('waist samples',mask.sum(),'frames with crossings, control vs belt',(np.array(rows)[:,1:3]>0).sum(0))
with (out/'whole.csv').open('w') as f:
    writer=csv.writer(f)
    writer.writerow(['step','control_hits','belt_hits','mean_mm','peak_mm','fitted_mm'])
    writer.writerows(rows)
