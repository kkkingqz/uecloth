"""Rebuild placement from fixed sewn panels, before Chaos release. No stored fit as input."""
import csv,sys,hashlib,time,ctypes as ct,zipfile,json,io,multiprocessing as mp
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
import numpy as np
sys.path.insert(0,'Experiments/GarmentOpening')
from run import setup,write,sha
sys.path.insert(0,'Experiments/GarmentRelease')
from prepare import fixture

src,former,d=map(Path,sys.argv[1:4])
labels=['teagan32_'+k for k in 'ABHNLOT']+['simon34_A','simon34_B','teagan34_B']
inputs={r['case']:r for r in csv.DictReader((former/'selected.csv').open()) if r['mode']=='search'}
def solve(arg):
    label,rep=arg
    dest=d/f'cold{rep}'/label
    dest.mkdir(parents=True)
    row=inputs[label].copy()
    assert row['option']=='held44'
    start=time.monotonic()
    g,body,x,target=setup(src,row)
    edges,cap,tri,grad,ids=[np.ascontiguousarray(g[k]) for k in ['edges','cap','tri','gradient','support']]
    ptr,i=ct.c_void_p,ct.c_int
    fn=ct.CDLL(str(d/'search.so')).place_directional
    fn.argtypes=[i,ptr,i,ptr,i,ptr,ptr,ct.c_double,i,i,ptr,ptr,i,ptr,ptr]
    fn.restype=ct.c_double
    t=time.monotonic()
    peak=fn(len(body),body.ctypes.data,len(x),x.ctypes.data,len(edges),edges.ctypes.data,cap.ctypes.data,.44,1560,
        len(ids),ids.ctypes.data,target.ctypes.data,len(tri),tri.ctypes.data,grad.ctypes.data)
    u=time.monotonic()
    m=(x.astype('f').astype(float)*.01).astype('f')
    assert np.array_equal(m,np.load(row['position_file'])['welded_m']),label
    pos=dest/'positions.npz'
    np.savez(pos,positions_m=m[g['idx']],welded_m=m)
    row.update(position_file=str(pos),file_sha256=sha(pos))
    key=fixture(dest,row)
    for ext in ('.bin','.skin'):
        assert sha(dest/(key+ext))==sha(former/(key+ext))
    end=time.monotonic()
    return dict(case=label,rep=rep,setup_ms=1000*(t-start),search_ms=1000*(u-t),export_ms=1000*(end-u),peak=peak)
def fingerprint(key):
    return hashlib.sha256(json.dumps(key,sort_keys=True).encode()).hexdigest()
def read(buf,key):
    with zipfile.ZipFile(io.BytesIO(buf)) as z:
        record=json.loads(z.read('meta.json'))
        if record['key']!=key or record['id']!=fingerprint(key):raise ValueError('key')
        items={n:z.read(n) for n in ('fit.bin','fit.skin')}
        for n,p in items.items():
            if hashlib.sha256(p).hexdigest()!=record['sha'][n]:raise ValueError('data')
        return items
def save(k):
    r=inputs[k]
    key={n:r[n] for n in ('id','body_sha256','topology_sha256','garment','size','pattern_sha256','fixed_sha256','closure')}
    key.update(algorithm='held44-1560-T2-8.7-v1',material='woven' if k.startswith('simon') else 'cotton',
               profiles=sha(src/'fabrics.json'),solver=sha(Path('Automation/shirt-placement.cpp')),adapter=sha(Path('Experiments/GarmentRelease/prepare.py')))
    files={n:(d/'cold1'/k/(k+'_search'+n[3:])).read_bytes() for n in ('fit.bin','fit.skin')}
    meta=dict(id=fingerprint(key),key=key,sha={n:hashlib.sha256(p).hexdigest() for n,p in files.items()})
    dst=d/'cache'/(k+'.zip')
    start=time.monotonic()
    with zipfile.ZipFile(dst,'x',zipfile.ZIP_STORED) as z:
        for n,p in files.items():z.writestr(n,p)
        z.writestr('meta.json',json.dumps(meta))
    saved=1000*(time.monotonic()-start)
    rows=[]
    for rep in range(1,4):
        start=time.monotonic()
        items=read(dst.read_bytes(),key)
        ms=1000*(time.monotonic()-start)
        assert items==files
        rows.append(dict(case=k,rep=rep,bytes=dst.stat().st_size,save_ms=saved,load_ms=ms,fingerprint=meta['id']))
        path=d/f'loaded{rep}'/k
        path.mkdir(parents=True)
        for name,b in items.items():(path/name).write_bytes(b)
    for n in key:
        try:read(dst.read_bytes(),dict(key,**{n:'changed'}))
        except ValueError:continue
        raise AssertionError(n)
    corrupt=bytearray(dst.read_bytes());corrupt[160]^=1
    try:read(corrupt,key)
    except (zipfile.BadZipFile,ValueError):pass
    else:raise AssertionError('corrupt')
    print(k,len(key),'key mutations and one payload mutation rejected',flush=True)
    return rows
if __name__=='__main__':
    with ProcessPoolExecutor(7,mp_context=mp.get_context('fork')) as pool:
        rows=list(pool.map(solve,[(k,rep) for rep in range(1,4) for k in labels]))
    write(d/'cold.csv',rows)
    (d/'cache').mkdir()
    write(d/'cache.csv',[a for k in labels for a in save(k)])
