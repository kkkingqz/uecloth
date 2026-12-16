"""Summarize the measured intervals without treating restarts as extra figures."""
import csv,sys
from pathlib import Path
import numpy as np
root=Path(sys.argv[1])
def read(file):return list(csv.DictReader((root/(file+'.csv')).open()))
def select(rows,**fields):return [r for r in rows if all(r[k]==str(v) for k,v in fields.items())]
def standard(r):return r['key'].startswith(('teagan','simon'))
def group(rows,keys):
    return {k:np.array([float(r[k]) for r in rows]) for k in keys.split()}
def stats(rows,keys):
    for k,v in group(rows,keys).items():
        print(k, np.round([v.min(),np.median(v),v.max()],4),np.count_nonzero(v))
runs=read('runs')
s=list(filter(standard,runs))
assert len(s)==27 and len(runs)==42
ph=read('phases')
mat=read('material')
rows=[]
for key in dict.fromkeys(r['key'] for r in runs):
    a=select(runs,key=key)
    b=select(ph,key=key,phase='common')
    c=select(mat,key=key,frame=1260)
    row=dict(key=key)
    for values,names in [(a,'peak_mm chest_dynamic_mm chest_load gap_min hem_end_mm cuff_end_mm speed95'),
                         (b,'body_frames elbow_frames wrist_frames torso_frames skin_frames self_frames'),
                         (c,'body self_pairs over_pct')]:
        assert len(values)==3
        row.update({k:round(np.median(v),4) for k,v in group(values,names).items()})
    rows.append(row)
with (root/'overview.csv').open('w') as f:
    w=csv.DictWriter(f,rows[0],lineterminator='\n')
    w.writeheader()
    w.writerows(rows)
cold=read('cold')
stats(cold,'setup_ms search_ms export_ms')
print('total cold',np.median(np.sum(list(group(cold,'setup_ms search_ms export_ms').values()),axis=0)))
stats(read('cache'),'bytes save_ms load_ms')
stats(s,'peak_mm gap_min chest_dynamic_mm hem_end_mm cuff_end_mm speed95 error_mm save_ms')
for phase in ['common','slow','fast','lean','turn','end']:
    print(phase)
    stats(list(filter(standard,select(ph,phase=phase))),'body_frames elbow_frames peak_mm self_frames skin_frames flip_frames')
for f in (300,1260):
    print(f)
    stats(list(filter(standard,select(mat,frame=f))),'body self_pairs over_pct peak')
for f in (558,1104):
    print('same pose',f)
    stats(list(filter(standard,select(read('same_pose'),frame2=f))),'cloth_rms_mm cloth_max_mm depth_max_mm')
for phase in ('slow','fast','lean','turn'):
    h=select(read('motion86'),phase=phase)
    print(phase,len(h))
    stats(h,'prior_peak_mm combined_peak_mm prior_frames combined_frames elbow_frames')
print('solo')
stats(read('solo/runs'),'prep_ms init_ms skin_ms chaos_ms p50_ms p95_ms p99_ms')
print('rest')
stats(read('resume/runs'),'read_ms init_ms peak_mm')
a=[r for r in read('repeat') if r['key'] in ('teagan32_A','teagan32_H','teagan32_L','simon34_B')]
b=list(filter(standard,read('resume/checkpoint')))
c=select(read('resume/repeat'),key='same32_A')
for f in (300,301,306,330,390,558,714,840,1260):
    print('rms original, resume and same A',f)
    for t,k in [(a,'rms_mm'),(b,'cloth_rms_mm cloth_max_mm'),(c,'rms_mm')]:
        stats(select(t,frame=f),k)
for rep in (1,2):
    print('fresh vs cached' if rep==1 else 'both cached')
    stats(list(filter(standard,select(read('repeat'),frame=300,rep1=rep))),'rms_mm')
