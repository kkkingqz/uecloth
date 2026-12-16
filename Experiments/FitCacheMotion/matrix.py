"""Keep the new matched static search apart from earlier fits and actual dynamic evidence."""
from pathlib import Path
import csv,sys
import numpy as np
sys.path.insert(0,'Experiments/TissueUnderCloth')
from records import table
src,out=map(Path,sys.argv[1:3])
old=Path('Docs/Reports')
def read(p):return list(csv.DictReader(p.open()))
def profile(k):return 'woven' if k.startswith('simon') else 'cotton'
def median(rows,k):
    return np.median([float(r[k]) for r in rows]) if rows else ''
def positive(rows,k):return sum(float(r[k])>0 for r in rows) if rows else ''
def select(data,**kwargs):return [r for r in data if all(r[k]==v for k,v in kwargs.items())]
check={r['case']:r for r in read(old/'GarmentOpening/geometry.csv') if r['option']=='held44' and r['mode']=='search'}
placement=read(old/'GarmentOpening/comparison.csv')
release=read(old/'GarmentRelease/trials.csv')
live=read(old/'TissueUnderCloth/phases.csv')
combined=read(out/'phases.csv') if (out/'phases.csv').exists() else []
final=read(out/'material.csv') if (out/'material.csv').exists() else []
rows=[];allrows=[];verify=[]
for a in placement:
    k=a['case']
    records=read(src/(k+'.csv'))
    allrows.extend(records)
    for mat in ('woven','cotton','stretch','sport'):
        q=select(records,material=mat)
        assert len(q)==3 and len({r['sha'] for r in q})==1
        r=q[0]
        std=mat==profile(k)
        if std:
            verify.append(dict(case=k,older=check[k]['ok'],current=r['ok'],peak_delta=abs(float(r['peak'])-float(check[k]['peak']))))
        start='search' if a['search'] else 'bounded'
        sample=select(release,case=k,mode='1',start=start) if std else []
        movement=[u for u in live if u['label'].startswith(k+'_') and u['phase']=='all'] if std else []
        mix=select(combined,key=k,phase='common') if std else []
        end=select(final,key=k,frame='1260') if std else []
        rows.append(dict(case=k,figure=k[-1],style=k[:-4],size=k[-4:-2],material=mat,held44=r['ok'],
            ratio=r['peak'],pairs=r['pairs'],rings=r['rings'],opening_82=(a['search'] or a['bounded'] or 'unresolved') if std else '',
            release_count=len(sample),release_body=positive(sample,'body_end'),release_self=positive(sample,'self_end'),
            release_indent_mm=median(sample,'indent'),release_over_pct=median(sample,'over_pct'),
            motion_86_count=len(movement),motion_86_body=positive(movement,'hits'),motion_86_peak_mm=median(movement,'pierce_mm'),
            combined_count=len(mix),combined_body=positive(mix,'body_frames'),combined_elbow=positive(mix,'elbow_frames'),
            combined_peak_mm=median(mix,'peak_mm'),last_body=positive(end,'body'),last_self=positive(end,'self_pairs'),
            last_over_pct=median(end,'over_pct')))
assert len(rows)==320 and len(verify)==80
table(out/'panel.csv',rows);table(out/'search.csv',allrows);table(out/'reproduction.csv',verify)
print('mismatch',[(r['case'],r['older'],r['current']) for r in verify if r['older']!=r['current']],max(r['peak_delta'] for r in verify))
for pattern in ['teagan30','teagan32','teagan34','simon34']:
 print(pattern,[sum(int(r['held44']) for r in rows if r['case'].startswith(pattern) and r['material']==m) for m in ('woven','cotton','stretch','sport')])
for k in ['release_count','motion_86_count','combined_count']:print(k,positive(rows,k),sum(r[k] for r in rows))
print('release endpoints',sum(int(r['release_body'] or 0) for r in rows),sum(int(r['release_self'] or 0) for r in rows))
