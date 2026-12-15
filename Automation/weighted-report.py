"""Audit accepted output frames, including the last second of the fixed-pose hold."""
import re,sys,ctypes as ct,json,os,subprocess,hashlib
from pathlib import Path
import numpy as np
import runpy
root=Path(sys.argv[1])
audit=runpy.run_path(str(Path(__file__).with_name('garment-check-report.py')))
fn=ct.CDLL(str(root/'neck-display.so')).display
I,P,D=ct.c_int,ct.c_void_p,ct.c_double
fn.argtypes=[I,I,I,P,I,P,I,P,P,P,D,D]
fn.restype=None

def norm(x):
    return np.linalg.norm(x,axis=-1)
def mm(x):
    return round(float(x),5)
def checked(p,tag,n):
    # Independently reproduce the pair list, and compare to completed UE study output.
    src=p/(tag+'.raw')
    case=root/'checked'/p.parent.name/p.name
    case.mkdir(parents=True,exist_ok=True)
    digest=hashlib.sha256(src.read_bytes()).hexdigest()
    final=case/(tag+'-'+digest+'.csv')
    if not final.exists():
        tmp=final.with_suffix('.incomplete')
        with tmp.open('w') as f:
            subprocess.run([p.parent/'inspect',src.name],cwd=p,stdout=f,check=True,
                           env={**os.environ,'OMP_NUM_THREADS':'6'})
        tmp.replace(final)
    if tag=='belt':
        assert (p/'hits.csv').read_bytes()==final.read_bytes(),p
    cross=np.zeros(n,int)
    folds=np.zeros(n,int)
    skin=set()
    for line in final.read_text().splitlines():
        t,i,j=map(int,line.split(','))
        assert 0<=t<n and 0<=i<j<37060
        if j<26692:skin.add((t,i,j))
        elif i<26692:cross[t]+=1
        else:folds[t]+=1
    assert any(t==n-1 for t,i,j in skin), 'missing last frame'
    return cross,folds,skin
def measure(mode,p):
    log=(p/'run.log').read_text()
    failure=re.search(r'TRP_STOP contact=1 step=(\d+)',log)
    assert bool(failure)!=('TRP_WHOLE_COMPLETE' in log)
    if failure:
        assert 'TRP_SHIRT_LIMIT unresolved' in log
    else:
        assert 'LogExit: Exiting.' in log and 'TRP_HOLD contact=1 step=390 pose=90' in log
    assert 'TRP_SHIRT_TIMING calls=4 substeps=1 iterations=5' in log
    tag='partial' if failure else 'belt'
    x=audit['trace'](p,tag)
    n=len(x)
    assert n==(int(failure[1]) if failure else 391)
    body=np.fromfile(p/'whole.bin','<i4',26692*3,offset=8+16*13348).reshape(-1,3)
    f=np.fromfile(p/'fit.bin','<i4',offset=8+12*5260).reshape(-1,3)
    edges=np.ascontiguousarray(f[:,:2]+13348)
    limits=f[:,2].copy().view('<f4')
    mesh=np.load(p/'shirt.npz')
    tri=np.ascontiguousarray(mesh['faces']+13348,dtype='<i4')
    meta=json.loads((p/'fit.json').read_text())
    mat=np.fromfile(p/'grain.bin','<f4').reshape(-1,2,2)
    h,fold,skin=checked(p,tag,n)
    base={(i,j) for t,i,j in skin if t==0}
    new={(i,j) for t,i,j in skin}-base
    support=x[:,13348+np.array(meta['support_ids']),2].mean(1)
    z=x[:,13348:,2].mean(1)
    def ratios(xx):
        grain=0
        edge=0
        for i in range(0,len(xx),12):
            a=xx[i:i+12]
            q=a[:,tri]
            grain=max(grain,norm(mat@(q[:,:,1:]-q[:,:,:1])).max())
            edge=max(edge,(norm(a[:,edges[:,0]]-a[:,edges[:,1]])/limits).max())
        return round(float(grain),7),round(float(edge),7)
    grain,edge=ratios(x)
    assert grain<1.00001 and edge<1.00001
    residual=re.search(r'TRP_SWEEP_RESIDUAL ratio=([.\d]+) edge=\d+,\d+ grain=([.\d]+) row=(\d+)',log)
    row=dict(mode=mode,width_cm=round(meta['tapes']['chest']['flat_cm'],1),stop=int(failure[1]) if failure else '',
             hold_frames=max(n-91,0),peak_grain=grain,peak_edge=edge,
             residual_edge=residual[1] if residual else '',residual_grain=residual[2] if residual else '',
             first_cross=audit['first'](h),cross=np.count_nonzero(h),cross_peak=h.max(),cloth_fold=np.count_nonzero(fold),
             new_skin_pairs=len(new),drop_mm=mm(10*(z[60]-z[-1])) if n>60 else "",yoke_drop_mm=mm(10*(support[60]-support[-1])) if n>60 else "",
             last_cross=h[-1],last_fold=fold[-1])
    if n>90:
        row.update(hold_drop_mm=mm(10*(z[90]-z[-1])),hold_cross=np.count_nonzero(h[91:]))
    if n>=151:
        v=np.diff(x[-61:,13348:],axis=0)*600
        row.update(last_s_drop_mm=mm(10*(z[-61]-z[-1])),rms_mm_s=mm(np.sqrt((v**2).sum(-1).mean())),
                   p99_speed_mm_s=mm(np.percentile(norm(v),99)))
    if n>=110:
        y=x.copy()
        fn(n,x.shape[1],len(body),body.ctypes.data,len(edges),edges.ctypes.data,len(tri),tri.ctypes.data,
           x.ctypes.data,y.ctypes.data,.15,.15)
        y.tofile(p/'visual.raw')
        vh,vf,_=checked(p,'visual',n)
        a,b=ratios(y)
        row.update(visual_cross=np.count_nonzero(vh),visual_peak=vh.max(),visual_fold=np.count_nonzero(vf),visual_grain=a,visual_edge=b)
        np.savetxt(root/(mode+'-'+p.name+'-motion.csv'),np.column_stack((np.arange(n),z,support,h,fold,vh,vf)),
                   delimiter=',',fmt=['%d','%.5f','%.5f','%d','%d','%d','%d'],header='frame,z_cm,yoke_cm,cross,fold,visual_cross,visual_fold',comments='')
    print(mode,p.name,n,h.max(),fold.max(),row.get('visual_cross'),flush=True)
    return row
rows=[]
for mode in sys.argv[2:]:
    for p in sorted(Path((root/(mode+'.path')).read_text().strip()).glob('Hold-*')):
        if os.environ.get('TRP_WAIT_FOR_CASES'):
            import time
            for _ in range(180):
                if (p/'run.log').exists() and 'LogExit: Exiting.' in (p/'run.log').read_text():
                    if (p/'partial.raw').exists():break
                    if (p/'hits.csv').exists() and time.time()-(p/'hits.csv').stat().st_mtime>5:break
                time.sleep(2)
        if not (p/'run.log').exists():raise ValueError(p)
        if 'LogExit: Exiting.' not in (p/'run.log').read_text():raise ValueError(p)
        rows.append(measure(mode,p))
assert len(rows)==sum(1 if m in ('Repeat','Stiff100','Stiff116') else 2 for m in sys.argv[2:])
audit['table'](root/'weighted.csv',rows)
