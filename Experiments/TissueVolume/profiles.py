"""Surface profiles along meridians of the original skin, positive outwards."""
from pathlib import Path
import csv,sys,json
import numpy as np
from prepare import axis
from readback import states,inputs,volume,unit

ANGLES=np.arange(0,360,5)
GRID=np.arange(-125,125.01,.5)

def cut(g,zone,area,grid=GRID):
    o,u,w=axis(g)
    if area=='waist':o,u,k=w,np.array([0.,0.,1.]),1
    else:k=2
    basis=unit(np.cross(u,[0.,1.,0.]))
    xyz=(g['body'].astype(float)-o)*10
    axial=xyz@u
    t=g['faces']
    t=t[((zone[t]==k).sum(1)>=2)&(axial[t].min(1)<grid[-1])&(axial[t].max(1)>grid[0])]
    table=[]
    for angle in ANGLES:
        rad=basis*np.cos(np.deg2rad(angle))+np.cross(u,basis)*np.sin(np.deg2rad(angle))
        perp=np.cross(u,rad)
        y=xyz@perp
        x=xyz@rad
        side=y[t]>=0
        f=t[side.any(1)&~side.all(1)]
        edges=np.stack([f,np.roll(f,-1,axis=1)],2)
        i,j=edges[(y[edges[:,:,0]]>=0)!=(y[edges[:,:,1]]>=0)].reshape(-1,2,2).transpose(2,0,1)
        a=y[i]/(y[i]-y[j])
        p=axial[i]+a*(axial[j]-axial[i])
        h=x[i]+a*(x[j]-x[i])
        den=p[:,1]-p[:,0]
        b=(grid-p[:,:1])/np.where(abs(den[:,None])>1.e-9,den[:,None],1.)
        height=np.where((b>=0)&(b<=1)&(abs(den[:,None])>1.e-9),h[:,:1]+b*(h[:,1:]-h[:,:1]),-1.)
        idx=height.argmax(0)
        valid=height.max(0)>0
        w2=b[idx,np.arange(len(grid))]
        factor=np.column_stack([1-w2,w2])
        coeff=np.column_stack([factor*(1-a[idx]),factor*a[idx]])
        coeff[~valid]=np.nan
        table.append((np.column_stack([i[idx],j[idx]]),coeff,rad,perp))
    return table

def profile(table,z):
    return -10*np.array([(coeff*z[ids]).sum(1) for ids,coeff,_,_ in table])

def hem(g,x,table):
    # Use actual edge intersections. Keep the lowest crossing if a fold crosses the plane repeatedly.
    p=g['panels']
    e=np.stack([p.ravel(),np.roll(p,-1,axis=1).ravel()],1)
    boundary=g['idx'][e[np.isclose(g['uv'][e,1],g['uv'][:,1].max()).all(1)]]
    q=(x[boundary]-g['joints']['spine03'])*10
    heights=[]
    for _,_,rad,perp in table:
        v=q@perp
        use=(v[:,0]>=0)!=(v[:,1]>=0)
        a=v[use,0]/(v[use,0]-v[use,1])
        r=q[use,0]+a[:,None]*(q[use,1]-q[use,0])
        hits=r[r@rad>0,2]
        heights.append(hits.min() if len(hits) else np.nan)
    return heights

def crest(pos,values,side,limit):
    sel=(pos*side>=0)&(pos*side<=limit)&np.isfinite(values)
    if not sel.any():return None
    k=np.argmax(np.where(sel,values,-np.inf))
    peak=values[k]
    if peak<=0:return 0.,np.nan,np.nan
    bound=[]
    for step in (-1,1):
        i=k
        while 0<=i<len(pos) and values[i]>=peak*.5:i+=step
        if not (0<=i<len(pos)) or not np.isfinite(values[i]):bound.append(np.nan)
        else:
            j=i-step
            bound.append(pos[i]+(pos[j]-pos[i])*(peak*.5-values[i])/(values[j]-values[i]))
    return peak,abs(bound[1]-bound[0]),pos[k]*side

def summarize(p,origins,sign,side,limit=70,grid=GRID):
    # Width can straddle the edge. Censored half-height crossings have no width.
    rr=[]
    for y,o in zip(p,origins):
        if not np.isfinite(o):continue
        pos=(grid-o)*sign
        if not np.isfinite(y[np.argmin(abs(pos))]):continue
        a=crest(pos,y,side,limit)
        if a is not None:rr.append(a)
    def med(v):
        valid=v[np.isfinite(v)]
        return np.median(valid) if len(valid) else ''
    v=np.asarray(rr).reshape(-1,3)
    h,width,where=v.T
    return dict(sections=len(rr),raised=int(sum(h>0)),height_mm=med(h),height95_mm=np.percentile(h,95) if len(h) else '',
                widths=int(sum(np.isfinite(width))),width_mm=med(width),position_mm=med(where))

def read_zone(d,key,g,r,op):
    zone=np.fromfile(d/(key+'.skin.zones'),'i',len(g['body']))
    if op=='extended':
        top=np.load(Path(r['avatar'])/'topology.npz')
        bone=np.take_along_axis(top['indices'],top['weights'].argmax(1)[:,None],axis=1).ravel()
        include=np.array([k.startswith(('root','upperleg')) for k in top['labels']])
        zone[include[bone]]=1
    return zone

def run(d,op):
    cache={}
    grid=GRID if op=="band" else np.arange(-400,125.01,.5)
    for args in inputs(d):
        _,key,m,name,test,r=args
        if op=='band' and not name.endswith('_1'):continue
        g,x,z=states(*args)
        zone=read_zone(d,key,g,r,op)
        for area in (['arm','waist'] if op=='band' else ['waist']):
            if (key,area) not in cache:cache[key,area]=cut(g,zone,area,grid)
            table=cache[key,area]
            full=profile(table,z[330])
            common=dict(case=r['case'],figure=r['id'],mode=m,test=int(test[-1]),rep=int(name[-1]),area=area)
            if op=='band':
                mask=(zone==1) if area=='waist' else (zone==2)
                common.update(volume(g,z[330]*mask))
                edges=[('lower' if area=='waist' else 'shoulder',-1),('upper' if area=='waist' else 'elbow',1)]
                for edge,sign in edges:
                    for side in (1,-1):
                        yield dict(**common,edge=edge,side='free' if side>0 else 'covered',
                                   **summarize(full,np.full(len(ANGLES),30*sign),sign,side,70 if side>0 else 30))
            else:
                origins=hem(g,x[-1],table)
                for side in (1,-1):
                    yield dict(**common,edge='hem',side='free' if side>0 else 'covered',**summarize(full,origins,-1,side,grid=grid))
            np.save(d/'observed'/(name+'_'+area+('_extended' if op=='extended' else '')+'.npy'),full)

if __name__=='__main__':
    d=Path(sys.argv[1])
    with (d/('extended.csv' if sys.argv[2]=='extended' else 'profiles.csv')).open('w') as f:
        w=None
        for row in run(d,sys.argv[2]):
            if not w:
                w=csv.DictWriter(f,row,lineterminator='\n')
                w.writeheader()
            w.writerow(row)
