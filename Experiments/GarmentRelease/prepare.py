"""Read validated 8.2 starts and write fixed UE fixtures. All lengths here are cm."""
import csv, hashlib, sys
from pathlib import Path
import numpy as np

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def caps(top):
    def limit(name,deep):
        for prefix,value in [('spine',.65),('pelvis',.5),('clavicle',.22),('shoulder',.3),
                             ('upperarm',.46),('lowerarm01',.34),('lowerarm02',.21),('wrist',.10),('neck',.16)]:
            if name.startswith(prefix):
                return value*(2 if deep and prefix in ('spine','pelvis','upperarm','lowerarm01','lowerarm02') else 1)
        return 0.
    weights=np.zeros((len(top['indices']),len(top['labels'])))
    np.add.at(weights,(np.arange(len(weights))[:,None],top['indices']),top['weights'])
    ids=np.argsort(-weights,axis=1,kind='stable')[:,:8]
    w=np.take_along_axis(weights,ids,axis=1)
    w/=w.sum(1,keepdims=True)
    return [(np.array([limit(n,deep) for n in top['labels']])[ids]*w).sum(1) for deep in (0,1)]

def write(p,items):
    with p.open('wb') as f:
        for typ,item in items:np.asarray(item,typ).tofile(f)

def fixture(d,r):
    av=Path(r['avatar'])
    for p,k in [(r['fixed_file'],'fixed_sha256'),(r['position_file'],'file_sha256'),
                (av/'A.npz','body_sha256'),(av/'topology.npz','topology_sha256'),(r['pattern'],'pattern_sha256')]:
        assert sha(p)==r[k]
    top=np.load(av/'topology.npz')
    body=np.load(av/'A.npz')['vertices_cm']
    faces=top['faces']
    g=np.load(r['fixed_file'])
    x=np.load(r['position_file'])['welded_m']*100
    cap,deep=caps(top)
    f=faces[(cap[faces]>0).any(1)]
    edges=np.unique(np.vstack([f[:,[0,1]],f[:,[1,2]],f[:,[2,0]]]),axis=0)
    edges=np.unique(np.vstack((edges,edges[:,::-1])),axis=0)
    uv=g['uv'][g['panels']]
    inv=np.linalg.inv(uv[:,1:]-uv[:,:1])
    tri=g['tri']
    key=r['case']+'_'+r['mode']
    write(d/(key+'.bin'),[('i',[len(x),len(body),len(faces),len(tri)]),('f',x),('f',body),
                          ('i',faces[:,[0,2,1]]),('i',tri[:,[0,2,1]]),('f',uv[:,[0,2,1]])])
    write(d/(key+'.skin'),[('i',[len(body),len(f),len(edges),len(tri)]),('f',cap),('f',deep),
                          ('i',f),('i',edges),('i',tri),('f',inv)])
    return key

def main(src,d,op):
    rows=[r for r in csv.DictReader(src.open()) if r['mode'] in ('search','bounded')]
    assert len(rows)==143
    cases=[]
    selected=[]
    for r in rows:
        if op=='pilot' and (r['mode']!='bounded' or r['case'] not in ('teagan30_A','teagan32_T','teagan34_B','simon34_E')):continue
        if op.startswith('depth') and (r['mode']!='bounded' or (op=='depth8' and r['id'] not in 'ABHLSTEQ')):continue
        key=fixture(d,r)
        modes={'pilot':[0,1,2,3],'pairs':[1],'depth':[0,2,3],'depth8':[0,2,3]}[op]
        for m in modes:
            for rep in range(1,2 if op=='pilot' else 4):
                cases.append(f'{key}|{m}|{key}_{m}_{rep}')
        selected.append(r)
    (d/'cases.txt').write_text('\n'.join(cases)+'\n')
    with (d/'selected.csv').open('w') as f:
        writer=csv.DictWriter(f,selected[0],lineterminator='\n')
        writer.writeheader()
        writer.writerows(selected)
    print(op,len(cases),flush=True)
if __name__=='__main__':main(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3])
