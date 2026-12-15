"""Sliding on the welded Anny shirt, with signed distances in mm."""
import csv
import filecmp
import json
import os
from pathlib import Path
import re
import subprocess
import sys

import numpy as np


def read_hits(path, filename, n, frames):
    hits = path/'hits.csv'
    if filename == 'partial.raw':
        hits = path/'hits-partial.csv'
        if not hits.exists() or hits.stat().st_mtime_ns < (path/filename).stat().st_mtime_ns:
            with hits.with_suffix('.tmp').open('w') as stream:
                subprocess.run([path.parent/'inspect', filename], cwd=path, stdout=stream,
                               env={**os.environ, 'OMP_NUM_THREADS': '4'}, check=True)
            hits.with_suffix('.tmp').replace(hits)
    # Reduce triangle pairs to frame counts, including collapsed sleeves.
    query = '''
        $2 < m && $3 >= m {if (!body[$1]++) first[$1]=$3-m}
        $2 >= m {fold[$1]++}
        END {for (i=0;i<t;i++) print body[i]+0,fold[i]+0,first[i]+0}
    '''
    data = subprocess.check_output(['awk','-F,','-v',f'm={n}','-v',f't={frames}',query,hits])
    return np.fromstring(data.decode(), sep=' ', dtype=int).reshape(frames,3).T


