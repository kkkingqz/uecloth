"""Compare matched shirt trajectories, with separate counts for wrist self-intersection."""
import json,sys,runpy,re
from pathlib import Path
import numpy as np
root,old=map(Path,sys.argv[1:])
audit=runpy.run_path(str(Path(__file__).with_name('garment-check-report.py')))
rows=[]
def norm(a):return np.linalg.norm(a,axis=-1)
def r(x):return round(float(x),2)
def measure(mode,p,end):
    log=(p/'run.log').read_text()
    stop='TRP_SHIRT_LIMIT unresolved' in log
    if not stop and ('TRP_WHOLE_COMPLETE' not in log or 'LogExit: Exiting.' not in log):return
    if not stop and not (p/'hits.csv').exists():return
    tag='partial' if stop else 'belt'
    raw=audit['trace'](p,tag)
    if not stop:assert len(raw)>=end+1
    cross,fold,skin=audit['check'](p,tag,len(raw))
    x=raw[:end+1,13348:]
    n=len(x)
    assert n>60
    g=np.load(p/'shirt.npz')
    support=json.loads((p/'fit.json').read_text())['support_ids']
    distal=np.zeros(len(g['part']),bool)
    measures=[]
    def drop(y):return r(10*(y[60,...,2]-y[-1,...,2]).mean())
    def stats(points,flat):
        arc=norm(np.diff(points,axis=0)).sum(0)
        chord=norm(points[-1]-points[0])
        ref=norm(np.diff(flat,axis=0)).sum(0)
        return [10*arc.mean(),100*(arc.mean()/ref.mean()-1),10*(arc-chord).mean()]
    for i,key in enumerate(g['pieces']):
        ids=g[key]
        if '_' not in key:continue
        if abs(g['flat'][ids[0],0].mean())>abs(g['flat'][ids[-1],0].mean()):ids=ids[::-1]
        distal|=(g['part']==i)&np.isin(g['tri'],ids[-9:]).all(1)
        y=x[:,g['weld'][ids]]
        measures.append([drop(y[:,0]),drop(y[:,-1]),*stats(y[-1],g['flat'][ids]),*stats(y[-1,-9:],g['flat'][ids[-9:]])])
    body=x[:,g['weld'][g['front']]]
    hits=np.loadtxt(p/('partial-hits.csv' if stop else 'hits.csv'),delimiter=',',dtype=int).reshape(-1,3)
    t,i,j=hits[(hits[:,1]>=26692)&(hits[:,0]<n)].T
    wrist=distal[i-26692]|distal[j-26692]
    assert len(i)==fold[:n].sum()
    row=dict(mode=mode,width=p.name.split('-')[2],requested=end,last=n-1,stop=int(stop),
        body_cross_frames=np.count_nonzero(cross[:n]),self_frames=np.count_nonzero(fold[:n]),first=audit['first'](fold[:n]),
        pairs=len(t),wrist_pairs=wrist.sum(),other_pairs=(~wrist).sum(),peak=fold[:n].max(),
        shoulder_drop_mm=drop(x[:,support]),hem_drop_mm=drop(body[:,0]),front_length_pct=r(stats(body[-1],g['flat'][g['front']])[1]))
    row.update(zip('armhole_drop_mm wrist_drop_mm sleeve_mm sleeve_length_pct arc_minus_chord_mm distal_mm distal_length_pct distal_arc_minus_chord_mm'.split(),map(r,np.mean(measures,axis=0))))
    time=re.search(r'TRP_WHOLE contact=1 time=([0-9.]+)',log)
    row['total_run_s']=float(time[1]) if time and n==len(raw) else ''
    rows.append(row)
    print(*row.values(),flush=True)
for size in (100,116):
    for end in (210,390):
        measure('Previous',Path((old/'ContactExtra.path').read_text().strip())/f'Hold-A-{size}-sport',end)
        for file in sorted(root.glob(f'*-{size}-*.path')):
            mode,_,hold=file.stem.split('-')
            if int(hold)+90<end:continue
            p=Path(file.read_text().strip())/f'Hold-A-{size}-sport'
            if (p/'run.log').exists():measure(mode+'-'+hold,p,end)
audit['table'](root/'shirts.csv',rows)
