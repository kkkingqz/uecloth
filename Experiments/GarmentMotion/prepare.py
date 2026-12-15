"""Pose-only longitudinal length table, unposed material axes and the independent guided tape."""
import sys,time,csv,json,hashlib
from pathlib import Path
import numpy as np
from datetime import datetime,timezone

here=Path(__file__).resolve().parent
def fresh(name):
    d=Path('Artifacts/GarmentMotion').resolve()/(datetime.now(timezone.utc).strftime('%Y-%m-%d_%H-%M-%S-%fZ_')+name)
    d.mkdir(parents=True)
    (d/'series.md').write_bytes((here/'series.md').read_bytes())
    print(d,flush=True)
    return d
def write(path,rows):
    with path.open('w') as f:
        writer=csv.DictWriter(f,list(rows[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
def unit(a):return a/np.linalg.norm(a)
def rotation(axis,angle):
    x,y,z=axis
    s=np.array([[0,-z,y],[z,0,-x],[-y,x,0]])
    return np.eye(3)+np.sin(angle)*s+(1-np.cos(angle))*s@s
def strips(g):
    a,b=np.cumsum(g['parts'][:,1])[1:3]
    uv=g['uv'][g['panels']]
    rows=[]
    for j,x in enumerate(np.arange(-8.,9.,2.)+.137):
        lengths=[]
        for k in range(a,b):
            t=uv[k]
            v=t[:,0]-x
            if v.min()*v.max()>=0:continue
            h=[]
            for l in range(3):
                if v[l]*v[l-1]<0:
                    h.append(t[l,1]+(t[l-1,1]-t[l,1])*v[l]/(v[l]-v[l-1]))
            dy=min(max(h),32)-max(min(h),10)
            if dy<=0:continue
            coeff=np.linalg.inv(t[1:]-t[:1])[1]*dy
            rows.append([j,*map(int,g['tri'][k]),*coeff])
            lengths.append(dy)
        assert abs(sum(lengths)-22)<1e-5,(x,sum(lengths))
    return np.array(rows)
def lengths(x,lines):
    j,a,b,c=lines[:,:4].astype(int).T
    samples=(x[...,b,:]-x[...,a,:])*lines[:,4:5]+(x[...,c,:]-x[...,a,:])*lines[:,5:6]
    return np.stack([np.linalg.norm(samples[...,j==k,:],axis=-1).sum(-1)*10 for k in range(9)],-1)
def make(out,source,size,sk,lower,desc,axis,pivot,angle0):
    tic=time.monotonic()
    g=dict(np.load(source/f'{size}.npz'))
    lines=strips(g)
    np.save(out/f'{size}_lines.npy',lines)
    with (source/f'{size}.bin').open('rb') as f:
        n,e,nw,m,t,b=np.fromfile(f,'i',6)
        grid=np.fromfile(f,'f',m+t+b)
        arm=np.fromfile(f,'f',3)
        base=np.fromfile(f,'f',3*n).reshape(n,3)
        f.seek(64*n+4*nw+8*e,1)
        fields=np.fromfile(f,'f',4*n).reshape(n,4)
        twist=np.fromfile(f,'f',3*n).reshape(n,3)
        keys=np.fromfile(f,'f').reshape(-1,n,4)
    assert np.allclose(base,g['x']) and len(keys)==len(grid)
    weight=g['weights']
    rotating=np.sum(weight*desc[g['bones']],axis=1)
    rows=[]
    result=[]
    for angle in range(0,69,4):
        r=rotation(axis,np.deg2rad(angle))
        hi=np.searchsorted(grid[:m],angle)
        left=0 if hi==0 else grid[hi-1]
        alpha=(angle-left)/(grid[hi]-left)
        delta=alpha*keys[hi,:,:3]+((1-alpha)*keys[hi-1,:,:3] if hi else 0)
        guide=base+rotating[:,None]*((base-pivot)@(r-np.eye(3)).T)+delta
        choices=[]
        for label,slide in [('fixed',0.),('settled',1.55*angle/68),('travel',1.55)]:
            x=guide+((.095*angle/68*twist-slide*arm)*fields[:,:1])@r.T
            length=lengths(x,lines)
            rows.append(dict(size=size,angle=angle,state=label,slide_mm=10*slide,**{f'line_{k}':v for k,v in enumerate(length)}))
            choices.append(length)
        # Reserve of the reference rig. No size/angle rule for the jersey.
        result.append([angle,160+65*(angle0+np.deg2rad(angle)),145+62*(angle0+np.deg2rad(angle)),*choices[1]])
    with (out/f'{size}_budget.bin').open('wb') as f:
        np.array([len(lines),len(result)],'i').tofile(f)
        np.asarray(lines[:,:4],'i').tofile(f)
        np.asarray(lines[:,4:],'f').tofile(f)
        np.asarray(result,'f').tofile(f)
    return rows,dict(size=size,seconds=time.monotonic()-tic,segments=len(lines),bytes=(out/f'{size}_budget.bin').stat().st_size)
if __name__=='__main__':
    loose,tight,avatar=map(Path,sys.argv[1:4])
    out=fresh('Anny_A_sleeve_length_pose_cache')
    for size,contact in zip([34,30],sys.argv[4:6]):
        (out/f"{size}_contact.bin").write_bytes((Path(contact)/"contact.bin").read_bytes())
    (out/'sources.txt').write_text('\n'.join(str(p.resolve()) for p in (loose,tight,avatar)))
    sk=np.load(loose/'skeleton.npz')
    labels=list(sk['labels'])
    upper,lower,wrist=[labels.index(k) for k in ('upperarm01.L','lowerarm01.L','wrist.L')]
    a,e,w=sk['heads'][[upper,lower,wrist]]
    u,v=unit(e-a),unit(w-e)
    axis=unit(np.cross(u,v))
    angle0=np.arccos(u@v)
    parents=np.load(avatar/'topology.npz')['parents']
    desc=np.zeros(len(labels),bool)
    for i,p in enumerate(parents):desc[i]=i==lower or (p>=0 and desc[p])
    assert desc[wrist] and not desc[upper]
    rows=[];cost=[]
    for src,size in [(loose,34),(tight,30)]:
        data,prep=make(out,src,size,sk,lower,desc,axis,e,angle0)
        rows+=data;cost.append(prep)
    write(out/'pose.csv',rows)
    write(out/'preparation.csv',cost)
    with (out/'arm.bin').open('wb') as f:
        for t,k in [([len(sk['body']),len(sk['faces']),len(desc)],'i'),([*e,*axis,angle0],'f'),(desc,'i'),
                    (sk['body'],'f'),(sk['bi'],'i'),(sk['bw'],'f')]:np.asarray(t,dtype=k).tofile(f)
    for name in ['paths','common']:
        assert (loose/(name+'.bin')).read_bytes()==(tight/(name+'.bin')).read_bytes()
    print(cost)
