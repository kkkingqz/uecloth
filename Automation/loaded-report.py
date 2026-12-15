"""Audit full load, post-load hold and motion without counting rejected steps."""
import hashlib, json, re, runpy, sys
from pathlib import Path
import numpy as np

audit=runpy.run_path(str(Path(__file__).with_name('garment-check-report.py')))
check,trace,table,first=(audit[k] for k in ('check','trace','table','first'))
root=Path(sys.argv[1]).resolve()
groups=sys.argv[2:] or ['Hold','Move','Girth','Shape','Fold','Free','Bend','Turn','Elbow']
rows,phases,folds=[],[],[]

def location(g,index):
    parts=[]
    for piece in g['pieces']:
        for j,i in np.argwhere(g['weld'][g[piece]]==index):
            parts.append(f'{piece}[{j},{i}]')
    assert parts
    return '+'.join(parts)

def fold_info(p,g,path,stage):
    with path.open() as fp:
        for line in fp:
            t,i,j=map(int,line.split(','))
            if i<26692:continue
            def face(k):
                k-=26692
                piece=g['pieces'][g['part'][k]]
                coords=np.array([np.argwhere(g[piece]==v)[0] for v in g['tri'][k]])
                a,b=coords.min(0)
                return f'{piece}[{a},{b}]'
            folds.append(dict(case=p.name,stage=stage,step=t,face_a=i-26692,face_b=j-26692,
                              cell_a=face(i),cell_b=face(j)))
            break

