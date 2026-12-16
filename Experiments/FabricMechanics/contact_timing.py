"""Join actual Chaos constraints, operation boundaries and sleeve geometry."""
import csv
import sys
from pathlib import Path

import numpy as np


def table(file):
    with file.open() as f:
        return list(csv.DictReader(f))


def targets(root, tri):
    pairs = [np.loadtxt(root/f'target-pairs-{i}.csv',dtype=int,delimiter=',') for i in range(3)]
    for other in pairs[1:]:
        np.testing.assert_array_equal(other,pairs[0])
    assert pairs[0].shape==(10,2)
    # Match once per directed point/face, not once per pair that includes it.
    return {(int(p),*sorted(tri[b])) for pair in pairs[0] for a,b in (pair,pair[::-1]) for p in tri[a]}


def constraints(prefix, target, n, refresh):
    data = table(Path(prefix+'.contacts'))
    records = {}
    for r in data:
        key = int(r['k']),r['stage']
        ids = [int(r[v]) for v in ('point','a','b','c')]
        if ids[0]==-1:
            assert key not in records
            records[key] = dict(body=int(r['kinematic']),contacts={})
        else:
            assert min(ids)>=0 and max(ids)<n
            item = (ids[0],*sorted(ids[1:]))
            delta = float(r['delta_mm'])
            assert item not in records[key]['contacts'] and np.isfinite(delta)
            records[key]['contacts'][item] = delta
    assert set(records)=={(k,'apply') for k in range(24)}|({(0,'before')} if refresh else set())
    for k, info in records.items():
        info['hit'] = set(info['contacts']) & target
    if refresh==1:
        assert records[0,'before']['contacts'].keys()==records[0,'apply']['contacts'].keys()
    return records


def analyze(baseline, root):
    ref = baseline/'N5_native_stock.sample'
    n,t = np.fromfile(ref,'<i4',2)
    tri = np.fromfile(ref,'<i4',3*t,offset=60+12*n).reshape(t,3)
    target = targets(baseline,tri)
    tables = [table(root/(k+'.csv')) for k in ('operations','entry','summary','geometry','locations')]
    for file in sorted(root.glob('*.sample')):
        assert file.read_bytes()==ref.read_bytes()
        rings, refresh = np.fromfile(str(file)+'.timing','<i4')
        variant = ('native','repeat','updated')[refresh]
        assert file.stem==f'N{rings}_{variant}_stock'
        for i in range(3):
            ops,entry,phases,geom,loc = [[r for r in data if r['case']==file.stem and int(r['rep'])==i]
                                        for data in tables]
            assert len(geom)==len(loc)==361 and len(phases)==6 and len(entry)==18
            prefix = f'{file}.{i}'
            records = constraints(prefix,target,n,refresh)
            before = records[0,'before' if refresh else 'apply']
            first = records[0,'apply']
            first_hit = next((k for k in range(24) if records[k,'apply']['hit']),None)
            names = Path(prefix+'.names').read_text().splitlines()
            x = np.fromfile(prefix+'.ops','<f4').reshape(len(names),n,3)
            j = names.index('contact')
            moved = 10*np.linalg.norm(x[j,[292,322]]-x[j-1,[292,322]],axis=1).max()
            post = [r for r in ops if r['op']=='contact']
            assert len(post)==4
            end = [int(r['self_pairs']) for r in entry if r['stage']=='contact']
            assert len(end)==6 and end[-1]==int(geom[1]['self_pairs'])
            assert int(post[-1]['self_pairs'])==end[0]
            assert not any(int(r['outside_pairs']) for r in geom)
            assert all((int(r['self_a'])>=0)==bool(int(g['self_pairs'])) for r,g in zip(loc,geom))
            bad = next((r for r in ops if int(r['self_pairs'])),{})
            first_self = next(r for r in loc if int(r['self_a'])>=0)
            first_body = next(r for r in loc if int(r['cloth_face'])>=0)
            last_clean = max(int(r['frame']) for r in loc if int(r['self_a'])<0)
            if rings==1:
                assert all(bool(int(r['local']))==(int(r['self_a'])>=0) for r in loc)
            yield dict(rings=rings,search=variant,rep=i,native_count=len(before['contacts']),
                       native_target=len(before['hit']),applied_count=len(first['contacts']),
                       applied_target=len(first['hit']),active_target=sum(first['contacts'][k]>0 for k in first['hit']),
                       kinematic=first['body'],first_target_call=first_hit if first_hit is not None else '',
                       max_move_mm=moved,gap_mm=float(post[0]['distance_mm']),
                       first_iteration=bad.get('iteration',''),first_op=bad.get('op',''),
                       first_pairs=bad.get('self_pairs',0),substep1=end[0],substeps_hit=np.count_nonzero(end),
                       frame1=end[-1],first_self=first_self['frame'],
                       self_a=first_self['self_a'],self_b=first_self['self_b'],last_clean=last_clean,
                       first_body=first_body['frame'],cloth_face=first_body['cloth_face'],body_face=first_body['body_face'],
                       start_self_frames=phases[1]['self_frames'],
                       local_frames=sum(int(r['local'])>0 for r in loc),
                       self_frames=sum(int(r['self_frames']) for r in phases[1:]),
                       pair_sum=sum(int(r['self_pairs']) for r in geom[1:]),
                       body_frames=sum(int(r['body_frames']) for r in phases[1:]),
                       peak_pct=max(float(r['peak_pct']) for r in phases[1:]),
                       rest_max_mm_s=float(phases[-1]['rest_speed_mm_s']))


if __name__=='__main__':
    roots = list(map(Path,sys.argv[1:]))
    rows = [r for root in roots for r in analyze(roots[0],root)]
    assert len(rows)==(9 if len(roots)==1 else 27)
    out = csv.DictWriter(sys.stdout,rows[0],lineterminator='\n')
    out.writeheader()
    for row in rows:
        out.writerow({k:f'{v:.7g}' if isinstance(v,(float,np.floating)) else v for k,v in row.items()})
