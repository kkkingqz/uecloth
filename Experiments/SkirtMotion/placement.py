"""Measure fixed patterns with the shared 8.2 directional search and triangle predicate."""
import sys,csv,json,time,ctypes as ct,multiprocessing as mp
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from pattern import *
sys.path.insert(0,'Experiments/TissueUnderCloth')
from records import table,sha

def bind(d):
    i,p=ct.c_int,ct.c_void_p
    solve=ct.CDLL(str(d/'search.so')).place_directional
    solve.argtypes=[i,p,i,p,i,p,p,ct.c_double,i,i,p,p,i,p,p]
    solve.restype=ct.c_double
    check=ct.CDLL(str(d/'crossings.so')).crossings
    check.argtypes=[i,p,p,i,p,p];check.restype=i
    return solve,check

def avatar(r):
    av=Path(r['avatar'])
    assert sha(av/'A.npz')==r['body_sha256'] and sha(av/'topology.npz')==r['topology_sha256']
    s=np.load(av/'A.npz');top=np.load(av/'topology.npz')
    v=np.ascontiguousarray(s['vertices_cm'],'d')
    faces=np.ascontiguousarray(top['faces'],'i')
    body=np.ascontiguousarray(v[faces])
    waist=s['waist_z'].item()
    joints=dict(zip(top['labels'],s['bone_heads_cm']))
    return v,faces,body,waist,joints

def fit(d,scene,g,template):
    solve,check=bind(d)
    v,faces,body,waist,joints=scene
    x=seed(template,g['width'])
    ids=g['support'];targets=x[ids].copy()
    edges,cap,tri,grad=[g[k] for k in ('edges','cap','tri','gradient')]
    assert all(z.flags.c_contiguous for z in (x,ids,body,targets,edges,cap,tri,grad))
    assert edges.dtype==tri.dtype==ids.dtype==np.int32
    start=time.monotonic()
    solve(len(body),body.ctypes.data,len(x),x.ctypes.data,len(edges),edges.ctypes.data,cap.ctypes.data,.44,1560,
          len(ids),ids.ctypes.data,targets.ctypes.data,len(tri),tri.ctypes.data,grad.ctypes.data)
    ms=(time.monotonic()-start)*1000
    metres=(x.astype('f').astype(float)*.01).astype('f')
    x=(metres*100).astype(float)
    assert np.isfinite(x).all()
    hits=check(len(tri),x.ctypes.data,tri.ctypes.data,len(faces),v.ctypes.data,faces.ctypes.data)
    a,b,c=x[tri].transpose(1,0,2)
    area=norm(np.cross(b-a,c-a)).min()/2
    edge=norm(x[edges[:,1]]-x[edges[:,0]])/cap
    uv=g['uv'][g['panels']]
    stretch=norm(np.linalg.inv(uv[:,1:]-uv[:,:1])@(x[tri[:,1:]]-x[tri[:,:1]]))/g['scale']
    ratio=max(stretch.max(),edge.max())
    rings=[winding(x[ids],joints['spine04'])]+[winding(x[g['hem']],joints['lowerleg01.'+k]) for k in 'LR']
    ok=hits==0 and min(rings)==max(rings)==1 and area>0 and ratio<=1
    return metres,dict(ok=int(ok),peak=ratio,pairs=hits,rings=sum(int(j==1) for j in rings),min_area=area,
        top_shift_mm=10*(x[ids,2].mean()-waist-1.5),seam=edge[g['seam']].max(),search_ms=ms)

def run(row):
    k=row['id']
    scene=avatar(row)
    template=guide(scene[2],scene[3])
    data=[]
    for size in sizes:
        for style in styles:
            key=style+str(size)
            for name in ('stretch','cotton','woven','sport'):
                pattern_path=out/(key+'_'+name+'.npz')
                g=dict(np.load(pattern_path))
                m,result=fit(out,scene,g,template)
                p=out/(key+'_'+k+'_'+name+'.npy')
                np.save(p,m)
                data.append(dict(key=key+'_'+k,figure=k,style=style,size=size,material=name,
                                 **result,sha256=sha(p),pattern_sha256=sha(pattern_path)))
    table(out/(k+'.csv'),data)
    print(k,[r['ok'] for r in data if r['material']=='stretch'],flush=True)
    return data

if __name__=='__main__':
    src,out=map(Path,sys.argv[1:])
    profiles=json.loads((src/'fabrics.json').read_text())
    rows={r['id']:r for r in csv.DictReader((src/'inputs.csv').open())}
    assert len(rows)==20
    table(out/'bodies.csv',list(rows.values()))
    for style in styles:
        for size in sizes:
            spec=draft(style,size)
            key=style+str(size)
            (out/(key+'.json')).write_text(json.dumps(spec,indent=2))
            for name,profile in profiles.items():
                np.savez(out/(key+'_'+name+'.npz'),**pattern(spec,profile))
    order='ABMNOS'+''.join(k for k in rows if k not in 'ABMNOS')
    with ProcessPoolExecutor(8,mp_context=mp.get_context('fork')) as pool:
        data=[x for group in pool.map(run,[rows[k] for k in order]) for x in group]
    assert len(data)==480
    table(out/'placement.csv',data)
