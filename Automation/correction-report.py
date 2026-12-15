"""Audit each Chaos update separately from the 60 Hz snapshots."""
import csv,json,re,runpy,subprocess,sys
from pathlib import Path
import numpy as np
from shirt_zones import regions

root=Path(sys.argv[1]).resolve()
prior=Path((root/'panels.txt').read_text().strip())
groups=sys.argv[2:] or ['RateBodice','RateFull']
subprocess.run([sys.executable,Path(__file__).with_name('loaded-report.py'),root,*groups],check=True)
audit=runpy.run_path(str(Path(__file__).with_name('garment-check-report.py')))
trace,check,table=audit['trace'],audit['check'],audit['table']
def records(path):
    return {r['case']:r for r in csv.DictReader(path.open())}
frames=records(root/'loaded.csv')
baseline=records(prior/'loaded.csv')
controls={}
for path in (prior/'Panels').glob('*.path'):
    base=Path(path.read_text().strip())
    for line in (base/'inputs.txt').read_text().splitlines():
        name=line.split()[0]
        controls[name]=base/name

summary,history,regions_out,contacts=[],[],[],[]

def first_contact(p,tag):
    pairs={}
    for line in (p/(tag+'-hits.csv')).read_text().splitlines():
        i,a,b=map(int,line.split(','))
        if a<26692<=b:
            if pairs and i not in pairs:break
            pairs.setdefault(i,[]).append((a,b-26692))
    return pairs

def crossings(p,rate,raw,post,h,f,s):
    n=len(post)
    hi,fi,si=check(p,'inner-in',len(raw))
    assert {pair for pair in si if pair[0]<n}==s
    hi,fi=hi[:n],fi[:n]
    first=first_contact(p,'inner-out')
    item=dict(case=p.name,substeps=n,cross_in=int((hi>0).sum()),cross_out=int((h>0).sum()),
              introduced=int(((hi==0)&(h>0)).sum()),cleared=int(((hi>0)&(h==0)).sum()),
              first_in=int(np.flatnonzero(hi)[0])+1 if hi.any() else '')
    if first:
        t=next(iter(first))
        a,b=first[t][0]
        g=np.load(p/'shirt.npz')
        part=g['pieces'][g['part'][b]]
        coords=np.array([np.argwhere(g[part]==k)[0] for k in g['tri'][b]])
        r,c=coords.min(0)
        names=[line.split()[0] for line in (p/'regions.txt').read_text().splitlines()]
        weights=np.fromfile(p/'regions.bin','<f4',offset=8).reshape(13348,-1)
        faces=np.fromfile(p/'whole.bin','<i4',count=26692*3,offset=8+16*13348).reshape(-1,3)
        site=names[int(weights[faces[a]].mean(0).argmax())]
        key=f'{t},{a},{b+26692}'
        item.update(first_out=t+1,frame=t//4+1,phase=t%4+1,project=int((t+1)%(4//rate)==0),
                    pre_pairs=int(hi[t]),post_pairs=int(h[t]),
                    same_pair=int(key in (p/'inner-in-hits.csv').read_text().splitlines()),
                    skin_face=a,cloth_face=b,region=site,panel=part,row=int(r),col=int(c))
    contacts.append(item)

