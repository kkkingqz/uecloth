from pathlib import Path
import numpy as np
import shutil,sys,csv
sys.path.insert(0,'Experiments/TissueKinematics')
from prepare import ids,matrices,smooth
src,out=map(Path,sys.argv[1:])
for name in ['figures.txt','markers.csv','settings.json','inputs.csv']:shutil.copy(src/name,out)
rows={r['id']:r for r in csv.DictReader((src/'inputs.csv').open())}
tr=np.loadtxt(src/'trajectory.csv',delimiter=',',skiprows=1)
time=np.arange(1261)
def ramp(a,b):return smooth((time-a)/(b-a))
f=ramp(636,714)-ramp(714,792)+ramp(822,840)-ramp(840,858)
tr[:,2:4]+=f[:,None]*[85,30]
for sub in ['combined','straight']:
    d=out if sub=='combined' else out/'straight'
    if sub=='straight':
        d.mkdir()
        tr[:,2]=0
        (d/'figures.txt').write_text('L\n')
        shutil.copy(src/'settings.json',d)
    np.savetxt(d/'trajectory.csv',tr,delimiter=',',header='frame,time_s,elbow,shoulder,lean,turn,hip,knee,x_cm',comments='',fmt='%.15g')
    tr=np.loadtxt(d/'trajectory.csv',delimiter=',',skiprows=1)
    for k in (ids if sub=='combined' else 'L'):
        av=Path(rows[k]['avatar'])
        s=dict(np.load(src/(k+'.npz')))
        u=matrices(np.load(av/'topology.npz'),np.load(av/'A.npz'),tr)
        raw=bytearray((src/(k+'.input')).read_bytes())
        pos=raw.index(s['matrices'].tobytes())
        raw[pos:pos+u.nbytes]=u.tobytes()
        if sub=='combined':assert np.array_equal(u[:637],s['matrices'][:637])
        s['matrices']=u
        np.savez(d/(k+'.npz'),**s)
        (d/(k+'.input')).write_bytes(raw)
