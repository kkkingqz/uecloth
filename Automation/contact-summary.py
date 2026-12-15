"""Verify the plate controls and compare independent process trajectories."""
import csv,itertools,sys
from pathlib import Path
import numpy as np

d=Path(sys.argv[1]).resolve()
what=sys.argv[2]

def save(name,rows):
    with (d/name).open('w') as f:
        w=csv.DictWriter(f,fieldnames=rows[0],lineterminator='\n')
        w.writeheader()
        w.writerows(rows)

if what=='plates':
    folder=Path((d/'plates.path').read_text().strip())
    results=[]
    for i,mode in enumerate(['combined','separate_shared_solver','independent_solvers']):
        rows=list(csv.DictReader((folder/f'plates-{i}.csv').open()))
        assert len(rows)==28
        for j in range(0,28,7):
            test=rows[j:j+7]
            assert [int(x['step']) for x in test]==list(range(7))
            for r in test:
                assert abs(float(r['skin_kg'])-.0035)<1e-7 and abs(float(r['cloth_kg'])-.0035)<1e-7
            r=test[-1]
            speed=lambda k:round(float(r[k+'_p'])/float(r[k+'_kg']),6)
            results.append(dict(mode=mode,contact=r['contact'],substeps=r['substeps'],
                                skin_m_s=speed('skin'),cloth_m_s=speed('cloth'),
                                final_separation_mm=round(10*(float(r['skin_z'])-float(r['cloth_z'])),4)))
    save('plates.csv',results)
elif what=='repeat':
    table=list(csv.DictReader((d/'repeat.csv').open()))
    pairs=[]
    for b in 'ACE':
        rows=[r for r in table if r['body']==b]
        assert len(rows)==5 and len({r['input_sha256'] for r in rows})==1
        root=Path((d/f'repeat/Figure{b}.path').read_text().strip())
        def trace(row):
            key='partial.raw' if row['failed'] else 'belt.raw'
            return np.memmap(root/row['case']/key,'<f4','r').reshape(-1,13348+5260,3)[:,13348:]
        for ra,rb in itertools.combinations(rows,2):
            a,b2=trace(ra),trace(rb)
            n=min(len(a),len(b2))
            diff=np.linalg.norm(a[:n]-b2[:n],axis=2)*10
            same=np.flatnonzero(diff.max(1)>0)
            assert not diff[0].any()
            pairs.append(dict(body=b,one=ra['mode'],two=rb['mode'],common_last=n-1,
                              first_difference=int(same[0]) if same.size else '',
                              max60_mm=round(float(diff[60].max()),5),
                              p95_last_mm=round(float(np.percentile(diff[-1],95)),5),
                              max_last_mm=round(float(diff[-1].max()),5)))
    save('pairwise.csv',pairs)
else:
    raise ValueError(what)
