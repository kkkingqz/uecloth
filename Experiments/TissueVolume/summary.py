"""Group by case and depth before comparing methods."""
from pathlib import Path
import csv,sys,json,re
import numpy as np
from readback import inputs

def table(p,rows):
    with p.open('w') as f:
        w=csv.DictWriter(f,rows[0],lineterminator='\n')
        w.writeheader()
        for r in rows:w.writerow({k:round(v,8) if isinstance(v,float) else v for k,v in r.items()})

def med(rows,group,omit=()):
    out=[]
    for values in dict.fromkeys(tuple(r[k] for k in group) for r in rows):
        rr=[r for r in rows if tuple(r[k] for k in group)==values]
        row=dict(zip(group,values))
        for k in rr[0]:
            if k in group or k in omit:continue
            vals=[float(r[k]) for r in rr if r[k]!='']
            row[k]=np.median(vals) if vals else ''
        out.append(row)
    return out

def gather(d,op,out):
    log=(d/'console.log').read_text()
    assert 'TRP_RELEASE_COMPLETE' in log and not re.search('(: Error:|Fatal error:|Critical error:|Ensure condition failed:|TRP_RELEASE_STOP)',log)
    batches=np.array(re.findall(r'TRP_RELEASE_BATCH \d+/\d+ ([.\d]+)s ([.\d]+)MiB',log),float)
    print(op,'s and MiB',batches[:,0].sum(),batches[:,1].max())
    masses=dict(re.findall(r'TRP_RELEASE_SETUP (\w+) mass_kg=([.\d]+) gravity=-981.00',log))
    res=set(re.findall(r'TRP_RELEASE_RESOLUTION (\w+) iterations=4 substeps=8',log))
    band=op=='band'
    rows=[]
    for _,key,m,name,test,r in inputs(d):
        a=json.loads((d/'observed'/(name+'.json')).read_text())
        assert a['rep']==int(name[-1]) and a['case']==r['case'] and a['test']==int(test[-1]) and a['mode']==m
        if not band:
            assert name in res
            a['mass_g']=float(masses[name])*1000
            g=np.load(r['fixed_file'])
            uv=g['uv'][g['panels']]
            assert abs(a['mass_g']-.017*.5*abs(np.linalg.det(uv[:,1:]-uv[:,:1])).sum())<.02
            end=json.loads((d/'ends'/(name+'.json')).read_text())
            for k,b in [('body','body_bvh'),('fold','fold_bvh'),('new','skin_bvh')]:
                a[b]=end[b]
                if a[k]!=end[b]:print('BVH',name,k,a[k],end[b])
        rows.append(a)
    assert len(rows)==(90 if band else 72)
    for key in set((r['case'],r['mode'],r['test']) for r in rows):
        rr=[r for r in rows if (r['case'],r['mode'],r['test'])==key]
        assert sorted(r['rep'] for r in rr)==[1,2,3]
        if band:assert len(set(r['sha'] for r in rr))==1
    groups=med(rows,['case','figure','mode','test'],['rep','sha'])
    pp=list(csv.DictReader((d/'profiles.csv').open()))
    assert len(pp)==(240 if band else 144)
    table(out/(op+'_trials.csv'),rows)
    table(out/(op+'_medians.csv'),groups)
    table(out/(op+'_profiles.csv'),pp)
    print('half / five / residual / recovery defects',*[max(r[k] for r in rows) for k in ['half_steps','five_steps','residual_mm','recovery_defect_frames']])
    fields='depth_mm rise_mm inward_ml outward_ml loss_ml returned_pct'.split()
    if not band:fields+='body pierce fold over_pct'.split()
    print(*fields)
    for g in med(groups,['mode','test'],['case','figure']):
        print(g['mode'],g['test'],*[round(g[k],3) for k in fields])
    if band:
        for g in med([r for r in pp if r['side']=='free' and r['test']!='1'],['mode','test','edge'],['case','figure','area','side']):
            print(g['mode'],g['test'],g['edge'],*[round(g[k],2) for k in ['depth_mm','height_mm','width_mm','position_mm','returned_pct']])

if __name__=='__main__':gather(Path(sys.argv[1]),sys.argv[2],Path(sys.argv[3]))
