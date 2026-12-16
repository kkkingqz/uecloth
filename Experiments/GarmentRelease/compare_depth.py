"""Paired descriptive comparison. Take the median of three trials before aggregation."""
import csv,sys
import numpy as np
from pathlib import Path
out=Path(sys.argv[1])
def read(name):
    with (out/name).open() as f:return list(csv.DictReader(f))
data={(r['case'],int(r['mode'])):r for r in read('cases.csv') if r['start']=='bounded'}
cases=sorted(k for k,m in data if m==3)
assert len(cases)==24
volume=read('volume.csv')
assert len(volume)==645
for (case,mode),r in data.items():
    v=[w for w in volume if w['case']==case and w['start']=='bounded' and int(w['mode'])==mode]
    assert len(v)==3
    for k in ['volume_ml','above_3mm_cm2','at_cap']:
        r[k]=np.median([float(w[k]) for w in v])
with (out/'depth.csv').open('w') as f:
    w=csv.writer(f,lineterminator='\n')
    w.writerow(['metric','rigid','normal','limit_only','deep','median_paired_delta_deep_normal','increases','decreases'])
    for k in ['indent','arm_peak','torso_peak','forearm_peak','volume_ml','above_3mm_cm2','at_cap','gained',
              'body_end','body_frames','depth_end','depth_max','area_max','self_end','skin_end','skin_frames',
              'flip_end','flip_frames','over_pct','fold95','gap95','cuff','hem','speed95','drift95','repeat_rms_max']:
        z=np.array([[float(data[c,i][k]) for i in range(4)] for c in cases])
        delta=z[:,3]-z[:,1]
        w.writerow([k,*np.median(z,axis=0).round(4),round(np.median(delta),4),sum(delta>0),sum(delta<0)])
