"""Additional distortion of a fixed print caused by corrections on the visible sleeve."""
import sys,runpy,os,subprocess
from pathlib import Path
import numpy as np
from sleeve_display import spread,metric,principal_strain
root,previous=map(Path,sys.argv[1:])
table=runpy.run_path(str(Path(__file__).with_name('garment-check-report.py')))['table']
def norm(x):
    return np.linalg.norm(x,axis=-1)
def mm(x):
    return round(float(x),5)
def q(x,v):
    return mm(np.percentile(x,v))
def tube(n=21):
    a=np.arange((n-1)*24,dtype='<i4')
    b=a-a%24+(a+1)%24
    return np.column_stack((a,b,b+24,a,b+24,a+24)).reshape(-1,3)
tri=tube()
a,b=np.unique(np.sort(np.stack((tri,np.roll(tri,1,axis=1)),axis=2).reshape(-1,2),axis=1),axis=0).T
rows=[]
for fit in ('sport','close','loose'):
    raw=np.fromfile(previous/'arm'/(fit+'-T2.f32'),'<f4').reshape(601,1200,3)[:,-504:].astype(float)
    H,G,K=metric(raw,tri)
    for mode in ('view','smooth','spread'):
        smooth=mode!='view'
        n=1872 if smooth else 1200
        src=previous/(fit+('-smooth-view.f32' if smooth else '-T2-view.f32'))
        data=np.fromfile(src,'<f4').reshape(601,n,3)
        if mode=='spread':
            data[:,-504:]=raw+spread(data[:,-504:]-raw)
            src=root/(fit+'-spread.f32')
            data.tofile(src)
        h=np.fromstring(subprocess.check_output([root/'tube-check','elbow-refined' if smooth else 'sleeve',src],
                        env={**os.environ,'OMP_NUM_THREADS':'6'}),sep=' ',dtype=int).reshape(601,3)
        cloth=data[:,-504:].astype(float)
        shift=(cloth-raw)*10
        change=norm(np.diff(shift,axis=0))
        ratio=norm(cloth[:,a]-cloth[:,b])/norm(raw[:,a]-raw[:,b])
        # Singular values of the change in the 2D material-to-surface map.
        # J = [h g;0 k] * inv([H G;0 K]).
        h1,g1,k1=metric(cloth,tri)
        smax,smin,strain=principal_strain((H,G,K),(h1,g1,k1))
        active=strain>1.e-4
        t,i=np.unravel_index(strain.argmax(),strain.shape)
        row=dict(fit=fit,mode=mode,cross=np.count_nonzero(h[:,0]),skin_folds=np.count_nonzero(h[:,1]),cloth_folds=np.count_nonzero(h[:,2]),
                 max_move_mm=mm(norm(shift).max()),peak_change_mm=mm(change.max()),rms_change_mm=mm(np.sqrt(np.mean(change**2))),
                 peak_edge_pct=mm(100*(ratio.max()-1)),p99_all_pct=q(strain,99),p95_changed_pct=q(strain[active],95),
                 peak_stretch_pct=mm(100*(smax.max()-1)),peak_shrink_pct=mm(100*(1-smin.min())),
                 fraction_gt5_pct=mm(100*(strain>5).mean()),frame=t,ring=i//48,face=i)
        print(*row.values(),flush=True)
        rows.append(row)
        np.save(root/(fit+'-'+mode+'-strain.npy'),strain.astype('<f4'))
table(root/'print.csv',rows)
