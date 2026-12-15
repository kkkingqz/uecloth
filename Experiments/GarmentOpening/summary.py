"""Validate repeats, check saved geometry again, collect the inputs for 8.3."""
import csv,ctypes as ct,sys,hashlib,shutil
from pathlib import Path
from collections import defaultdict
import numpy as np

fix,run,obs,fall,d=map(Path,sys.argv[1:])
check=ct.CDLL(str(d.resolve()/'check.so')).crossings
check.argtypes=[ct.c_int,ct.c_void_p,ct.c_void_p]*2
def read(f):
    with f.open() as stream:return list(csv.DictReader(stream))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(file,data):
    with (d/file).open('w') as f:
        w=csv.DictWriter(f,list(data[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(data)
def compact(r):
    return {k:(round(float(v),6) if '.' in v or 'e-' in v else v) for k,v in r.items() if k!='sha256'}
def rowid(r):return r['garment']+r['size']+'_'+r['id']
rows={rowid(r):r for r in read(fix/'inputs.csv')}
variants=['held44','held30','held55','free44','free30','free55']
all_runs=[]
results=[]
rims=[]
accepted=[]
summary={key:dict(case=key,search='',open='',bounded='') for key in rows}
for label in variants:
    raw=run if label=='held44' else fall/label
    root=obs if label=='held44' else raw
    folder=root/'repeat_1'
    hashes=defaultdict(list)
    for r in read(raw/'runs.csv'):
        fn=raw/r['case']/(r['mode']+'_'+r['rep']+'.npy')
        assert sha(fn)==r['sha256']
        hashes[r['case'],r['mode']].append((r['sha256'],r['raw']))
        all_runs.append(dict(option=label,**r))
    assert all(len(x)==3 and len(set(x))==1 for x in hashes.values())
    for f in folder.glob('*.csv'):
        assert len({sha(root/('repeat_'+str(i))/f.name) for i in range(1,4)})==1
    for r in read(folder/'results.csv'):
        key,mode=r['case'],r['mode']
        results.append(dict(option=label,**compact(r)))
        if r['ok']=='0' or summary[key][mode]:continue
        path=folder/(key+'_'+mode+'.npz')
        for i in range(1,4):
            v=np.load(root/('repeat_'+str(i))/path.name)
            assert hashlib.sha256(v['welded_m']).hexdigest()==r['sha256']
        pattern=fix/(key.split('_')[0]+'.npz')
        g=np.load(pattern)
        assert np.array_equal(v['welded_m'][g['idx']],v['positions_m'])
        av=Path(rows[key]['avatar'])
        x=np.ascontiguousarray(v['welded_m'],float)*100
        t=np.ascontiguousarray(g['tri'],'i')
        b=np.ascontiguousarray(np.load(av/'A.npz')['vertices_cm'],float)
        faces=np.ascontiguousarray(np.load(av/'topology.npz')['faces'],'i')
        hits=check(len(t),x.ctypes.data,t.ctypes.data,len(faces),b.ctypes.data,faces.ctypes.data)
        assert hits==0,(key,mode,hits)
        summary[key][mode]=label
        accepted.append(dict(case=key,mode=mode,option=label,position_file=str(path),file_sha256=sha(path),
                             fixed_file=str(pattern),fixed_sha256=sha(pattern),**rows[key]))
    for r in read(folder/'openings.csv'):
        rims.append(dict(option=label,**compact(r)))
assert len(all_runs)==750 and len(summary)==80
write('starts.csv',accepted)
write('runs.csv',all_runs)
write('comparison.csv',list(summary.values()))
write('geometry.csv',results)
write('openings.csv',rims)
for key in ['teagan30','teagan32','teagan34','simon34','']:
    first=[r for r in results if r['case'].startswith(key) and r['option']=='held44']
    for mode in ['search','open','bounded']:
        s=[r for r in first if r['mode']==mode]
        valid=[r for r in s if r['ok']=='1']
        print(key or 'all',mode,len(valid),'limits, body, self',*(sum(float(r[k])>c for r in s) for k,c in [('peak',1),('body',0),('self_pairs',0)]))
        if not valid:continue
        print('area, f, max shoulder, median shear',*(round(np.median([float(r[k]) for r in valid]),3) for k in ['area_pct','f','shoulder_mm','shear_p95_deg']))
        for region in ['neck','cuffs']:
            samples=[r for r in rims if r['option']=='held44' and r['mode']==mode and (r['region']=='neck')==(region=='neck') and summary[r['case']][mode]=='held44' and r['case'].startswith(key)]
            print(region,'gap min/median/max, axial min/median/max',*(round(f([float(r[k]) for r in samples]),3) for k,f in [('min_mm',min),('median_mm',np.median),('max_mm',max),('axial_mm',min),('axial_mm',np.median),('axial_mm',max)]))
for mode in ['search','open']:
    s=[float(r['seconds']) for r in all_runs if r['mode']==mode and r['option']=='held44']
    print(mode,'seconds',np.percentile(s,[50,95,99]))
print('checked',len(accepted))
