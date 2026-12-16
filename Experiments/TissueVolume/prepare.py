"""Read the frozen 8.3 starts. Coordinates and band widths are in cm."""
from pathlib import Path
import csv,hashlib,sys,shutil
import numpy as np

def axis(g):
    j=g['joints']
    a=j['upperarm01.L']
    b=j['lowerarm01.L']
    return (a+b)/2,(b-a)/np.linalg.norm(b-a),j['spine03']

def masks(row):
    av=Path(row['avatar'])
    top=np.load(av/'topology.npz')
    pose=np.load(av/'A.npz')
    joints=dict(zip(top['labels'],pose['bone_heads_cm']))
    def region(label):
        if label.startswith(('spine','pelvis')):return 1
        for i,prefix in enumerate(['upperarm','lowerarm','shoulder','clavicle']):
            if label.startswith(prefix):return 2+2*i+int(label.endswith('.R'))
        return 10 if label.startswith('neck') else 0
    bone=np.take_along_axis(top['indices'],top['weights'].argmax(1)[:,None],axis=1).ravel()
    zone=np.array([region(k) for k in top['labels']],'i')[bone]
    o,u,w=axis(dict(joints=joints))
    x=pose['vertices_cm']
    band=((zone==1)&(abs(x[:,2]-w[2])<=3))|((zone==2)&(abs((x-o)@u)<=3))
    assert all((band&(zone==k)).sum()>30 for k in (1,2))
    return zone,band.astype('f')

def prepare(d,op,paths):
    sources={}
    for folder in paths:
        for row in csv.DictReader((folder/'selected.csv').open()):
            case=row['case']
            if row['mode']=='search' and case not in sources:sources[case]=folder,row
    cases=['teagan32_'+k for k in ('A','B','H','T')]
    if op=='band':
        # L has a valid 32 start. No garment from this fixture participates in the imposed test.
        cases.append('teagan32_L')
    else:cases+=['teagan30_A','teagan34_A','simon34_A']
    jobs=[]
    rows=[]
    for case in cases:
        folder,r=sources[case]
        for p,k in [(Path(r['avatar'])/'A.npz','body_sha256'),(Path(r['avatar'])/'topology.npz','topology_sha256'),
                    (r['fixed_file'],'fixed_sha256'),(r['position_file'],'file_sha256')]:
            assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==r[k]
        key=case+'_search'
        rows.append(r)
        for ext in ('.bin','.skin'):shutil.copy(folder/(key+ext),d)
        with (d/(key+'.skin.zones')).open('wb') as f:
            for arr in masks(r):arr.tofile(f)
        for mode in ([1,3] if op=='band' or case=='teagan30_A' else [1]):
            for rep in (1,2,3):
                for test in (1,2,3):
                    label=f'{key}_{mode}_{op}{test}_{rep}'
                    jobs.append(f'{key}|{mode}|{label}|{op}{test}')
    assert len(jobs)==(90 if op=='band' else 72)
    (d/'cases.txt').write_text('\n'.join(jobs)+'\n')
    with (d/'selected.csv').open('w') as f:
        w=csv.DictWriter(f,rows[0],lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
if __name__=='__main__':prepare(Path(sys.argv[1]),sys.argv[2],list(map(Path,sys.argv[3:])))
