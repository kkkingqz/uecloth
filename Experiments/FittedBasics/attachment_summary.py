"""Compare identical poses of Anny A. No acceptance thresholds."""
import csv
from pathlib import Path
import sys

import numpy as np


def rows(path):
    with path.open() as f:
        return list(csv.DictReader(f))


root = Path(sys.argv[1])
baseline = rows(root/'reference.csv')
keys = [(r['item'],r['phase'],int(r['frame'])) for r in baseline]
assert len(set(keys))==len(keys)==528
writer = csv.writer(sys.stdout,lineterminator='\n')
writer.writerow(['mode','item','clip','samples','body','self','either','worst_p95_pct','peak_pct','distance_p95_mm'])
for mode in ('reference','face','patch'):
    data = rows(root/(mode+'.csv'))
    assert keys==[(r['item'],r['phase'],int(r['frame'])) for r in data]
    for item in sorted({r['item'] for r in data}):
        for phase in ('walk','lean'):
            a = [r for r in data if r['item']==item and r['phase']==phase]
            assert len(a)==(40 if phase=='walk' else 26)
            with (root/'Room'/(item+'.bin')).open('rb') as f:
                n,b = map(int,np.fromfile(f,'<i4',2))
            filename = item+'.'+phase
            def read(directory):
                return np.memmap(directory/filename,'<f4','r').reshape(len(a),n+b,3)
            original = read(Path(sys.argv[2]))
            result = original if mode=='reference' else read(root/mode)
            np.testing.assert_array_equal(result[:,n:],original[:,n:])
            distance = np.linalg.norm(result[:,:n]-original[:,:n],axis=2)*10
            hits = [int(r['contact'])>0 for r in a]
            folds = [int(r['self_pairs'])>0 for r in a]
            writer.writerow([mode,item,phase,len(a),sum(hits),sum(folds),
                             sum(h or s for h,s in zip(hits,folds)),
                             max(float(r['p95_pct']) for r in a),max(float(r['max_pct']) for r in a),round(float(np.percentile(distance,95)),2)])
