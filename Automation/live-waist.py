"""Tension, finite-section coverage, skin motion and triangle crossings in logged waist trials."""
from pathlib import Path
import numpy as np
import os,sys,subprocess,runpy
root=Path(sys.argv[1])
folder=Path((root/'waist.path').read_text().strip())
table=runpy.run_path(str(Path(__file__).with_name('garment-check-report.py')))['table']
def read(p):
    xyz=np.fromfile(p,'<f4').reshape(1200,18,64,3)
    assert np.isfinite(xyz).all()
    return xyz*10-[2.3,4.1,3.7]
def volume(s):
    x,y=s[:,:,:2].transpose(2,0,1)
    return np.trapezoid(.5*(x*np.roll(y,-1,1)-y*np.roll(x,-1,1)).sum(1),dx=10)
def norm(x):return np.linalg.norm(x,axis=-1)
def r(x):return round(float(x),4)
def peak(x):return r(np.max(x))
rows=[]
ref=np.fromfile(root/'waist.bin','<f4').reshape(13,64,5)
for path in sorted(folder.glob('waist*.raw')):
    _,size,mode,stride,weight=path.stem.split('_')
    x=read(path)
    ctl=np.genfromtxt(path.with_suffix('.csv'),delimiter=',',names=True)
    hits=np.fromstring(subprocess.check_output([root/'tube-check','waist',path],env={**os.environ,'OMP_NUM_THREADS':'4'}),sep=' ',dtype=int).reshape(1200,3)
    np.savetxt(root/(path.stem+'-hits.txt'),hits,fmt='%d')
    skin,band=x[:,:13],x[:,13:]
    dr=norm(skin[:,:,:,:2])-norm(ref[:,:,:2])*10
    assert np.min(dr+ref[:,:,4]*10)>-.001
    speed=240*norm(np.diff(x[479:720],axis=0))
    length=norm(band-np.roll(band,1,axis=2)).sum(2)
    np.testing.assert_allclose(length.mean(1)/ctl['rest_mm']-1,ctl['mean_strain'],atol=2e-6)
    out=np.flatnonzero(np.abs(band[:,:,:,2]).max((1,2))>60)
    err=norm(x[:720]-read(folder/(path.stem.replace('_2_2_','_2_1_')+'.raw'))[:720]) if stride=='2' else None
    row=dict(rest_mm=size,mode=mode,controls=0 if mode=='0' else 832//int(stride),gravity=weight,
        first_cross=int(np.argmax(hits[:,0]>0)+1) if hits[:,0].any() else "",cross_steps=np.count_nonzero(hits[:,0]),cross_first_720=np.count_nonzero(hits[:720,0]),
        skin_self=np.count_nonzero(hits[:,1]),cloth_self=np.count_nonzero(hits[:,2]),max_pairs=hits[:,0].max(),
        leaves_section=int(out[0]+1) if len(out) else '',hold_z_mm=r(band[719,:,:,2].mean()),final_z_mm=r(band[-1,:,:,2].mean()),
        perimeter_mm=r(length[719].mean()),hold_stretch_pct=r(100*ctl[719]['mean_strain']),active=ctl[719]['active'],
        indent_mm=peak(-dr[719]),rim_mm=peak(dr[719]),loss_pct=r((1-volume(skin[719])/volume(skin[0]))*100),
        final_skin_mm=peak(abs(dr[-1])),skin_rms_mm_s=r(np.sqrt(np.mean(speed[:,:13]**2))),
        cloth_rms_mm_s=r(np.sqrt(np.mean(speed[:,13:]**2))))
    if err is not None:row.update(skin_p95_mm=r(np.percentile(err[:,:13],95)),skin_max_mm=peak(err[:,:13]),cloth_p95_mm=r(np.percentile(err[:,13:],95)),cloth_max_mm=peak(err[:,13:]))
    print(*row.values(),flush=True)
    rows.append(row)
assert len(rows)==14
table(root/'waist.csv',rows)