def stats(p,rate):
    label,body,_,_=p.name.split('-')
    name=p.name
    row=(frames if rate else baseline)[name]
    ref=name.replace(label,label.rstrip('124'))
    assert row['input_sha256']==baseline[ref]['input_sha256']
    assert (p/'panel-gravity.bin').read_bytes()==(controls[ref]/'panel-gravity.bin').read_bytes()
    log=(p/'run.log').read_text()
    tag='partial' if row['stop'] else 'belt'
    x=trace(p,tag)
    pre=trace(p,'before-limit')
    last=len(x)-1
    assert last==int(row['last']) and 'LogExit: Exiting.' in log
    ids=np.array(json.loads((p/'fit.json').read_text())['support_ids'])
    e,zones=regions(p)
    stride=4//rate if rate else 1
    phases=4 if rate else 1
    if rate:
        raw=trace(p,'inner-in')
        post=trace(p,'inner-out')
        count=len(post)
        assert count//4==last and len(raw)==count+int(bool(row['stop']))
        assert np.array_equal(raw[3:4*last:4],pre[1:])
        assert np.array_equal(post[3:4*last:4],x[1:])
        calls=re.findall(r'TRP_CADENCE tick=(\d+) phase=(\d+) substeps=(\d+) iterations=(\d+) project=(\d+)',log)
        assert len(calls)==len(raw)
        for i,values in enumerate(calls):
            assert tuple(map(int,values))==(i//4+1,i%4+1,1,5,int((i+1)%stride==0))
        assert len(re.findall(r'TRP_SWEEP step=',log))==len(calls)//stride
        if row['stop']:
            fail=re.search(r'TRP_SHIRT_LIMIT unresolved step=\d+ substep=(\d+)',log)
            assert int(fail[1])==count%4+1 and (count+1)%stride==0
        h,f,s=check(p,'inner-out',count)
        crossings(p,rate,raw,post,h,f,s)
        hf,ff,sf=check(p,tag,len(x))
        assert np.array_equal(h[3::4],hf[1:]) and np.array_equal(f[3::4],ff[1:])
        orig={(i,j) for t,i,j in sf if not t}
        skin={t for t,i,j in s if (i,j) not in orig}
        assert {t//4+1 for t in skin if t%4==3}=={t for t,i,j in sf if (i,j) not in orig}
    else:
        assert log.count('TRP_SHIRT_TIMING calls=1 substeps=4 iterations=5')==2
        post=x[1:]
        raw=pre[1:]
        count=last
    t=np.arange(1,count+1)
    tick=(t-1)//phases+1
    project=t%stride==0
    def ratios(points):
        out=[]
        for i in range(0,len(points),16):
            part=points[i:i+16,13348:]
            out.append(np.linalg.norm(part[:,e['a']]-part[:,e['b']],axis=-1)/e['cap'])
        return np.vstack(out)
    before=ratios(raw[:count])
    after=ratios(post)
    assert np.isfinite(before).all() and np.isfinite(after).all()
    assert (after[project]<=1.000001).all()
    assert np.array_equal(before[~project],after[~project])
    def pct(v):return round(float(max(0,v-1))*100,3)
    def drop(frame):
        return round(float((x[60,13348+ids,2]-x[frame,13348+ids,2]).mean()*10),3) if frame<=last else ''
    # Compare the same completed frames at equal load, as well as the last
    # full frame. A rejected substep is never a successful sample.
    for k in sorted({v for v in (60,70,80,85,89,90,95,100,last) if v<=last}):
        end=k*phases
        for zone,mask in zones.items():
            regions_out.append(dict(case=name,frame=k,zone=zone,over=int((before[end-1,mask]>1.000001).sum()),
                peak_pct=pct(before[end-1,mask].max()),max_in_frame_pct=pct(before[end-phases:end,mask].max())))
    neck=zones['neck']
    for j in range(60*phases-1,count):
        history.append(dict(case=name,frame=int(tick[j]),phase=int(j%phases+1) if rate else '',
                            corrected=int(project[j]),neck_pct=pct(before[j,neck].max()),
                            before_pct=pct(before[j].max()),after_pct=pct(after[j].max()),
                            body_cross=int(h[j]) if rate else '',fold=int(f[j]) if rate else '',
                            new_skin=int(j in skin) if rate else ''))
    def neck_peak(frame):
        return pct(before[(frame-1)*phases:frame*phases,neck].max()) if frame<=last else ''
    result=dict(case=name,load=label.rstrip('124'),body=body,solver_calls=phases,corrections=rate or 1,
                last=last,hold_frames=max(0,last-90),hold_s=round(max(0,last-90)/60,4),failed=row['stop'],
                failed_phase=(count%4+1) if rate and row['stop'] else '',drop80_mm=drop(80),drop90_mm=drop(90),
                neck80_pct=neck_peak(80),neck90_pct=neck_peak(90),cross_frames=row['cross_frames'],
                fold_frames=row['fold_frames'],skin_frames=row['new_skin'],first_bad_frame=row['first_any'],
                edge_a=row.get('edge_a',''),edge_b=row.get('edge_b',''))
    if rate:
        in_hold=t>360
        first_bad=set(np.flatnonzero((h>0)|(f>0)))|skin
        result.update(accepted_substeps=count,projected=int(project.sum()),cross_substeps=int((h>0).sum()),
                      fold_substeps=int((f>0).sum()),skin_substeps=len(skin),
                      first_bad_substep=min(first_bad)+1 if first_bad else '',
                      between_peak_pct=pct(after[~project].max()) if (~project).any() else '',
                      hold_cross=int((h[in_hold]>0).sum()),hold_fold=int((f[in_hold]>0).sum()),
                      hold_skin=sum(i>=360 for i in skin))
    summary.append(result)
    print(name,last,result['neck80_pct'],row['first_any'],flush=True)

for group in groups:
    for b in 'AC':
        ref=f'{group[4:]}-{b}-100-sport'
        stats(controls[ref],0)
        for rate in (1,2,4):
            path=root/group/f'rate{rate}.path'
            base=Path(path.read_text().strip())
            assert path.with_suffix('.txt').read_bytes()==(base/'inputs.txt').read_bytes()
            stats(base/f'{group[4:]}{rate}-{b}-100-sport',rate)
assert len(summary)==8*len(groups) and len(frames)==6*len(groups)
table(root/'cadence.csv',summary)
table(root/'substeps.csv',history)
table(root/'regions.csv',regions_out)
table(root/'contacts.csv',contacts)