def measure(p,group):
    log=(p/'run.log').read_text(errors='replace')
    free=group=='Free'
    cadence=group in ('RateBodice','RateFull')
    panel=cadence or group in ('Panels','Matched')
    hold=300 if panel or group in ('Hold','Free') or group.startswith('Shoulder') else 0
    end=390 if panel else (90 if group=='Fold' else 720+hold)
    stop=re.search(r'TRP_STOP contact=1 step=(\d+) pose=(\d+)',log)
    assert bool(stop)!=('TRP_WHOLE_COMPLETE' in log)
    if stop:
        assert 'TRP_SHIRT_LIMIT unresolved' in log
    else:
        assert 'LogExit: Exiting.' in log
    assert 'TRP_OBSERVE_STRETCH contact=1 limit=off' in log if free else (
        f'TRP_LIMIT_TRACE end={end} gravity=1 start=60 ramp=30' in log)
    timing='calls=4 substeps=1' if cadence else 'calls=1 substeps=4'
    assert log.count(f'TRP_SHIRT_TIMING {timing} iterations=5')==2
    if panel:
        data=json.loads((p/'panel-load.json').read_text())
        assert data['mode']==p.name.split('-')[0].rstrip('124')
        probes=re.findall(r'TRP_PANEL_LOAD contact=(\d) step=(\d+) skin=([.\d]+) mass=([.\d]+) loaded=([.\d]+) error=([.\d]+)',log)
        through=int(stop[1]) if stop else end
        assert [(int(v[0]),int(v[1])) for v in probes]==[(0,70),(0,90)]+[(1,t) for t in (70,90) if t<=through]
        for _,step,skin,mass,loaded,error in probes:
            assert float(skin)==(327 if step=='70' else 981) and float(error)<.005
            np.testing.assert_allclose([float(mass),float(loaded)],[data['mass'],data['loaded']],atol=2e-7)
    else:
        assert 'TRP_LOAD skin=327.000 cloth=327.000' in log
    tag='partial' if stop else ('unconstrained' if free else 'belt')
    x=trace(p,tag)
    n=len(x)
    assert n==(int(stop[1]) if stop else end+1)
    assert len(trace(p,'control'))==end+1
    if stop:assert int(stop[2])==n-min(hold,max(0,n-90))
    if free:
        assert (p/'hits.csv').is_file()
        # combined-study records hits.csv for the only output in this case.
        h,f,s=check(p,tag,n)
        pre_h,pre_f=h,f
    else:
        pre=trace(p,'before-limit')
        assert len(pre)==n and np.array_equal(pre[:,:13348],x[:,:13348])
        h,f,s=check(p,tag,n)
        pre_h,pre_f,sb=check(p,'before-limit',n)
        assert s==sb
    orig={(i,j) for t,i,j in s if t==0}
    skin=np.zeros(n,dtype=bool)
    for t,i,j in s:
        if (i,j) not in orig:skin[t]=True
    g=np.load(p/'shirt.npz')
    if (f.any() or pre_f.any()) and '-E-100-sport' in p.name:
        fold_info(p,g,p/('partial-hits.csv' if stop else 'hits.csv'),'out')
        if not free:fold_info(p,g,p/'before-limit-hits.csv','in')
    with (p/'fit.bin').open('rb') as stream:
        size,count=np.fromfile(stream,'<i4',2)
        start=np.fromfile(stream,'<f4',3*size).reshape(-1,3)
        edges=np.fromfile(stream,[('a','<i4'),('b','<i4'),('cap','<f4')])
    assert count==len(edges)
    a,b=edges['a'],edges['b']
    q=x[:,13348:]
    np.testing.assert_allclose(q[0],start,atol=.0001)
    peak,over,excess,worst=[],[],[],[]
    for i in range(0,n,16):
        part=q[i:i+16]
        length=np.linalg.norm(part[:,a]-part[:,b],axis=2)
        ratio=length/edges['cap']
        worst.extend(ratio.argmax(1))
        peak.extend(ratio.max(1))
        over.extend((ratio>1.000001).sum(1))
        excess.extend(10*np.maximum(0,length-edges['cap']).max(1))
    peak,over,excess=map(np.asarray,(peak,over,excess))
    if not free:
        before_peak=[]
        for i in range(0,n,16):
            part=pre[i:i+16,13348:]
            before_peak.extend((np.linalg.norm(part[:,a]-part[:,b],axis=2)/edges['cap']).max(1))
    bad=(h>0)|(f>0)|skin|(over>0)
    pin=json.loads((p/'fit.json').read_text())['support_ids']
    row=dict(case=p.name,last=n-1,stop=n if stop else '',pose=int(stop[2]) if stop else '',
             pre_cross=first(pre_h),cross=first(h),cross_frames=int((h>0).sum()),
             pre_fold=first(pre_f),fold=first(f),fold_frames=int((f>0).sum()),
             new_skin=int(skin.sum()),over=int((over>0).sum()),max_ratio=round(float(peak.max()),7),
             first_any=first(bad),complete_clean=int(not stop and not bad.any()))
    if stop:
        residual=re.search(r'TRP_SWEEP_RESIDUAL ratio=([.\d]+) edge=(\d+),(\d+)',log)
        r,i,j=float(residual[1]),int(residual[2]),int(residual[3])
        cap=edges['cap'][((a==i)&(b==j))|((a==j)&(b==i))].item()
        sweep=re.search(r'planes=(\d+) unseparated=(\d+) solved=0',log)
        row.update(planes=int(sweep[1]),unseparated=int(sweep[2]),residual=r,delta_mm=round(10*cap*(r-1),7),edge_a=location(g,i),edge_b=location(g,j))
    digest=hashlib.sha256()
    for key in ['whole.bin','rig.bin','fit.bin','levels.bin','shirt.bin','former.bin','regions.bin','sleeves.bin']:
        digest.update((p/key).read_bytes())
    row['input_sha256']=digest.hexdigest()
    rows.append(row)
    print(p.name,n-1,row['first_any'],row.get('edge_a',''),flush=True)
    windows=[('fit',0,60),('weight',61,90),('hold',91,90+hold),
                        ('lead',91+hold,105+hold),('bend',106+hold,270+hold),('turn',271+hold,450+hold),
             ('elbow',451+hold,630+hold),('lift',631+hold,end)]
    if group in ('Bend','Turn','Elbow') or group.startswith('Flex'):
        windows=windows[:2]+[('elbow' if group.startswith('Flex') else group.lower(),91,240),('later',241,end)]
    for stage,lo,hi in windows:
        if hi<lo or n<=lo:continue
        last=min(hi,n-1)
        span=slice(lo,last+1)
        drop=10*(q[max(0,lo-1),pin,2]-q[last,pin,2]).mean()
        item=dict(case=p.name,stage=stage,start=lo,last=last,frames=last-lo+1,
                  cross=int((h[span]>0).sum()),fold=int((f[span]>0).sum()),new_skin=int(skin[span].sum()),
                  over=int((over[span]>0).sum()),max_edges_over=int(over[span].max()),
                  peak=round(float(peak[span].max()),7),max_excess_mm=round(float(excess[span].max()),4),
                  support_drop_mm=round(float(drop),3))
        if not free:
            item.update(before_peak=round(float(max(before_peak[span])),7),
                        before_last=round(float(before_peak[last]),7))
        if free:
            t_peak=lo+int(peak[span].argmax())
            j=worst[t_peak]
            item.update(peak_step=t_peak,edge_a=location(g,a[j]),edge_b=location(g,b[j]),
                        median_edges_over=int(np.median(over[span])),total_edges=len(edges),
                        last_edges_over=int(over[last]),last_ratio=round(float(peak[last]),7))
        if stage=='hold' and last==hi:
            v=np.diff(q[last-120:last+1],axis=0)*600
            drift=v.mean(0)
            item.update(drift_mm_s=round(float(np.linalg.norm(drift.mean(0))),3),
                        residual_mm_s=round(float(np.sqrt(((v-drift)**2).sum(-1).mean())),3))
        phases.append(item)

for group in groups:
    paths=sorted((root/group).glob('*.path'))
    assert paths
    for path in paths:
        base=Path(path.read_text().strip())
        for line in (base/'inputs.txt').read_text().splitlines():
            measure(base/line.split()[0],group)
for body in 'AC':
    assert len({r['input_sha256'] for r in rows if r['case'].startswith(('Hold-','Move-','Free-')) and r['case'].endswith(f'-{body}-100-sport')})<=1
assert len({r['input_sha256'] for r in rows if r['case'].startswith(('Original-','Untangle-','Soft-'))})<=1
table(root/'loaded.csv',rows)
table(root/'phases.csv',phases)
if folds:table(root/'folds.csv',folds)
