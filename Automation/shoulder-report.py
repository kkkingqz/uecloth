"""Cross-check the support logs against the exact previous unassisted inputs."""
import csv,json,re,subprocess,sys
from pathlib import Path
import numpy as np

root=Path(sys.argv[1]).resolve()
previous=Path((root/'previous.txt').read_text().strip())
groups=sys.argv[2:] or ['ShoulderA','ShoulderC','FlexA','FlexC','ShoulderJointA','ShoulderJointC','FlexJointA','FlexJointC']
subprocess.run([sys.executable,Path(__file__).with_name('loaded-report.py'),root,*groups],check=True)

def read(p):
    return {v['case']:v for v in csv.DictReader(p.open())}

def write(p,rows):
    with p.open('w') as stream:
        w=csv.DictWriter(stream,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)

def mm(x):
    return round(float(x),4)

def casepath(path):
    folder=Path(path.read_text().strip())
    return folder/(folder/'inputs.txt').read_text().split()[0]

def measure(p,row,base,mode):
    log=(p/'run.log').read_text()
    last=int(row['last'])
    x=np.memmap(p/('partial.raw' if row['stop'] else 'belt.raw'),'<f4','r').reshape(-1,18608,3)
    pre=np.memmap(p/'before-limit.raw','<f4','r').reshape(x.shape)
    assert len(x)==last+1 and last>=60
    pins=np.array(json.loads((p/'fit.json').read_text())['support_ids'])
    if mode:
        assert [int(z) for z in (p/'shoulders.txt').read_text().split()]==pins.tolist()
        patch=re.search(r'TRP_SHOULDER_PATCH mode=(\d) faces=(\d+) stitches=6',log)
        assert int(patch[1])==mode and int(patch[2])>0
        records=re.findall(r'TRP_SHOULDER tick=(\d+) gain=([.\d]+) active=(\d+) peak_mm=([.\d]+) sum_mm=([.\d]+)',log)
        assert [int(a[0]) for a in records]==list(range(61,int(row['stop'] or last)+1))
        fade=6 if 'Joint' in p.name else 30
        for t,g,a,_,_ in records:
            expected=np.clip((90+fade-int(t))/fade,0,1) if mode==1 else 1.
            assert abs(float(g)-expected)<.00001
            if mode<3:assert int(a)<=6
            if not expected:assert int(a)==0
        events={int(a[0]):list(map(float,a[1:])) for a in records}
    else:
        events={}
    cloth=x[:,13348:]
    with (p/'fit.bin').open('rb') as stream:
        n,count=np.fromfile(stream,'<i4',2)
        stream.seek(12*n,1)
        edges=np.fromfile(stream,[('a','<i4'),('b','<i4'),('cap','<f4')])
    assert n==5260 and count==len(edges)
    # Limit comparisons to the loading and release interval, before large
    # pose changes can dominate vertical displacement.
    end=min(last,120)
    raw=pre[61:end+1,13348:]
    ratios=np.linalg.norm(raw[:,edges['a']]-raw[:,edges['b']],axis=2)/edges['cap']
    over=(ratios>1.000001).sum(1)
    vertical=(cloth[60,pins,2]-cloth[:,pins,2]).mean(1)*10
    outward=((np.abs(cloth[:,pins,1])-np.abs(cloth[60,pins,1])).mean(1))*10
    for t in range(61,end+1):
        gain,active,peak,total=events.get(t,(0,0,0,0))
        timeline.append(dict(case=p.name,tick=t,gain=gain,active=int(active),peak_adjustment_mm=peak,
                             sum_adjustments_mm=total,drop_mm=mm(vertical[t]),outward_mm=mm(outward[t]),
                             before_peak=round(float(ratios[t-61].max()),6),before_over=int(over[t-61])))
    def at(data,t):return mm(data[t]) if t<=last else ''
    used=[t for t in range(61,end+1) if t in events and events[t][1]>0]
    return dict(case=p.name,baseline=base,mode=mode,patch_faces=patch[2] if mode else '',
                last=last,stop=row['stop'],last_observed=end,first_active=used[0] if used else '',
                active_steps=len(used),max_active=max((int(events[t][1]) for t in used),default=0),
                max_adjustment_mm=max((events[t][2] for t in used),default=0),
                last_gain=events[end][0] if mode else '',drop90_mm=at(vertical,90),outward90_mm=at(outward,90),
                before_over90=int(over[29]) if last>=90 else '',drop_end_mm=at(vertical,end),
                cross=row['cross_frames'],cloth_self=row['fold_frames'],new_skin=row['new_skin'],over=row['over'])

rows=read(root/'loaded.csv')
before=read(previous/'loaded.csv')
timeline=[]
results=[]
for group in groups:
    b=group[-1]
    key='Hold' if group.startswith('Shoulder') else 'Elbow'
    ref=casepath(previous/key/(b+'.path'))
    if not any(r["case"]==ref.name for r in results):results.append(measure(ref,before[ref.name],ref.name,0))
    for mode,label in enumerate(['Release','Slide','Area'],1):
        p=casepath(root/group/(label+'.path'))
        assert before[ref.name]['input_sha256']==rows[p.name]['input_sha256']
        results.append(measure(p,rows[p.name],ref.name,mode))
assert len(rows)==3*len(groups)
write(root/'support.csv',results)
write(root/'timeline.csv',timeline)
