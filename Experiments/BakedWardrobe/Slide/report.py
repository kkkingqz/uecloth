"""Compact reports. Check the P1 reference and the geometric coverage of all four openings."""
import csv
from pathlib import Path
import sys
import numpy as np
from model import table


def rows(p):
    with p.open() as f:
        return list(csv.DictReader(f))


def summarize(out):
    report = out/'summary'
    report.mkdir(exist_ok=True)
    motion,keys,guides,reduced,coverage = [],[],[],[],[]
    for k in 'BST':
        motion.extend(rows(out/f'{k}_motion.csv'))
        reduced.extend(rows(out/f'{k}_reduced.csv'))
        checks = rows(out/f'{k}_openings.csv')
        for name,mode in sorted(set((r['source'],r['order']) for r in checks)):
            selection=[r for r in checks if r['source']==name and r['order']==mode]
            fails=[r['frame'] for r in selection if not int(r['wrapped'])]
            coverage.append(dict(body=k,source=name,order=mode,frames=len(selection),
                                 failed=len(fails),indices=' '.join(fails)))
        for mode in ('free','sleeve','hem','both'):
            data = rows(out/f'{k}_{mode}_0/keys.csv')
            assert len(data)==40
            guides.extend([data[19],data[-1]])
        for mode,bend in [('raise',0),('unforced',0),('raise',38),('turn',38)]:
            data = rows(out/f'{k}_{mode}_{bend}/keys.csv')
            assert len(data)==8
            keys.extend([dict(mode=mode,**r) for r in data])
        def read(order):
            return np.memmap(out/order/k/'readback.bin','<f4','r').reshape(1207,-1,3)
        ref,cur = read('baseline'),read('turn')
        assert np.array_equal(ref[:,:13718],cur[:,:13718])
        assert np.array_equal(ref[:,13718+1615:13718+3230],cur[:,13718:13718+1615])
        print(k,'reference error (mm)',10*np.max(np.abs(ref[:,-1615:]-cur[:,13718+1615:13718+3230])))
        print(k,'key generation (seconds)',sum(float(r['seconds']) for r in keys if
              r['k']==k and (r['mode'],r['bend']) in [('raise','0'),('turn','38')]))
    for title,data in [('motion',motion),('keys',keys),('guide',guides),('reduced',reduced),('openings',coverage)]:
        table(report/(title+'.csv'),data)


if __name__=='__main__':
    summarize(Path(sys.argv[1]))
