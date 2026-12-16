"""Audit archived run completeness, trim no trials, and print costs for the report."""
from pathlib import Path
import csv,re,sys
import numpy as np

report,first,mass,compressed,transfer=map(Path,sys.argv[1:])
def read(key):
    with (report/(key+'.csv')).open() as f:return list(csv.DictReader(f))
static=read('static')
assert len(static)==72 and len(set(r['sha256'] for r in static))==24
total=[]
for op,n,d in [('first',108,first),('mass',189,mass),('compressed',12,compressed),('transfer',66,transfer)]:
    rows=read(op)
    folds=read(op+'_folds')
    med=read(op+'_median')
    log=(d/'console.log').read_text()
    assert 'TRP_RELEASE_COMPLETE' in log and not re.search('(: Error:|Fatal error:|Critical error:|Ensure condition failed:|TRP_RELEASE_STOP)',log)
    cases=(d/'cases.txt').read_text().splitlines()
    assert len(cases)==len(rows)==len(folds)==n==3*len(med)
    resolution={label:(int(it),int(steps)) for label,it,steps in re.findall(r'TRP_RELEASE_RESOLUTION (\w+) iterations=(\d+) substeps=(\d+)',log)}
    if op in ('compressed','transfer'):assert len(resolution)==n
    for line,row,fold in zip(cases,rows,folds):
        key,m,name,test=line.split('|')
        assert name=='_'.join(row[k] for k in ('case','start','test','rep'))
        assert all(row[k]==fold[k] for k in ['case','start','test','rep'])
        assert int(row['fold_bvh'])==int(fold['fold'])==sum(int(fold[k]) for k in ('hand','forearm','arm','neck','torso','other'))
        timings=np.genfromtxt(d/(name+'.csv'),delimiter=',',names=True)
        assert np.array_equal(timings['frame'],np.arange(331))
        assert np.all(timings['hold'][30:]==0) and timings['max_skin_error_cm'].max()<.0001
        if resolution:assert resolution[name]==(4,timings['substeps'][1])
        if float(row['body'])!=float(row['body_bvh']) or float(row['fold'])!=float(row['fold_bvh']) or float(row['skin_new'])!=float(row['skin_bvh']):
            print('mismatch',name)
    times=np.array(re.findall(r'TRP_RELEASE_BATCH \d+/\d+ ([.\d]+)s ([.\d]+)MiB',log),float)
    print(op,len(rows),round(times[:,0].sum(),2),times[:,1].max())
    total.extend(rows)
for key in ['prep','ms50','ms95','ms99','speed95']:
    print(key,round(np.median([float(r[key]) for r in total]),3))
print('trajectories',len(total),'states',331*len(total),'body clean',sum(float(r['body'])==0 for r in total),
      'geometry clean',sum(float(r['clean_geometry_tail'])>0 for r in total),
      'within length limits',sum(float(r['over_pct'])==0 for r in total))
