"""Matched static placement, centimetres. Run from the TRP root."""
from pathlib import Path
import ctypes as ct
import csv,sys,hashlib,shutil,subprocess,time,signal
import multiprocessing as mp
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from datetime import datetime,timezone
here=Path(__file__).resolve().parent
art=here.parents[1]/'Artifacts/GarmentOpening'
def fresh(label):
    d=art/(datetime.now(timezone.utc).strftime('%Y-%m-%d_%H-%M-%S-%fZ_')+label)
    d.mkdir()
    shutil.copy(here/'series.md',d)
    print(d,flush=True)
    return d
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def write(p,rows):
    with p.open('w') as f:
        w=csv.DictWriter(f,list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
def build(d):
    src=Path('Automation/shirt-placement.cpp')
    anchor='        // Alternate directions'
    text=src.read_text()
    assert text.count(anchor)==1
    for f in (src,here/'expand.inl',here/'run.py',src.with_name('triangle-tree.h'),src.with_name('triangle-pairs.h')):
        shutil.copy(f,d)
    new=text.replace(anchor,(here/'expand.inl').read_text()+anchor)
    new=new.replace('const double* gradients) {','const double* gradients,const V* axial) {\n    vector<V> force(n);')
    (d/'open.cpp').write_text(new)
    for mode,file in [('search',src.name),('open','open.cpp')]:
        with open(d/(mode+'.log'),'w') as log:
            subprocess.run(['g++','-O3','-std=c++17','-fPIC','-shared',d/file,'-o',d/(mode+'.so')],check=True,stdout=log,stderr=log)
def setup(src,row):
    av=Path(row['avatar'])
    assert sha(av/'A.npz')==row['body_sha256'] and sha(av/'topology.npz')==row['topology_sha256']
    assert sha(Path(row['pattern']))==row['pattern_sha256']
    key=row['garment']+row['size']
    g=dict(np.load(src/(key+'.npz')))
    ref=Path(next(csv.DictReader((src/'inputs.csv').open()))['avatar'])
    refpos=np.load(ref/'A.npz')['vertices_cm']
    v=np.load(av/'A.npz')['vertices_cm']
    faces=np.load(av/'topology.npz')['faces']
    base=g['base']+np.einsum('ij,ijk->ik',g['weights'],(v-refpos)[g['binding']])
    body=np.ascontiguousarray(v[faces])
    a,b,c=body.transpose(1,0,2)
    u,w=b-a,c-a
    det=u[:,0]*w[:,1]-u[:,1]*w[:,0]
    supports=[]
    for x,y,z in base[g['support']]:
        with np.errstate(divide='ignore',invalid='ignore'):
            s=((x-a[:,0])*w[:,1]-(y-a[:,1])*w[:,0])/det
            t=((y-a[:,1])*u[:,0]-(x-a[:,0])*u[:,1])/det
            h=a[:,2]+s*u[:,2]+t*w[:,2]
        valid=(s>=0)&(t>=0)&(s+t<=1)&(det>0)&(abs(h-z)<8)
        if not valid.any():raise ValueError(('missing shoulder',row['id'],key,x,y,z))
        supports.append([x,y,h[valid].max()+.52])
    return g,body,np.ascontiguousarray(base),np.array(supports)
def case(args):
    src,d,row,n,gap,hold=args
    key=row['garment']+row['size']+'_'+row['id']
    dst=d/key
    dst.mkdir()
    g,body,base,targets=setup(src,row)
    targets[:,2]+=gap-.44
    np.savez(dst/'start.npz',x=base,targets=targets)
    edges,cap,tri,gradient,ids=[np.ascontiguousarray(g[k]) for k in ['edges','cap','tri','gradient','support']]
    for data in (edges,tri,ids):assert data.dtype==np.int32
    for data in (cap,gradient,base,targets,body):assert data.dtype==np.float64 and data.flags.c_contiguous
    P,I=ct.c_void_p,ct.c_int
    axial=np.zeros_like(base)
    for name,side in [('left','L'),('right','R')]:
        av=Path(row['avatar'])
        labels=list(np.load(av/'topology.npz')['labels'])
        heads=np.load(av/'A.npz')['bone_heads_cm']
        axis=heads[labels.index('wrist.'+side)]-heads[labels.index('lowerarm01.'+side)]
        axial[g[name]]=.028*axis/np.linalg.norm(axis)
    # Lower edge is identified in the original pattern, before transport.
    hem=g['idx'][np.isclose(g['uv'][:,1],g['uv'][:,1].max())]
    axial[hem,2]=-.032
    logs=[]
    for mode in ['search','open']:
        fn=ct.CDLL(str(d/(mode+'.so'))).place_directional
        fn.argtypes=[I,P,I,P,I,P,P,ct.c_double,I,I,P,P,I,P,P]
        fn.restype=ct.c_double
        extra=[]
        if mode=='open':
            fn.argtypes=fn.argtypes+[P]
            extra=[axial.ctypes.data]
        for rep in range(1,n+1):
            x=base.copy()
            tic=time.monotonic()
            signal.alarm(180)
            peak=fn(len(body),body.ctypes.data,len(x),x.ctypes.data,len(edges),edges.ctypes.data,cap.ctypes.data,gap,1560,
                    len(ids) if hold else 0,ids.ctypes.data,targets.ctypes.data,len(tri),tri.ctypes.data,gradient.ctypes.data,*extra)
            signal.alarm(0)
            seconds=time.monotonic()-tic
            assert np.isfinite(x).all() and np.isfinite(peak)
            np.save(dst/f'{mode}_{rep}.npy',x.astype('<f4'))
            logs.append(dict(case=key,mode=mode,rep=rep,seconds=round(seconds,5),edge_peak=peak,
                             sha256=sha(dst/f'{mode}_{rep}.npy'),raw=hashlib.sha256(x).hexdigest()))
            write(dst/'runs.csv',logs)
            print(key,mode,rep,round(seconds,3),round(peak,5),flush=True)
    return logs
def main(src,op):
    d=fresh('Teagan_Simon_'+op)
    (d/'source.txt').write_text(str(src))
    rows=list(csv.DictReader((src/'inputs.csv').open()))
    if op=='anchors':
        for r in rows:
            try:setup(src,r)
            except Exception as exc:print(exc)
        return
    build(d)
    test=op=='pilot'
    if test:rows=[rows[0],rows[60]]
    runs=[]
    with ProcessPoolExecutor(max_workers=10,mp_context=mp.get_context('fork')) as pool:
        if op=='fallback':
            failed={r['case'] for r in csv.DictReader((Path(sys.argv[3])/'limits.csv').open()) if not r['selected']}
            rows=[r for r in rows if r['garment']+r['size']+'_'+r['id'] in failed]
            assert len(rows)==9
            for gap,hold in [(.30,True),(.55,True),(.44,False),(.30,False),(.55,False)]:
                folder=d/(('held' if hold else 'free')+str(round(gap*100)))
                folder.mkdir()
                for mode in ['search','open']:
                    (folder/(mode+'.so')).symlink_to(d/(mode+'.so'))
                runs=[]
                for result in pool.map(case,[(src,folder,r,3,gap,hold) for r in rows]):
                    runs.extend(result)
                write(folder/'runs.csv',runs)
            return
        for chunk in ([rows] if test else [rows[:60],rows[60:]]):
            for result in pool.map(case,[(src,d,r,1 if test else 3,.44,True) for r in chunk]):
                runs.extend(result)
    write(d/'runs.csv',runs)
if __name__=='__main__':main(Path(sys.argv[1]).resolve(),sys.argv[2])
