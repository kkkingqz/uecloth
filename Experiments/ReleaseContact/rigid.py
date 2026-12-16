"""Re-examine the archived T0 checks. Split hand and torso using previous tags."""
import csv,json,sys
from pathlib import Path
d,out=map(Path,sys.argv[1:])
rows=[]
for p in sorted((d/'depth').glob('*_0_?.json')):
    record=json.loads(p.read_text())
    bvh=json.loads((d/'ends_depth'/p.name).read_text())
    assert record['body_end']==bvh['body_bvh'] and record['self_end']==bvh['fold_bvh']
    r={k:record[k] for k in 'case rep first_hit body_frames body_last60 body_end self_end depth_end'.split()}
    r.update({k:bvh[k] for k in 'through hand_hits forearm_hits arm_hits neck_hits torso_hits other_hits'.split()})
    rows.append(r)
assert len(rows)==72
with (out/'rigid.csv').open('w') as f:
    w=csv.DictWriter(f,rows[0],lineterminator='\n')
    w.writeheader()
    w.writerows(rows)
for group in ['teagan','simon','']:
    subset=[r for r in rows if r['case'].startswith(group)]
    print(group or 'both',len(subset),{k:sum(r[k]>0 for r in subset) for k in list(rows[0])[5:]})
