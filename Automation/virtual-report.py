"""Compare the mounting interval separately from the gravity ramp."""
import sys,runpy,re
from pathlib import Path
import numpy as np
out,base=map(Path,sys.argv[1:])
audit=runpy.run_path(str(Path(__file__).with_name('garment-check-report.py')))
rows=[]
for width,control in [('100','Limited'),('116','LargerLimited')]:
    case='Hold-A-'+width+'-sport'
    coeff=np.fromfile(Path((out/'Both.path').read_text().strip())/case/'grain.bin','<f4').reshape(-1,2,2)
    for mode in ['Control','Virtual','Grain','Both']:
        p=Path(((base/(control+'.path')) if mode=='Control' else out/(mode+'.path')).read_text().strip())/case
        tri=np.load(p/'shirt.npz')['faces']
        log=(p/'run.log').read_text()
        stop=re.search(r'TRP_STOP contact=1 step=(\d+)',log)
        assert bool(stop)!=('TRP_WHOLE_COMPLETE' in log)
        for tag in ['fit-projected','partial' if stop else 'belt']:
            x=audit['trace'](p,tag)
            if mode=='Control':
                # Evaluate archived traces in a separate directory if necessary.
                assert (p/(tag+'-hits.csv')).exists()
            h,f,skin=audit['check'](p,tag,len(x))
            start=0 if tag=='fit-projected' else 61
            limit=240 if start==0 else 91
            peaks=[]
            for step in x[start:limit,13348:]:
                q=step[tri]
                peaks.append(np.linalg.norm(coeff@(q[:,1:]-q[:,:1]),axis=2).max(axis=0))
            peaks=np.stack(peaks)
            h=h[start:limit]
            cross=np.flatnonzero(h)
            row=dict(width=width,mode=mode,stop=stop[1] if stop else '',interval='mount' if not start else 'gravity',
                steps=len(h),cross_steps=len(cross),first=int(cross[0])+max(1,start) if len(cross) else '',
                peak_pairs=h.max(),cloth_self_steps=np.count_nonzero(f[start:limit]),body_self_pairs=len({(i,j) for s,i,j in skin if start<=s<limit}),
                peak_along=round(float(peaks[:,0].max()),6),peak_across=round(float(peaks[:,1].max()),6),
                over_0_1pct=np.count_nonzero(peaks.max(axis=1)>1.001))
            rows.append(row)
            print(*row.values(),flush=True)
audit['table'](out/'shirt.csv',rows)
long=[]
for control in ['Limited','LargerLimited']:
    for p in sorted(Path((out/('Long'+control+'.path')).read_text().strip()).glob('*-sport')):
        log=(p/'run.log').read_text()
        stop=re.search(r'TRP_STOP contact=1 step=(\d+) pose=(\d+)',log)
        fail=re.search(r'TRP_SHIRT_LIMIT unresolved step=\d+ substep=(\d+)',log)
        tag='partial' if stop else 'belt'
        x=audit['trace'](p,tag)
        assert (stop and fail and len(x)==int(stop[1])) or ('TRP_WHOLE_COMPLETE' in log and not stop)
        h,f,skin=audit['check'](p,tag,len(x))
        initial={(i,j) for t,i,j in skin if not t}
        long.append(dict(case=p.name,stop=stop[1] if stop else '',pose=stop[2] if stop else '',substep=fail[1] if fail else '',
            frames=len(x),first_cross=audit['first'](h),cross_frames=np.count_nonzero(h),peak_pairs=h.max(),
            fold_frames=np.count_nonzero(f),new_skin_pairs=len({(i,j) for t,i,j in skin}-initial)))
audit['table'](out/'long.csv',long)