def read_case(path, grid, args, failed):
    _, body, width, fabric = path.name.split('-')
    source = grid/body/('width-'+width)
    assert body=='A' and filecmp.cmp(path/'rig.bin',source/'rig.bin',shallow=False)
    rig = np.load(source/'rig.npz')
    labels = np.load(Path((path/'input.txt').read_text().strip())/'topology.npz')['labels'].tolist()
    g = np.load(path/'shirt.npz')
    fit = json.loads((path/'fit.json').read_text())
    assert fit['status']=='ready' and fit['fabric']==fabric
    n,m = np.fromfile(path/'whole.bin','<i4',2)
    native = '-TRPObserveStretch' in args
    log = (path/'run.log').read_text(errors='replace')
    if failed:
        step = re.search(r'TRP_SHIRT_LIMIT unresolved step=(\d+)', log)
        assert step and not native, path
        filename,frames = 'partial.raw',int(step[1])
    else:
        assert 'TRP_WHOLE_COMPLETE' in log and 'LogExit: Exiting.' in log
        subprocess.run(['sha256sum','--quiet','-c','SHA256SUMS'], cwd=path, check=True)
        filename,frames = ('unconstrained.raw' if native else 'belt.raw'),721
    assert ('TRP_OBSERVE_STRETCH contact=1' in log)==native
    assert ('TRP_SHIRT_CONTACT coupled=1' in log)==('-TRPShirtCouple' in args)

    def option(key, fallback):
        return next((float(v.split('=')[1]) for v in args if v.startswith('-TRPShirt'+key+'=')),fallback)
    mu,carry,k,it = option('Friction',.5),option('Carry',.12),option('Edge',.78),option('Iterations',5)
    assert log.count(f'TRP_SLEEVE_MOTION carry={carry:.3f} friction={mu:.3f}')==2
    assert log.count(f'TRP_SHIRT_TIMING calls=1 substeps=4 iterations={int(it)} ')==2
    assert f'TRP_SHIRT_MOTION damping=0.025000 edge={k:.6f}' in log
    with (path/'fit.bin').open('rb') as f:
        size,count = np.fromfile(f,'<i4',2)
        start = np.fromfile(f,'<f4',3*size).reshape(size,3)
        edges = np.fromfile(f,[('a','<i4'),('b','<i4'),('cap','<f4')])
    assert count==len(edges)
    x = np.memmap(path/filename,'<f4','r').reshape(frames,n+size,3)
    assert np.isfinite(x).all()
    skin,shirt = x[:,:n],x[:,n:]
    np.testing.assert_allclose(shirt[0],start,atol=.0001)
    body_hits,folds,face = read_hits(path,filename,m,frames)
    assert body_hits[0]==folds[0]==0
    first = np.flatnonzero(body_hits)
    row = dict(case=path.name,width_cm=round(int(width)*.8,2),across=fit['across'],along=fit['along'],
               friction=mu,carry=carry,edge=k,iterations=int(it),limit='observe' if native else 'on',
               last=frames-1,first_body=int(first[0]) if len(first) else '',
               panel=str(g['pieces'][g['part'][face[first[0]]]]) if len(first) else '',
               body_fit=np.count_nonzero(body_hits[:91]),body_motion=np.count_nonzero(body_hits[91:]),
               body_bend=np.count_nonzero(body_hits[451:631]),folds_motion=np.count_nonzero(folds[91:]))
    # Use the same precision and formula as shirt-report.py. Preserve even
    # small violations in world-space exports as failed checks.
    rest = np.linalg.norm(g['rest'][edges['a']]-g['rest'][edges['b']],axis=1)
    peak = []
    for t in range(0,frames,16):
        chunk = shirt[t:t+16]
        ratio = np.linalg.norm(chunk[:,edges['a']]-chunk[:,edges['b']],axis=-1)/rest*(rest/edges['cap'])
        peak.extend(ratio.max(1))
    peak = np.asarray(peak)
    row.update(max_cap_ratio=round(float(peak.max()),7),over_cap_steps=int((peak>1+1.e-6).sum()))
    row['status'] = ('diagnostic' if native else 'stopped' if failed else
                     'length_check_failed' if row['over_cap_steps'] else 'complete')
    if row['status']=='complete':
        state = json.loads((path/'motion.json').read_text())
        assert state['shirt_body']['motion_frames']==row['body_motion']
        assert state['shirt_self']['motion_frames']==row['folds_motion']
    # A record of the two motions for the local comparison page.
    trace = dict(pairs=body_hits.tolist(),folds=folds.tolist(),ratio=peak.astype(float).round(5).tolist())
    if row['status']=='length_check_failed':
        assert 'limit peak and excess count' in (path/'report.txt').read_text()
        assert not (path/'motion.json').exists()
    if frames<=90:
        return row

    def save(key,value):
        row[key] = round(float(value),3)
    # Fixed material points on each panel and on the skin, pelvis frame.
    for panel in ['back','front']:
        ids = g['weld'][g[panel][0,12:21]]
        nearest = np.linalg.norm(shirt[90,ids,None]-skin[90,None],axis=-1).argmin(1)
        rel = (shirt[:,ids,2]-skin[:,nearest,2]).mean(1)*10
        trace[panel]=(rel[90:271]-rel[90]).astype(float).round(3).tolist()
        for t in [180,270]:
            if t<frames:
                save(f'{panel}_{t}_mm',rel[t]-rel[90])
    if frames<=450:
        return row
    # Remove forearm motion before projecting onto the wrist-elbow axis.
    elbow,wrist = [labels.index(s+'.L') for s in ('lowerarm01','wrist')]
    axis = rig['heads'][elbow]-rig['heads'][wrist]
    axis /= np.linalg.norm(axis)
    pose = rig['pose'][:frames,elbow]
    panels = [g['weld'][g['L_'+s]] for s in ('front','back')]
    ids = np.unique([p[-1] for p in panels])
    assert len(ids)==32 and all(p.shape==(42,17) for p in panels)
    center = shirt[:,ids].mean(1)
    local = np.einsum('tji,tj->ti',pose[:,:3,:3],center-pose[:,:3,3])
    shift = 10*(local-local[450])@axis
    # Compare bone-relative motion with fixed material markers on the forearm.
    nearest = np.linalg.norm(shirt[450,ids,None]-skin[450,None],axis=-1).argmin(1)
    offset = center - skin[:,nearest].mean(1)
    skin_local = np.einsum('tji,tj->ti',pose[:,:3,:3],offset)
    sliding = 10*(skin_local-skin_local[450])@axis
    trace['cuff'] = shift[450:631].round(3).tolist()
    trace['skin'] = sliding[450:631].round(3).tolist()
    save('cuff_before_mm',-shift[90])
    for t in [525,540,555,630]:
        if t<frames:
            save(f'cuff_{t}_mm',shift[t])
            save(f'skin_{t}_mm',sliding[t])
    if frames>630:
        save('cuff_max_mm',shift[450:631].max())
        save('cuff_min_mm',shift[450:631].min())
    if frames>540:
        for panel,side in zip(panels,['inner','outer']):
            # Five lengthwise strips on either side of the left sleeve.
            # Row 22 is the elbow. Sum actual edge lengths, not chords.
            chains = panel[9:,6:11]
            samples = shirt[450:631,chains].astype(float)
            arc = np.linalg.norm(np.diff(samples,axis=1),axis=-1).sum(1).mean(1)
            trace[side] = (10*(arc-arc[0])).round(3).tolist()
            # Each marker follows five material points in its segment's
            # reference frame. Positive always means toward the elbow.
            upper = labels.index('upperarm01.L')
            for name,k,bone,origin in [('upper',9,upper,upper),('above',14,upper,upper),
                                       ('below',30,elbow,wrist),('edge',41,elbow,wrist)]:
                p = rig['pose'][450:631,bone]
                v = rig['heads'][elbow]-rig['heads'][origin]
                v /= np.linalg.norm(v)
                mark = samples[:,k-9].mean(1)
                coords = np.einsum('tji,tj->ti',p[:,:3,:3],mark-p[:,:3,3])
                axial = 10*(coords-coords[0])@v
                save(f'{side}_{name}_shift_mm',axial[90])
                if name in ('edge','upper'):
                    trace[side+'_'+name] = axial.round(3).tolist()
            ends = samples[[0,90]]
            lengths = 10*np.linalg.norm(np.diff(ends,axis=1),axis=3)
            for name,a,b in [('upper',0,5),('elbow',5,21),('lower',21,32),('total',0,32)]:
                gain = lengths[1,a:b]-lengths[0,a:b]
                save(f'{side}_{name}_mm',gain.sum(0).mean())
            reference = np.linalg.norm(np.diff(g['rest'][chains],axis=0),axis=2)
            stretch = lengths[1]/(10*reference)
            save(side+'_max_axial_pct',100*(stretch.max()-1))
            save(side+'_mean_axial_pct',100*(stretch.mean()-1))
    (path/'sliding.json').write_text(json.dumps(dict(summary=row,series=trace),default=int)+'\n')
    return row


def main():
    grid = Path(sys.argv[1]).resolve()
    rows = []
    for root in map(Path,sys.argv[2:]):
        failures = root/'failed.txt'
        failed = failures.read_text().splitlines() if failures.exists() else []
        for line in (root/'inputs.txt').read_text().splitlines():
            name,*args = line.split()
            rows.append(read_case(root.resolve()/name,grid,args,name in failed))
    assert rows and len({r['case'] for r in rows})==len(rows)
    writer = csv.DictWriter(sys.stdout,fieldnames=list(dict.fromkeys(k for r in rows for k in r)),lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)


if __name__=='__main__':
    main()
