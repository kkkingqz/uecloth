"""Independently sample skin clearance of the belt and localised extension."""
from pathlib import Path
import csv, json, sys
import numpy as np
from setup_case import matrix
from measure import contacts, norm, table, CONTACT


def samples(path):
    root=path.parents[1]
    case=root/path.stem
    cfg=json.loads((case/'case.json').read_text())
    with np.load(path) as archive:
        if 'rings' not in archive:
            return
        m=dict(archive)
    rig=np.load(matrix/cfg['body']/'rig.npz')
    k=m['frame']
    with np.load(case/'motion/targets.npz') as drive:
        skin=drive['p'][drive['index'][k]].astype(float)*1000
    with np.load(case/'motion'/cfg['code']/'trajectory.npz') as source:
        x=source['x'][k]
        ids=source['ids']
        skin[:,ids]=x[:,:len(ids)].astype(float)*1000
        p=x[:,len(source['mass']):].astype(float)*1000
    # Compare against the full per-frame intersection test with a different query set.
    ring=m['rings']
    hits,gaps,_,_=contacts(root/'contact.so',rig['faces'],m['faces'],dict(m,band=ring.ravel()),skin,p)
    with path.with_suffix('.csv').open() as stream:
        rows={int(row['k']):row for row in csv.DictReader(stream)}
    assert gaps[0].min()>0
    for j,frame in enumerate(k):
        assert np.array_equal(hits[j],[int(rows[frame][name]) for name in CONTACT])
        strip=p[j,ring]
        delta=m['delta']
        measured=norm(np.roll(strip,-1,axis=1)-strip)
        peak=measured/delta
        y,i=np.unravel_index(np.argmax(peak),peak.shape)
        takeup=np.isin(np.arange(len(delta)),m['buckle'])
        yield dict(case=path.stem,k=frame,clip=rows[frame]['clip'],min_gap_mm=round(gaps[j].min(),3),
                   negative_nodes=int((gaps[j]<0).sum()),strap_nodes=gaps.shape[1],
                   strap_body_pairs=hits[j,1],waist_min_gap_mm=round(m['gap_mm'][j].min(),3),
                   peak_ratio=round(peak[y,i],4),row=y,segment=i,in_buckle=int(takeup[i]),
                   buckle_target_mm=round(delta[takeup].sum(),3),buckle_actual_mm=round(measured[1,takeup].sum(),3),
                   other_target_mm=round(delta[~takeup].sum(),3),other_actual_mm=round(measured[1,~takeup].sum(),3),
                   loose_guides=' '.join(str(x) for x in np.flatnonzero(abs(m['thread'][j])!=1)))


if __name__=='__main__':
    dest=Path(sys.argv[1])
    table(dest/'detail.csv',[r for p in sorted(dest.glob('*.npz')) for r in samples(p)])
