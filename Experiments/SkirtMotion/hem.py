"""Track the hem relative to pelvic translation and free body, not world height."""
from analyze import *
d,out=map(Path,sys.argv[1:3])
report=[]
for r in jobs7(d):
    name=r['label']
    a,x,z,p,q,y=read7(d,r)
    s=load7(d,r)
    w=joint(s,'root')[:,2]
    level=x[:,-N:,2].astype(float).mean(1)-w
    dz=10*(level-level[300])
    upper=10*(x[:,:N,2].mean(1)-w)
    k=r['key']
    for phase,(lo,hi) in phases.items():
        if phase=='rest':continue
        frames=slice(lo,hi+1)
        d0=dz[frames]
        f=lo+int(d0.argmax())
        report.append(dict(label=name,key=k,action=r['action'],rep=r['rep'],phase=phase,
            rise_max_mm=d0.max(),rise_min_mm=d0.min(),peak_frame=f,
            rise_end_mm=dz[hi],wide_675_mm=dz[675],lift_1074_mm=dz[1074],
            top_shift_end_mm=upper[hi]-upper[300],final_rest_change_mm=dz[-1]))
table(out/'hem.csv',report)
for style in ('narrow','flare'):
    for ph in ('walk','wide','side','lift','common'):
        rows=[r for r in report if r['key'].startswith(style+'70_') and r['phase']==ph]
        print(style,ph,np.round(np.median([[r[k] for k in ['rise_max_mm','rise_end_mm','final_rest_change_mm']] for r in rows],0),2))
