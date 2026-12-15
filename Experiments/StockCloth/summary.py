"""Summaries retain per-run and per-phase data including the failed initial setup."""
import csv
import hashlib
import re
from pathlib import Path
import sys
import numpy as np

scenario,avatar,out=map(Path,sys.argv[1:4])
out.mkdir(exist_ok=False)
timeline=list(csv.DictReader((scenario/'scenario.csv').open()))
events=[]
all_cases=[]
timings=[]
phases=[]
summary=[]
repro=[]
inventory=[]
catalog={}
serial='--serial' in sys.argv
modes=['initial','one','base','warp','tether','distance','thick','iterations','substeps','rest3d','skin']
for d in sorted(scenario.parent.glob('*Z_Geometry*')):
    if not (d/'SHA256SUMS').exists():continue
    run=Path((d/'run.txt').read_text().strip())
    if not (run/'SHA256SUMS').exists():continue
    if ('_AssetCheck_' in run.name)!=serial:continue
    size,mode=run.name.split('_')[-3:-1]
    if mode=='base' and 'SelfCollisionKinematicColliderThickness' not in (run/'StockCloth.cpp').read_text():
        mode='initial'
    catalog[(int(size),mode)]=run,d


def save(path,rows):
    if not rows:return
    with (out/path).open('w') as stream:
        w=csv.DictWriter(stream,list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def pct(a,q=50):
    return round(float(np.percentile(a,q)),4)


def longest(mask):
    bounds=np.flatnonzero(np.diff(np.r_[False,mask,False].astype(int)))
    return int(np.diff(bounds)[::2].max(initial=0))


def read_body():
    sk=np.load(scenario/'skeleton.npz')
    x=sk['body']
    faces=sk['faces']
    data={}
    rows=[]
    for r in csv.DictReader((avatar/'body.csv').open()):
        i=int(r['first'])
        if i not in data:
            pair=avatar/f'skin_{i}.npy'
            pairs=np.load(pair) if pair.exists() else np.empty((0,2),int)
            p=x[faces[pairs]].mean((1,2))
            data[i]=int(((p[:,2]>0)&(p[:,2]<64)).sum())
        rows.append(dict(frame=r['frame'],skin_pairs=r['self_pairs'],torso_and_arms=data[i]))
    save('avatar.csv',rows)


def metrics(a):
    body=a['body']>0
    selfhit=a['self']>0
    return dict(frames=len(a),hit_frames=int(body.sum()),self_frames=int(selfhit.sum()),
                clean_frames=int((~body&~selfhit).sum()),max_streak=longest(body),
                area50=pct(a['hit_cm2']),area95=pct(a['hit_cm2'],95),area_max=pct(a['hit_cm2'],100),
                local_depth_max=pct(a['local_depth_mm'],100),self95=pct(a['self'],95),
                worst_fold95=pct(a['fold95'],100),worst_stretch95=pct(a['stretch95'],100),
                stretch_max=pct(a['stretch_max'],100),warp95=pct(a['warp95'],95),
                weft95=pct(a['weft95'],95),shear95=pct(a['shear95'],95),
                cuff_min=pct(a['cuff_up_mm'],0),cuff_max=pct(a['cuff_up_mm'],100),
                cuff_offset_max=pct(a['cuff_center_mm'],100),hem_min=pct(a['hem_z_mm'],0),
                speed95=pct(a['speed95'],95),left_area_max=pct(a['left_cm2'],100))


def runtime(a):
    total=a['body_ms']+a['solver_ms']+a['render_ms']+a['data_ms']
    return dict(ms50=pct(total),ms95=pct(total,95),ms99=pct(total,99),
                avatar50=pct(a['body_ms']),core50=pct(a['solver_ms']),
                transfer50=pct(a['render_ms']),data50=pct(a['data_ms']))


def case(size,mode,run,d):
    key=dict(size=size,mode=mode)
    log=(run/'console.log').read_text()
    results=re.findall(r'TRP_RESULT (\w+) frames=(\d+) hash=(\w+) prep_ms=([\d.]+) start_cm=([\d.]+) elapsed=([\d.]+)',log)
    prep=re.findall(r'TRP_PREP read_ms=([\d.]+) asset_ms=([\d.]+) rss_mb=([\d.]+)',log)
    assert len(results)==len(prep)==6 and 'TRP_STOCK_COMPLETE' in log
    assert log.count('TRP_ASSET welded=')==6 and log.count('aniso=1 maximum=1')==6
    assert log.count('TRP_CONTACT faces=27420')==(0 if mode=='skin' else 6)
    times=[]
    hashes=[]
    for (trial,n,h,ms,start,elapsed),(read,asset,rss) in zip(results,prep):
        assert int(n)==721
        t=np.genfromtxt(run/(trial+'.csv'),names=True,delimiter=',')
        assert np.array_equal(t['frame'],np.arange(721))
        hashes.append(h)
        timings.append(dict(**key,trial=trial,frames=n,crc32=h,read_ms=read,asset_ms=asset,
                            solver_prep_ms=ms,start_cm=start,rss_mb=rss,elapsed_s=elapsed,**runtime(t[61:])))
        if trial.startswith('profile'):times.append(t[61:])
    perf=runtime(np.concatenate(times))
    rows=np.genfromtxt(d/'geometry.csv',delimiter=',',names=True,dtype=None,encoding='utf-8')
    assert len(rows)==2163
    series=[]
    g=np.load(scenario/f'{size}.npz')
    tags=np.repeat(['front','back','left','right'],g['parts'][:,1])
    skeleton=np.load(scenario/'skeleton.npz')
    for rep in (1,2,3):
        a=rows[rows['repeat']==rep]
        assert np.array_equal(a['frame'],np.arange(721))
        for ph in ('hold','slow','fast','lean','turn','walk','rest'):
            part=a[(a['phase']==ph)&(a['frame']>0)]
            phases.append(dict(**key,repeat=rep,phase=ph,**metrics(part)))
        def first(k):
            ids=np.flatnonzero(a[k])
            return int(ids[0]) if len(ids) else -1
        r=dict(**key,repeat=rep,first_body=first('body'),first_self=first('self'),
               peak_sampled_mm=round(float(np.nanmax(a['sampled_depth_mm'])),4),
               hem_hold=a['hem_z_mm'][300],hem_end=a['hem_z_mm'][720],
               neck_hold=a['neck_z_mm'][300],stretch_hold=a['stretch95'][300],
               cuff_hold=a['cuff_up_mm'][300],cuff_slow=a['cuff_up_mm'][360],
               cuff_fast=a['cuff_up_mm'][435],cuff_end=a['cuff_up_mm'][720],
               slow_rise=round(float(a['cuff_up_mm'][360]-a['cuff_up_mm'][300]),4),
               fast_rise=round(float(a['cuff_up_mm'][435]-a['cuff_up_mm'][420]),4),
               end_speed95=pct(a['speed95'][-30:],95),hold_speed95=pct(a['speed95'][271:301],95),
               **metrics(a[1:]))
        for kind in ['body','self']:
            i=r['first_'+kind]
            if i<0:continue
            with np.load(d/f'{rep}_first_{kind}.npz') as saved:
                assert int(saved['frame'])==i
                pairs=saved['pairs']
                assert len(pairs)==a[kind][i]
                near=np.unique(pairs[:,1] if kind=='body' else pairs.ravel())
                parts='/'.join(np.unique(tags[near]))
                bones=''
                if kind=='body':
                    body_ids=skeleton['faces'][pairs[:,0]].ravel()
                    bones='/'.join(np.unique(skeleton['labels'][skeleton['bi'][body_ids,0]]))
                events.append(dict(**key,repeat=rep,event=kind,frame=i,seconds=round(i/60,4),
                    phase=timeline[i]['phase'],pairs=len(pairs),parts=parts,body_bones=bones))
        series.append(r)
        all_cases.append(r)
    def values(k):return [x[k] for x in series]
    def median(k):return pct(values(k))
    files=[np.memmap(run/f'trace_{i}.bin',mode='r',dtype='f').reshape(721,-1,3) for i in (1,2,3)]
    drift=[]
    for i,j in [(0,1),(1,2),(0,2)]:
        delta=np.linalg.norm(files[i]-files[j],axis=2)*10
        drift.append(pct(delta,95))
        repro.append(dict(**key,pair=f'{i+1}-{j+1}',mm50=pct(delta),mm95=pct(delta,95),mm_max=pct(delta,100),
                          hold95=pct(delta[300],95),rest95=pct(delta[720],95)))
    summary.append(dict(**key,first_min=min(values('first_body')),first_max=max(values('first_body')),
        first_self_min=min(values('first_self')),first_self_max=max(values('first_self')),
        hits=median('hit_frames'),self_frames=median('self_frames'),clean=median('clean_frames'),
        hem=median('hem_hold'),stretch=median('stretch_hold'),area95=median('area95'),
        peak=median('peak_sampled_mm'),self95=median('self95'),cuff_slow=median('slow_rise'),
        cuff_fast=median('fast_rise'),end_speed=median('end_speed95'),drift95=max(drift),**perf))
    inventory.append(dict(**key,run=run.name,analysis=d.name,distinct_crc=len(set(hashes)),
                   run_sha256=hashlib.sha256((run/'SHA256SUMS').read_bytes()).hexdigest(),
                   analysis_sha256=hashlib.sha256((d/'SHA256SUMS').read_bytes()).hexdigest()))


read_body()
for s in (32,34):
    for mode in modes:
        if (s,mode) in catalog:case(s,mode,*catalog[s,mode])
        elif '--partial' not in sys.argv and (not serial or mode=='substeps'):raise RuntimeError((s,mode))
save('summary.csv',summary)
save('runs.csv',all_cases)
save('timings.csv',timings)
save('phases.csv',phases)
save('spread.csv',repro)
save('sources.csv',inventory)
save('events.csv',events)
print(len(summary),'conditions',len(all_cases),'traces',len(timings),'timings')
