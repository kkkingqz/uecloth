"""Check the three recording streams. Summarise repeats before comparing cases."""
import re, csv, json, sys
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'GarmentRelease'))
from analyze import load,trace,norm

def median(rows,keys):
    return {k:float(np.median([r[k] for r in rows])) for k in keys}

def table(path,rows):
    with path.open('w') as f:
        writer=csv.DictWriter(f,rows[0].keys(),lineterminator='\n')
        writer.writeheader()
        writer.writerows({k:round(v,6) if isinstance(v,float) else v for k,v in r.items()} for r in rows)

def analyze(d,out):
    log=(d/'console.log').read_text()
    assert 'TRP_RELEASE_COMPLETE' in log
    lookup={key:(float(m)*1000,float(g)) for key,m,g in re.findall(r'TRP_RELEASE_SETUP (\w+) mass_kg=([.\d]+) gravity=([-\.\d]+)',log)}
    records=[]
    sel={r['case']+'_'+r['mode']:r for r in csv.DictReader((d/'selected.csv').open())}
    geometries={}
    endpoints={}
    batches=np.array(re.findall(r'TRP_RELEASE_BATCH \d+/\d+ ([.\d]+)s ([.\d]+)MiB',log),float)
    for line in (d/'cases.txt').read_text().splitlines():
        key,mode,name,test=line.split('|')
        r=json.loads((d/'observed'/(name+'.json')).read_text())
        end=json.loads((d/'ends'/(name+'.json')).read_text())
        for metric,check in [('body','body'),('fold','fold'),('skin_new','skin')]:
            if r[metric]!=end[check+'_bvh']:print('BVH',name,metric,r[metric],end[check+'_bvh'])
        assert key==r['case']+'_'+r['start'] and r['test']==test
        mass,gravity=lookup[name]
        assert gravity==(0 if test=='weightless' else -981)
        n,b,h,f=np.fromfile(d/(key+'.bin'),'i',4)
        uv=np.fromfile(d/(key+'.bin'),'f',offset=int(16+12*(n+b+h+f))).reshape(f,3,2)
        pattern=.5*abs(np.linalg.det(uv[:,1:]-uv[:,:1])).sum()*.017
        if test in ['equal','iter','four','eight','rigid8','cross8','wrist8']:assert abs(mass-pattern)<.02,(name,mass,pattern)
        if key not in geometries:
            g=load(d,key,sel[key])
            t=g['faces']
            t=t[(g['caps'][0][t]>0).any(1)]
            a,u,v=g['body'][t].astype(float).transpose(1,0,2)
            geometries[key]=(t,.5*norm(np.cross(u-a,v-a)),g['caps'])
        t,area,caps=geometries[key]
        x,z=trace(d,key,mode,name)
        endpoints.setdefault((key,test),[]).append(x[-1].astype(float))
        if z.size:
            assert np.all(z>=0) and np.all(z<=caps[int(int(mode)>=2)]+1.e-5)
            if r['start']=='compressed':assert np.array_equal(z[0],np.fromfile(d/(key+'.depth'),'f'))
            else:assert not np.any(z[0])
        r['above_3mm_cm2']=area[z[-1,t].mean(1)>.3].sum() if z.size else 0.
        r['initial_depth']=float(10*z[0].max(initial=0))
        data=np.load(d/'observed'/(name+'.npz'))
        mat=data['frames']
        before=data['before']
        assert np.isfinite(mat).all() and np.isfinite(before).all()
        after=mat[31:]
        def trailing_clear(values):
            hits=np.flatnonzero(values)
            return int(len(values)-1-hits[-1]) if hits.size else len(values)
        r.update(clear_tail=trailing_clear(after[:,0]),clean_geometry_tail=trailing_clear(after[:,[0,3,4,5]].any(1)),
                 mass_g=mass,pattern_g=float(pattern),free_frames=int(sum(mat[31:,0]>0)),
                 median_area=np.median(mat[31:,1]),max_area=max(mat[:,1]),
                 raw_frames=int(sum(before[:,0]>0)),hold_only=int(sum((before[:,0]==0)&(mat[:31,0]>0))),
                 last60=int(sum(mat[-60:,0]>0)),end_against_original=mat[-1,8],
                 **{k:v for k,v in end.items() if not k.startswith('start_')})
        records.append(r)
    assert len(records)==len(lookup)
    table(out.with_suffix('.csv'),records)
    keys=list(records[0])[4:]
    groups=[]
    for case,start,test in dict.fromkeys((r['case'],r['start'],r['test']) for r in records):
        rows=[r for r in records if (r['case'],r['start'],r['test'])==(case,start,test)]
        assert sorted(r['rep'] for r in rows)==[1,2,3]
        states=endpoints[(case+'_'+start,test)]
        rms=max(np.sqrt(np.mean(norm(x-y)**2))*10 for x in states for y in states)
        groups.append(dict(case=case,start=start,test=test,rms_mm=rms,**median(rows,keys)))
    table(out.with_name(out.name+'_median.csv'),groups)
    print(len(records),round(batches[:,0].sum(),2),batches[:,1].max())
    shown='mass_g body pierce area fold over_pct drop depth volume_ml cuff hand_hits speed95 ms50'.split()
    print(*shown)
    for test in dict.fromkeys(r['test'] for r in groups):
        print(test,*[round(v,2) for v in median([r for r in groups if r['test']==test],shown).values()])
if __name__=='__main__':analyze(*map(Path,sys.argv[1:]))
