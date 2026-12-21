"""Read sewn topology in pattern space. Never infer 'front' from the current pose."""
import sys,csv
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from package_io import Package
from model import save
from inspect_outfit import KEYS,norm

def read(p):
    with p.open() as f:
        return list(csv.DictReader(f))

def setup(cache):
    global g,n,f,front,area,ids,hem,left,right
    g=Package(cache).open('W44')[1][-1][0]
    n=len(g['mass'])
    f=g['f']
    front=g['panel'][g['face_uv'][:,0]]=='front'
    assert np.array_equal(g['labels'][g['face_uv']],f)
    area=g['area_mm2'][front]
    ids=np.unique(f[front])
    def edges(t):
        return np.sort(np.vstack([t[:,[i,i-1]] for i in range(3)]),axis=1)
    edge,count=np.unique(edges(f),axis=0,return_counts=True)
    hem=np.intersect1d(np.unique(edge[count==1]),ids)
    hem=hem[g['height_mm'][hem]>300.]
    pair,inv,count=np.unique(edges(f[front]),axis=0,return_inverse=True,return_counts=True)
    owner=np.tile(np.arange(len(area)),3)
    order=np.argsort(inv.ravel())
    a=(np.cumsum(count)-count)[count==2]
    left,right=owner[order[a]],owner[order[a+1]]
    assert len(hem)>0 and np.all(g['direction_xy'][front,:2]==[[0,1],[1,0]])

def evaluate(q,raw,limit,prev):
    tri=q[f]
    delta=tri[:,1:]-tri[:,:1]
    basis=g['direction_coeff']@delta
    stretch=norm(basis)
    t=delta[front]
    normals=np.cross(t[:,0],t[:,1])
    size=norm(normals)
    normals/=np.maximum(1.e-10,size[:,None])
    ratio=.5*size/area
    xy=basis[front,:2]
    cosine=(xy[:,0]*xy[:,1]).sum(1)/np.maximum(1.e-10,stretch[front,0]*stretch[front,1])
    skew=np.degrees(np.arcsin(np.minimum(1.,np.abs(cosine))))
    # Condition number of the mapped square grid from the Gram matrix.
    tr=(xy*xy).sum((1,2))
    aspect=(tr+np.sqrt(np.maximum(0,tr**2-4*ratio**2)))/np.maximum(2*ratio,1.e-10)
    adjacent=(normals[left]*normals[right]).sum(1)
    angle=np.degrees(np.arccos(np.clip(adjacent,-1.,1.)))
    shift=norm(q-raw)
    worst=ids[np.argmax(shift[ids])]
    return dict(peak_mm=shift.max(),front_mm=shift[worst],vertex=worst,height_mm=g['height_mm'][worst],
        p95_mm=np.percentile(shift[ids],95),hem_mm=shift[hem].max(),
        hem_step_mm=norm(q[hem]-prev[hem]).max(),hem_z_mm=(q[hem,2]-raw[hem,2]).mean(),
        area_pct=50*size.sum()/area.sum(),small_pct=100*area[ratio<.5].sum()/area.sum(),
        skew95_deg=np.percentile(skew,95),aspect95=np.percentile(aspect,95),
        stretch=stretch[front].max(),limit=(stretch/limit).max(),
        fold30=np.sum(angle>30.),fold90=np.sum(angle>90.),angle95=np.percentile(angle,95))

def measure(d):
    live=(d/'geometry.csv').exists()
    if live:
        pairs=read(d/'geometry.csv')
        z=np.load(d/'shown.npy',mmap_mode='r')
        raw=np.memmap(d.parent/'main'/(d.name+'.solver'),'f','r',shape=z.shape)
        ticks=np.arange(36,len(z))
        stages=dict(guide=np.load(d/'guide.npy',mmap_mode='r')[36:],solver=raw[36:],
                    mix=np.load(d/'mixed.npy',mmap_mode='r')[36:],soft=z[36:])
        label='live_'+d.name
        limit=g['hard_ratio']
    else:
        pairs=read(d/'pairs.csv')
        with np.load(d/'stages.npz') as data:
            ticks,limit=data['ticks'],data['limit']
            stages={k:data[k] for k in data.files[2:]}
        label=d.name
    hits={(r['stage'],int(r['tick'])):r for r in pairs}
    raw=stages['solver'][:,:n].astype(float)*1000.
    rows=[]
    for k,points in stages.items():
        prev=points[0,:n].astype(float)*1000
        for i,tick in enumerate(ticks):
            q=points[i,:n].astype(float)*1000.
            r=hits['display' if k=='soft' else k,tick]
            rows.append(dict(case=label,stage=k,tick=tick,**evaluate(q,raw[i],limit,prev),
                             **{key:int(r[key]) for key in KEYS}))
            prev=q
    save(d/'panel.csv',rows)
    print(label,len(rows),flush=True)
    return rows

def summary(rows):
    sample=[]
    for k in dict.fromkeys(r['stage'] for r in rows):
        part=[r for r in rows if r['stage']==k]
        case=part[0]['case']
        lo,hi=(240,265) if 'joined' in case else (71,85)
        for window,items in [('deep',[r for r in part if lo<=r['tick']<=hi]),('all',part)]:
            if window=='all' and len(part)==hi-lo+1:
                continue
            def col(key):
                return np.array([r[key] for r in items])
            worst=items[col('front_mm').argmax()]
            sample.append(dict(case=case,stage=k,window=window,frames=len(items),tick=worst['tick'],
                **{name:col(name).max() for name in ['peak_mm','front_mm','p95_mm','hem_mm','hem_step_mm',
                                                    'stretch','limit']},
                **{name:col(name).mean() for name in ['area_pct','small_pct','skew95_deg','aspect95',
                                                       'fold30','fold90','angle95','hem_z_mm']},
                **{name:np.count_nonzero(col(name)) for name in KEYS},over=np.sum(col('limit')>1.)))
    return sample

if __name__=='__main__':
    cache,out=map(Path,sys.argv[1:3])
    folders=sorted(p.parent for p in out.glob('*/stages.npz'))
    folders.extend(sorted(p.parent for p in out.glob('*/*/geometry.csv')))
    with ProcessPoolExecutor(5,initializer=setup,initargs=(cache,)) as pool:
        tables=list(pool.map(measure,folders))
    save(out/'comparison.csv',[r for table in tables for r in summary(table)])
