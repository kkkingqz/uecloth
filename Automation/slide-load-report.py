"""Compare UE cloth trajectories at both sides of the stretch projection."""
import csv
import filecmp
import json
import os
from pathlib import Path
import re
import subprocess
import sys

import numpy as np


def table(path, rows):
    with path.open('w') as stream:
        w = csv.DictWriter(stream, fieldnames=list(dict.fromkeys(k for r in rows for k in r)), lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def preflight(grid):
    subprocess.run(['sha256sum','--quiet','-c','SHA256SUMS'], cwd=grid, check=True)
    rows = []
    for body in 'ABCDE':
        for width in [94,100,108,116]:
            cut = grid/body/f'width-{width}'
            for name in ('shirt.bin','rest2d.bin','former.bin','seams.json','pattern.json'):
                assert filecmp.cmp(cut/name,grid/'A'/cut.name/name,shallow=False)
            data = json.loads((cut/'length10/fit.json').read_text())
            assert data['across']==.6 and data['along']==.1
            trials = data['attempts']
            ok = [t for t in trials if t['peak']<=1 and not t['body_hits'] and not t['self_hits']]
            assert bool(ok)==(data['status']=='ready')==(cut/'length10/fit.bin').exists()
            rows.append(dict(body=body, width_cm=round(.8*width,1), status=data['status'],
                             chest_cm=round(data['tapes']['chest']['body_cm'],2),
                             attempts=len(trials), min_ratio=round(min(t['peak'] for t in trials),6),
                             length_ok=sum(t['peak']<=1 for t in trials),
                             no_hits=sum(not t['body_hits'] and not t['self_hits'] for t in trials)))
    return rows


def count_hits(path, file, m, frames):
    hits = path/('hits.csv' if file in ('belt','unconstrained') else file+'-hits.csv')
    if not hits.exists() or hits.stat().st_mtime_ns < (path/(file+'.raw')).stat().st_mtime_ns:
        with hits.with_suffix('.tmp').open('w') as stream:
            subprocess.run([path.parent/'inspect',file+'.raw'],cwd=path,stdout=stream,
                           env={**os.environ,'OMP_NUM_THREADS':'5'},check=True)
        hits.with_suffix('.tmp').replace(hits)
    # Keep the actual pairs on the first crossing. Later frames only need counts.
    query = '''
    $2<m && $3>=m {
        if (!seen++) first=$1
        if ($1==first) print -1,$2,$3-m
        body[$1]++
    }
    $2>=m {fold[$1]++}
    END {for(i=0;i<t;i++) print i,body[i]+0,fold[i]+0}
    '''
    data = subprocess.check_output(['awk','-F,','-v',f'm={m}','-v',f't={frames}',query,hits])
    a = np.fromstring(data.decode(),sep=' ',dtype=int).reshape(-1,3)
    np.testing.assert_array_equal(a[-frames:,0],np.arange(frames))
    assert not a[-frames,1:].any()
    return a[-frames:,1],a[-frames:,2],a[:-frames,1:]


def first(values):
    ids = np.flatnonzero(values)
    return int(ids[0]) if len(ids) else ''


def analyze(root,grid):
    line = (root/'inputs.txt').read_text().strip()
    name,*args = line.split()
    tag,body,width,fabric = name.split('-')
    static = '-TRPStaticFit' in args
    total = 91 if static else 721
    series = 'NecklineContact' if static else 'SlidingGravity'
    assert line==(Path('Experiments')/series/(tag+'.txt')).read_text().strip()
    path = root/name
    cut = grid/body/f'width-{width}'
    for src in ('shirt.bin','former.bin','shirt.npz','rig.bin','length10/fit.bin','length10/fit.json'):
        assert filecmp.cmp(cut/src,path/Path(src).name,shallow=False)
    log = (path/'run.log').read_text(errors='replace')
    assert log.count('TRP_SLEEVE_MOTION carry=0.120 friction=0.250')==2
    assert log.count('TRP_SHIRT_TIMING calls=1 substeps=4 iterations=5')==2
    assert log.count('TRP_PROBE backstop=0 radius=0.00 order=1 density=0.700')==2
    assert 'TRP_WHOLE contact=0 time=' in log
    native = '-TRPObserveStretch' in args
    weight = '-TRPGravity' in args
    start = next((int(s.split('=')[1]) for s in args if s.startswith('-TRPGravityStart=')),0)
    if native:
        assert 'TRP_OBSERVE_STRETCH contact=1 limit=off' in log
    else:
        assert f'TRP_LIMIT_TRACE end={total-1} gravity={int(weight)} start={start} ramp={30 if weight else 0}' in log
    fail = (root/'failed.txt').exists()
    if fail:
        assert (root/'failed.txt').read_text().strip()==name
        file = 'partial'
    else:
        assert 'TRP_WHOLE_COMPLETE' in log and 'LogExit: Exiting.' in log
        subprocess.run(['sha256sum','--quiet','-c','SHA256SUMS'],cwd=path,check=True)
        file = 'unconstrained' if native else 'belt'
    with (path/'whole.bin').open('rb') as f:
        n,m = np.fromfile(f,'<i4',2)
        rest_skin = np.fromfile(f,'<f4',4*n).reshape(n,4)[:,:3]
        skin_tri = np.fromfile(f,'<i4',3*m).reshape(m,3)
    with (path/'fit.bin').open('rb') as f:
        size,count = np.fromfile(f,'<i4',2)
        initial = np.fromfile(f,'<f4',size*3).reshape(size,3)
        edges = np.fromfile(f,[('a','<i4'),('b','<i4'),('cap','<f4')])
        assert count==len(edges)
    def trace(key):
        return np.memmap(path/(key+'.raw'),'<f4','r').reshape(-1,n+size,3)
    post = trace(file)
    frames = len(post)
    assert len(trace('control'))==total and np.isfinite(post).all()
    assert frames<=total and (frames<total)==fail
    if fail and not native:
        assert f'TRP_SHIRT_LIMIT unresolved step={frames} substep=1' in log
    np.testing.assert_allclose(post[0,n:],initial,atol=1.e-4)
    hits,folds,pairs = count_hits(path,file,m,frames)
    if not native:
        pre = trace('before-limit')
        assert pre.shape==post.shape and np.isfinite(pre).all()
        if '-TRPSweepSkin' not in args:
            assert np.array_equal(pre[:,:n],post[:,:n])
        before,_,_ = count_hits(path,'before-limit',m,frames)
    else:
        pre,before = post,hits
    g = np.load(path/'shirt.npz')
    a,b = edges['a'],edges['b']
    def ratios(x):
        r = []
        for t in range(0,frames,16):
            q = x[t:t+16,n:]
            r.extend((np.linalg.norm(q[:,a]-q[:,b],axis=2)/edges['cap']).max(1))
        return np.array(r)
    limit = ratios(post)
    proposal = ratios(pre) if not native else limit
    # On the stitched top row, the points at the two ends of the
    # unstitched interval are the neckline/shoulder seam junctions.
    front,back = (g['weld'][g[panel][-1]] for panel in ('front','back'))
    open_ids = np.flatnonzero(front!=back)
    corners = front[[open_ids.min()-1,open_ids.max()+1]]
    step = first(hits)
    failures = np.flatnonzero(limit>1+1.e-6)
    row = dict(case=name,body=body,width_cm=round(.8*int(width),1),gravity_from=start+1 if weight else '',
               last=frames-1,stopped=frames if fail else '',first_pre=first(before),first_post=step,
               hit_frames=int((hits>0).sum()),self_frames=int((folds>0).sum()),
               max_saved_ratio=round(float(limit.max()),7),over_frames=len(failures))
    if step!='':
        plate = np.unique(pairs[:,1])
        vertices = np.unique(g['faces'][plate])
        disp = post[step,n+vertices]-pre[step,n+vertices]
        site = rest_skin[skin_tri[pairs[0,0]]].mean(0)*10
        ids = np.unique(g['faces'][plate])
        chosen = ids[np.argmax(np.linalg.norm(disp,axis=1))]
        ring = (a==chosen)|(b==chosen)
        p = pre[step,n:]
        length = np.linalg.norm(p[a[ring]]-p[b[ring]],axis=1)/edges['cap'][ring]
        row.update(peak_vertex=chosen,at_neck_corner=int(chosen in corners),
                   corner_pairs=int(np.isin(g['faces'][pairs[:,1]],corners).any(axis=1).sum()),
                   dz_mm=round(float(10*(post[step,n+chosen,2]-pre[step,n+chosen,2])),3),
                   peak_vertex_ratio=round(float(length.max()),6))
        row.update(panels='+'.join(str(g['pieces'][i]) for i in np.unique(g['part'][plate])),
                   site_x_mm=round(float(site[0]),2),site_y_mm=round(float(site[1]),2),site_z_mm=round(float(site[2]),2),
                   pre_pairs=int(before[step]),post_pairs=len(pairs),
                   local_max_mm=round(float(np.linalg.norm(disp,axis=1).max())*10,3),
                   first_weight_pct=round(100*max(0,min(1,(step-start)/30)),1) if weight else 0)
    pins = json.loads((path/'fit.json').read_text())['support_ids']
    assert len(pins)==6
    drop = 10*(initial[pins,2]-post[:,n+np.array(pins),2]).mean(1)
    if native:
        for col in ['first_pre','pre_pairs','local_max_mm','peak_vertex','at_neck_corner','dz_mm','peak_vertex_ratio']:
            row[col]=''
    if frames>90:
        row['drop_90_mm']=round(float(drop[90]),3)
    if weight and frames>start+30:
        row['drop_during_ramp_mm']=round(float(drop[start+30]-drop[start]),3)
    if static:
        # Run the separate triangle intersection checker along the straight
        # path between the proposed and accepted positions of both surfaces.
        assert start==60 and frames>start and not native
        key = 'ramp-eighths'
        samples = path/(key+'.raw')
        try:
            with samples.open('wb') as out:
                post[0].tofile(out)
                for t in range(start+1,frames):
                    for k in range(1,8):
                        (pre[t]+(post[t]-pre[t])*(k/8)).tofile(out)
            total_samples = 7*(frames-start-1)
            middle,_,_ = count_hits(path,key,m,total_samples+1)
        finally:
            samples.unlink(missing_ok=True)
        mids = middle[1:].reshape(-1,7)
        np.savetxt(path/'path-check.csv',np.column_stack([np.arange(start+1,frames),
                   before[start+1:],mids,hits[start+1:]]),delimiter=',',fmt='%d',
                   header='step,before,k1,k2,k3,k4,k5,k6,k7,after',comments='')
        q = re.findall(r'TRP_SWEEP step=(\d+) mm=([.\d]+) scans=(\d+) planes=(\d+) unseparated=(\d+) solved=(\d+)',log)
        mm = next((float(s.split('=')[1]) for s in args if s.startswith('-TRPSweepMM=')),0)
        assert len(q)==(frames-1+int(fail) if mm else 0)
        for t,(idx,gap,scans,planes,miss,ok) in enumerate(q,1):
            assert int(idx)==t and float(gap)==mm and bool(int(ok))==(t<frames)
        active = [int(z[0]) for z in q if int(z[3])]
        skin = np.linalg.norm(pre[:,:n]-post[:,:n],axis=2)*10
        delta = np.linalg.norm(post[:,n+corners]-pre[:,n+corners],axis=2)*10
        def skin_pairs(label):
            pairs = set()
            with (path/label).open() as stream:
                for line in stream:
                    t,i,j = map(int,line.split(','))
                    if j<m:
                        pairs.add((t,i,j))
            return pairs
        pre_skin = skin_pairs('before-limit-hits.csv')
        post_skin = skin_pairs('partial-hits.csv' if fail else 'hits.csv')
        row.update(new_skin_pairs=len(post_skin-pre_skin),skin_pairs_frame0=sum(t==0 for t,i,j in post_skin),
                   refine=int('-TRPSweepRefine' in args),gap_mm=mm,move_skin=int('-TRPSweepSkin' in args),
                   first_active=active[0] if active else '',max_unseparated=max((int(z[4]) for z in q),default=0),
                   middle_samples=total_samples,middle_hits=int(np.count_nonzero(mids)),
                   max_skin_shift_mm=round(float(skin.max()),3),max_corner_shift_mm=round(float(delta.max()),3),
                   drop_to_80_mm=round(float(drop[80]-drop[60]),3) if frames>80 else '',
                   drop_to_last_mm=round(float(drop[-1]-drop[60]),3))
        residual = re.search(r'TRP_SWEEP_RESIDUAL ratio=([.\d]+) edge=(\d+),(\d+)',log)
        if residual:
            row.update(rejected_ratio=residual[1],edge_a=residual[2],edge_b=residual[3])
    if (path/'motion.json').exists():
        stats = json.loads((path/'motion.json').read_text())
        for key,col in [('shirt_body',hits),('shirt_self',folds)]:
            assert stats[key]['motion_frames']==int(np.count_nonzero(col[91:]))
            assert stats[key]['dressing_frames']==int(np.count_nonzero(col[:91]))
    history = np.column_stack([np.arange(frames),before,hits,folds,proposal,limit,drop])
    np.savetxt(path/'load-steps.csv',history,delimiter=',',header='step,pre_pairs,post_pairs,self_pairs,pre_ratio,post_ratio,shoulder_drop_mm',
               comments='',fmt=['%d']*4+['%.7f','%.7f','%.4f'])
    return row


def static_steps(out, roots, results):
    history = []
    for root,row in zip(roots,results):
        path = root/row['case']
        with (path/'load-steps.csv').open() as fp:
            steps = list(csv.DictReader(fp))
        with (path/'path-check.csv').open() as fp:
            middle = list(csv.DictReader(fp))
        assert len(steps)==int(row['last'])+1 and len(middle)==len(steps)-61
        for t,x in enumerate(steps[60:],60):
            info = middle[t-61] if t>60 else {}
            if info:
                assert info['step']==str(t) and info['before']==x['pre_pairs'] and info['after']==x['post_pairs']
            history.append(dict(case=row['case'].split('-')[0],**x,
                                **{k:v for k,v in info.items() if k.startswith('k')}))
    table(out/'steps.csv',history)


if __name__=='__main__':
    out,grid,*roots = [Path(p).resolve() for p in sys.argv[1:]]
    sizes = preflight(grid)
    table(out/'placements.csv',sizes)
    results = [analyze(root,grid) for root in roots]
    assert len({r['case'] for r in results})==len(results)
    table(out/'loading.csv',results)
    if results and all('middle_samples' in r for r in results):
        static_steps(out,roots,results)
