"""Compare UV strain, motion and Blender triangle pairs on the isolated sleeve."""
from pathlib import Path
import csv
import sys

import numpy as np

from measure import read
from samples import strain


def summarize(root):
    meta = dict(np.load(root/'sleeve.npz'))
    with (root/'geometry.csv').open() as f:
        geometry = list(csv.DictReader(f))
    rows, first = [], []
    phases = [('initial',0,1), ('settle',1,61), ('bend',61,136), ('hold',136,166),
              ('return',166,241), ('rest',241,361)]
    for file in sorted(root.glob('*.sample')):
        if file.name.startswith('omit_'):
            continue
        for rep in range(3):
            cfg, x0, tri, uv, _, prep, mass, times, track = read(file,rep)
            side = Path(str(file)+'.fold')
            if side.exists() and side.stat().st_size > 4:
                x0 = np.fromfile(side, '<f4', offset=4).reshape(x0.shape)
            seq = np.memmap(f'{file}.{rep}.stages','<f4','r').reshape(360*cfg['sub'],3,len(x0),3)
            np.testing.assert_array_equal(seq[cfg['sub']-1::cfg['sub'],2],track[:,1])
            assert np.isfinite(seq).all()
            # Inspect the common pair of one-ring neighborhoods in the observed
            # first failure. This pair is not assumed for other garments.
            if rep == 0:
                pair_file = file.with_suffix('.first_pairs.csv')
                if pair_file.stat().st_size:
                    left, right = np.loadtxt(pair_file, dtype=int, delimiter=',', ndmin=2).T
                    common = [set.intersection(*map(set,tri[side])) for side in (left,right)]
                    if all(len(v) == 1 for v in common):
                        i, j = [v.pop() for v in common]
                        axis = x0[i].astype(float)-x0[j]
                        dist = np.linalg.norm(axis)
                        axis /= dist
                        pattern = uv[tri==i][0]-uv[tri==j][0]
                        start = seq[0,0,i].astype(float)-seq[0,0,j]
                        first.append(dict(case=file.stem, pairs=len(left), a=i, b=j,
                                          pattern_mm=10*np.linalg.norm(pattern), start_mm=10*dist,
                                          first_mm=10*np.linalg.norm(start), signed_mm=10*(start@axis)))
            x = np.concatenate([x0[None],track[:,1]]).astype(float)
            p = strain(x,tri,uv)[0]
            assert np.isfinite(p).all()
            area = abs(np.linalg.det(uv[:,1:]-uv[:,:1]))
            area = 100*(p > 1+cfg['cap']) @ (area/area.sum())
            g = [r for r in geometry if r['case']==file.stem and int(r['rep'])==rep]
            assert [int(r['frame']) for r in g] == list(range(361))
            arm, outside, self_hits = np.array([[int(r[k]) for k in
                   ['body_pairs','outside_pairs','self_pairs']] for r in g]).T
            axis = meta['rotations'] @ (meta['wrist']-meta['pivot'])
            cuff = x[:,meta['cuff']].mean(axis=1)-meta['pivot']
            axis = np.concatenate([axis[:1],axis])
            along = ((cuff-axis)*axis).sum(axis=1)/np.linalg.norm(axis,axis=1)
            rise = (along[60]-along)*10
            motion = np.linalg.norm(np.diff(x,axis=0),axis=2).max(axis=1)*600
            for label,start,end in phases:
                sl = slice(start,end)
                rows.append(dict(case=file.stem,rep=rep,phase=label,frames=end-start,
                    peak_pct=100*(p[sl].max()-1),max_area_pct=area[sl].max(),last_area_pct=area[end-1],
                    body_frames=np.count_nonzero(arm[sl]),body_max=arm[sl].max(),
                    outside_frames=np.count_nonzero(outside[sl]),self_frames=np.count_nonzero(self_hits[sl]),
                    self_max=self_hits[sl].max(),rise_end_mm=rise[end-1],rise_max_mm=rise[sl].max(),
                    prep_ms=prep,free_mass_g=mass,step_ms=np.median(times.sum(axis=1)),
                    rest_speed_mm_s=motion[-30:].max()))
    if first:
        with (root/'first_neighborhood.csv').open('w') as f:
            entry = csv.DictWriter(f, first[0].keys(), lineterminator='\n')
            entry.writeheader()
            entry.writerows(first)
    w = csv.DictWriter(sys.stdout, rows[0].keys(), lineterminator='\n')
    w.writeheader()
    for row in rows:
        w.writerow({k:f'{v:.9g}' if isinstance(v,(float,np.floating)) else v for k,v in row.items()})


if __name__ == '__main__':
    summarize(Path(sys.argv[1]))
