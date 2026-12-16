"""Fixed 8.2 inputs. Guide offsets are in cm."""
from pathlib import Path
import sys,csv,hashlib,shutil
import numpy as np
d,source,op=Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3]
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def unit(x):return x/np.linalg.norm(x)
cases=['teagan30_A','teagan32_A','teagan34_A','simon34_E']
variants=['base','free','weightless','stiff','steps','wrist','cross','crossdeep','combined']
assert op in ('first','mass','transfer')
if op=='mass':
    cases.append('simon34_A')
    variants=['base','equal','four','eight','iter','rigid8','cross8']
if op=='transfer':
    cases=[f'teagan{size}_{body}' for body in 'BHT' for size in (30,32,34)]+['simon34_B']+cases[:3]
    variants=['equal','eight','wrist8']
rows=[]
for r in csv.DictReader((source/'selected.csv').open()):
    if (op=='first' and r['mode']!='bounded') or r['case'] not in cases:continue
    if op=='transfer' and r['mode']!=('bounded' if r['id']=='A' else 'search'):continue
    av=Path(r['avatar'])
    for p,k in [(av/'A.npz','body_sha256'),(av/'topology.npz','topology_sha256'),(r['fixed_file'],'fixed_sha256'),(r['position_file'],'file_sha256')]:
        assert sha(p)==r[k]
    key=r['case']+'_'+r['mode']
    g=np.load(r['fixed_file'])
    x=np.load(r['position_file'])['welded_m']*100
    v=np.fromfile(source/(key+'.bin'),'f',offset=16,count=x.size).reshape(x.shape)
    assert np.array_equal(v,x)
    for ext in ('.bin','.skin'):shutil.copy(source/(key+ext),d)
    joints=dict(zip(np.load(av/'topology.npz')['labels'],np.load(av/'A.npz')['bone_heads_cm']))
    guide=np.zeros_like(x)
    weights=np.zeros(len(x),'f')
    for name,side in [('left','L'),('right','R')]:
        p=joints['wrist.'+side]
        axis=unit(p-joints['lowerarm01.'+side])
        correction=axis*((p-x[g[name]].mean(0))@axis)
        border=g[name]
        seen=set()
        for fraction in [1.,2/3,1/3]:
            guide[border]=correction*fraction
            weights[border]=fraction
            seen.update(border)
            adj=g['edges'][np.isin(g['edges'],border).any(1)]
            border=np.array(sorted(set(adj.ravel())-seen),int)
    if op=='transfer':weights.tofile(d/(key+'.weights'))
    guide.tofile(d/(key+'.guide'))
    rows.append(r)
assert len(rows)=={'first':4,'mass':9,'transfer':11}[op]
with (d/'selected.csv').open('w') as f:
    w=csv.DictWriter(f,list(rows[0]),lineterminator='\n')
    w.writeheader()
    w.writerows(rows)
with (d/'cases.txt').open('w') as f:
    for variant in variants:
        for r in rows:
            key=r['case']+'_'+r['mode']
            if op=='transfer' and ((variant=='equal' and r['id']=='A') or (variant=='wrist8' and r['id']!='A')):continue
            m=3 if variant=='crossdeep' else 0 if variant=='rigid8' else 1
            for i in [1,2,3]:print(f'{key}|{m}|{key}_{variant}_{i}|{variant}',file=f)
