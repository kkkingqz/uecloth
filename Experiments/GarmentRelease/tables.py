"""Collect repeat-level and paired descriptive statistics without a visual pass threshold."""
from pathlib import Path
import csv,json,sys,hashlib,itertools
import numpy as np
from validate import rows,trace
main,depth,diag,pre,out=map(Path,sys.argv[1:6])
partial='--partial' in sys.argv

def read(p):
    with p.open() as f:return list(csv.DictReader(f))
def write(name,records):
    with (out/(name+'.csv')).open('w') as f:
        writer=csv.DictWriter(f,list(records[0]),lineterminator='\n')
        writer.writeheader()
        for r in records:writer.writerow({k:round(float(v),5) if isinstance(v,(float,np.floating)) else v for k,v in r.items()})
def by(records,*keys):
    def index(r):return tuple(r[k] for k in keys)
    return {k:list(rr) for k,rr in itertools.groupby(sorted(records,key=index),index)}

reports=[]
for d,folder,endpoint in [(main,'pairs','ends'),(depth,'depth','ends_depth')]:
    if not (d/'cases.txt').exists() and partial:continue
    for key,mode,label in rows(d):
        a=diag/folder/(label+'.json')
        b=diag/endpoint/(label+'.json')
        if partial and not (a.exists() and b.exists()):continue
        r=json.loads(a.read_text())
        r.update(json.loads(b.read_text()))
        assert (r['case']+'_'+r['start'],str(r['mode']),r['rep'])==(key,mode,int(label[-1]))
        r['group']=r['case'].split('_')[0]
        r['diff_body']=abs(r['body_end']-r['body_bvh'])
        r['diff_tissue']=abs(r['skin_end']-r['skin_bvh'])
        r['diff_cloth']=abs(r['self_end']-r['fold_bvh'])
        reports.append(r)
write('trials',reports)
ab=[]
for (case,start,m),rs in by(reports,'case','start','mode').items():
    if partial and len(rs)!=3:continue
    assert len(rs)==3
    obj=dict(case=case,start=start,mode=m,group=rs[0]['group'])
    for k,v in rs[0].items():
        if k in obj or k in ('rep','sha256'):continue
        obj[k]=np.median([r[k] for r in rs])
    key=case+'_'+start
    d=main if m==1 else depth
    x=[trace(d,key,m,f'{key}_{m}_{i}')[0][-1].astype(float)*10 for i in range(1,4)]
    dr=[np.linalg.norm(u-v,axis=1) for u,v in itertools.combinations(x,2)]
    obj['repeat_rms_max']=max(np.sqrt(np.mean(v*v)) for v in dr)
    obj['repeat_point_max']=np.max(dr)
    obj['unique']=len(set(r['sha256'] for r in rs))
    ab.append(obj)
write('cases',ab)
modes={(r['case'],r['start'],r['mode']):r for r in ab}
pairs={c for c,s,m in modes if (c,'search',1) in modes and (c,'bounded',1) in modes}
extra={c for c,s,m in modes if all((c,'bounded',i) in modes for i in range(4))}
if not partial:
    assert len(pairs)==71 and len(extra)==24 and len(reports)==645 and len(ab)==215
    raw=read(pre/'pre.csv')
    assert len(raw)==48
    for _,samples in by(raw,'case','level').items():
        assert len(samples)==3 and len({r['hash'] for r in samples})==1
    write('precompression',[{k:v for k,v in r.items() if k not in ['hash','seconds','rep']} for r in raw if r['rep']=='1'])
print('records',len(reports),'matched',len(pairs),'depth',len(extra),'repeated',sum(r['unique']==1 for r in ab))
for field in ['body_end','self_end','skin_end','flip_end','body_frames','self_frames','skin_frames','flip_frames','diff_body','diff_tissue','diff_cloth']:
    print(field,sum(r[field]>0 for r in reports),max(r[field] for r in reports))
fields=['indent','arm_peak','forearm_peak','torso_peak','gained','body_end','depth_end','depth_max','body_frames','self_end','skin_end','flip_end','over_pct','peak','warp95','weft95','fold95','fold90','start_neck_gap','neck_gap','cuff','cuff_gap','gap95','hem','speed95','drift95','repeat_rms_max','step50','step95','step99']
agg=[]
for group in ['all','teagan30','teagan32','teagan34','simon34']:
    for name,start,m,cases in [('paired','search',1,pairs),('paired','bounded',1,pairs)]+[('depth','bounded',i,extra) for i in range(4)]:
        data=[modes[c,start,m] for c in sorted(cases) if group=='all' or c.startswith(group)]
        if not data:continue
        row=dict(series=name,group=group,start=start,mode=m,count=len(data))
        row.update({k:np.median([r[k] for r in data]) for k in fields})
        agg.append(row)
        print(*[round(float(v),3) if isinstance(v,np.floating) else v for v in row.values()])
if agg:write('groups',agg)
