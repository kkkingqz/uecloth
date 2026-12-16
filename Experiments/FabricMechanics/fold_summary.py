"""Condense first-substep, starting shape and full-cycle observations."""
import csv
import sys
from pathlib import Path

import numpy as np

from relax_start import edges


def table(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def shape(file):
    n,t = np.fromfile(file,'<i4',2)
    pos = np.fromfile(file,'<f4',3*n,offset=60).reshape(n,3)
    side = Path(str(file)+'.fold')
    if side.stat().st_size>4:
        pos = np.fromfile(side,'<f4',offset=4).reshape(n,3)
    tri = np.fromfile(file,'<i4',3*t,offset=60+12*n).reshape(t,3)
    uv = np.fromfile(file,'<f4',6*t,offset=60+12*(n+t)).reshape(t,3,2).astype(float)
    _,_,pair = edges(tri,uv)
    y = pos[tri].astype(float)
    diff = y[:,1:]-y[:,:1]
    s = np.linalg.svd(np.linalg.inv(uv[:,1:]-uv[:,:1])@diff,compute_uv=False)
    normals = np.cross(diff[:,0],diff[:,1])
    normals /= np.linalg.norm(normals,axis=1,keepdims=True)
    turn = np.degrees(np.arccos(np.clip((normals[pair[:,0]]*normals[pair[:,1]]).sum(axis=1),-1,1)))
    return dict(min_ratio=s.min(),max_ratio=s.max(),over90=(turn>90).sum(),max_angle=turn.max())


def rows(roots):
    base = roots[0]/'Teagan34_stock.sample'
    n = int(np.fromfile(base,'<i4',1)[0])
    inv = np.fromfile(str(base)+'.0.raw','<f4',n,offset=4)
    for root in roots:
        events,geom,phases = [table(root/f'{key}.csv') for key in ('operations','geometry','summary')]
        for file in sorted(root.glob('*.sample')):
            name = file.stem
            ref = base.with_name('Teagan34_'+('stock' if name.startswith('omit_') else name.split('_')[-1])+'.sample')
            assert file.read_bytes()==ref.read_bytes()
            ratios = shape(file)
            for rep in range(3):
                raw = Path(f'{file}.{rep}.raw')
                np.testing.assert_array_equal(np.fromfile(raw,'<f4',n,offset=4),inv)
                ops,frames,parts = [[r for r in data if r['case']==name and int(r['rep'])==rep]
                                     for data in (events,geom,phases)]
                assert len(ops)>30 and ops[0]['op']=='start'
                first = next((r for r in ops if int(r['self_pairs'])),{})
                full = not name.startswith('omit_')
                assert raw.stat().st_size == 4*(1+n+(360 if full else 1)*(2+9*n))
                assert (len(frames),len(parts)) == ((361,6) if full else (0,0))
                yield dict(case=name,rep=rep,**ratios,distance_mm=float(ops[0]['distance_mm']),
                           body_start=ops[0]['body_pairs'],self_start=ops[0]['self_pairs'],
                           first_iteration=first.get('iteration',''),first_op=first.get('op',''),
                           first_pairs=first.get('self_pairs',0),first_local=first.get('local_pairs',0),
                           end_substep_self=ops[-1]['self_pairs'],end_substep_body=ops[-1]['body_pairs'],
                           self_frames=sum(int(r['self_frames']) for r in parts[1:]) if full else '',
                           body_frames=sum(int(r['body_frames']) for r in parts[1:]) if full else '',
                           outside_frames=sum(int(r['outside_frames']) for r in parts) if full else '',
                           peak_pct=max((float(r['peak_pct']) for r in parts[1:]),default=''))


if __name__=='__main__':
    data = list(rows(list(map(Path,sys.argv[1:]))))
    out = csv.DictWriter(sys.stdout,data[0],lineterminator='\n')
    out.writeheader()
    for r in data:
        out.writerow({k:f'{v:.7g}' if isinstance(v,float) else v for k,v in r.items()})
