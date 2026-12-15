"""Audit the same recorded surfaces and length bounds for every full-body case."""
import csv,hashlib,json,os,re,subprocess,sys
from pathlib import Path
import numpy as np

def table(file,rows):
    with file.open('w') as f:
        w=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for r in rows for k in r)),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)

def trace(case,tag):
    x=np.memmap(case/(tag+'.raw'),'<f4','r').reshape(-1,13348+5260,3)
    assert np.isfinite(x).all()
    return x

def check(p,tag,n):
    path=p/('hits.csv' if tag in ('belt','unconstrained') else tag+'-hits.csv')
    if not path.exists() or path.stat().st_mtime_ns<(p/(tag+'.raw')).stat().st_mtime_ns:
        tmp=path.with_suffix('.tmp')
        with tmp.open('w') as f:
            subprocess.run([p.parent/'inspect',tag+'.raw'],cwd=p,check=True,stdout=f,env={**os.environ,'OMP_NUM_THREADS':'6'})
        tmp.replace(path)
    skin=set()
    other=np.zeros((n,2),dtype=int)
    with path.open() as f:
        for line in f:
            t,i,j=map(int,line.split(','))
            if j<26692:skin.add((t,i,j))
            else: other[t,int(i>=26692)]+=1
    return other[:,0],other[:,1],skin

def first(a):
    idx=np.flatnonzero(a)
    return int(idx[0]) if idx.size else ''

def case(p):
    log=(p/'run.log').read_text(errors='replace')
    name=p.name
    label,body,_,fabric=name.split('-')
    fail=re.search('TRP_SHIRT_LIMIT unresolved step=(\\d+)',log)
    assert bool(fail)!=('TRP_WHOLE_COMPLETE' in log)
    if not fail:assert 'LogExit: Exiting.' in log
    assert 'TRP_LIMIT_TRACE end=90 gravity=1 start=60 ramp=30' in log
    assert log.count('TRP_SHIRT_TIMING calls=1 substeps=4 iterations=5')==2
    tag='partial' if fail else 'belt'
    post=trace(p,tag)
    pre=trace(p,'before-limit')
    control=trace(p,'control')
    n=len(post)
    assert n==(int(fail[1]) if fail else 91) and len(pre)==n and len(control)==91
    forces=re.findall(r'TRP_LOAD skin=([.\d]+) cloth=([.\d]+)',log)
    m=int(label[-1]) if group=='gravity' else 3
    expected=[327.*(m//2),327.*(m%2)]
    assert len(forces)>=1
    for pair in forces:np.testing.assert_allclose(np.array(pair,float),expected,atol=.002)
    hb,_,sb=check(p,'before-limit',n)
    h,f,s=check(p,tag,n)
    original={(i,j) for t,i,j in s if t==0}
    extra={t for t,i,j in s if (i,j) not in original}
    new=s-sb
    with (p/'fit.bin').open('rb') as stream:
        size,count=np.fromfile(stream,'<i4',2)
        start=np.fromfile(stream,'<f4',3*size).reshape(-1,3)
        edges=np.fromfile(stream,[('a','<i4'),('b','<i4'),('cap','<f4')])
    assert count==len(edges)
    a,b=edges['a'],edges['b']
    q=post[:,13348:]
    np.testing.assert_allclose(q[0],start,atol=.0001)
    ratio=(np.linalg.norm(q[:,a]-q[:,b],axis=2)/edges['cap']).max(1)
    pin=json.loads((p/'fit.json').read_text())['support_ids']
    drop=10*(q[60,pin,2]-q[-1,pin,2]).mean() if n>60 else np.nan
    skin_move=10*np.linalg.norm(post[:,:13348]-pre[:,:13348],axis=2).max()
    if label not in ['Yield','Spread']:assert skin_move==0
    rejected=re.search(r'TRP_SWEEP_RESIDUAL ratio=([.\d]+)',log)
    added={t for t,_,_ in new}
    bad=set(np.flatnonzero((h>0)|(f>0)|(ratio>1.000001)))|extra
    first_post=first(h)
    hash_inputs=hashlib.sha256()
    for key in ['whole.bin','rig.bin','fit.bin','levels.bin','shirt.bin','former.bin','regions.bin','sleeves.bin']:
        hash_inputs.update((p/key).read_bytes())
    result=dict(case=name,body=body,mode=label,last=n-1,failed=n if fail else '',
                first_pre=first(hb),first_post=first_post,cross_frames=int((h>0).sum()),
                pre_at_first=int(hb[first_post]) if first_post!='' else '',
                self_frames=int((f>0).sum()),new_skin_frames=len(extra),projection_skin_frames=len(added),
                projection_skin_pairs=len(new),max_saved_ratio=round(float(ratio.max()),7),
                over=int((ratio>1.000001).sum()),rejected_ratio=rejected[1] if rejected else '',
                first_any=min(bad) if bad else '',combined_ok=int(not fail and not bad),
                drop_mm=round(float(drop),3),max_skin_push_mm=round(float(skin_move),3),
                input_sha256=hash_inputs.hexdigest(),cloth_sha256=hashlib.sha256(q.copy()).hexdigest())
    if group.startswith('joint') or group=='confirm':
        sweeps=re.findall(r'TRP_SWEEP step=(\d+).*?spread_steps=(\d+)',log)
        assert len(sweeps)==n-1+int(bool(fail))
        result['spread_steps']=int(sweeps[-1][1])
        assert label=='Spread' or result['spread_steps']==0
    if group=='gravity':
        result.update(skin_g=m//2,cloth_g=m%2)
    print(label,body,n-1,first_post,len(extra),flush=True)
    return result

if __name__=='__main__':
    root=Path(sys.argv[1]).resolve()
    group=sys.argv[2]
    rows=[]
    for path in sorted((root/group).glob('*.path')):
        base=Path(path.read_text().strip())
        for line in (base/'inputs.txt').read_text().splitlines():
            rows.append(case(base/line.split()[0]))
    assert len(rows)==dict(gravity=4,repeat=15,joint=9,joint10=6,confirm=12)[group]
    for b in set(r['body'] for r in rows):
        assert len({r['input_sha256'] for r in rows if r['body']==b})==1
    table(root/(group+'.csv'),rows)
