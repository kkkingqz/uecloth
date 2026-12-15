"""B08: unchanged close and loose sleeve patterns plus an explicitly smaller sport tube."""
import hashlib,json,sys,subprocess
import numpy as np
from pathlib import Path
root,cut,model,archive=map(Path,sys.argv[1:])
arm=root/'arm'
arm.mkdir(exist_ok=True)
source=Path((cut/'input.txt').read_text().strip())
subprocess.run([sys.executable,Path(__file__).with_name('sleeve-model.py'),source,arm,'finalists'],check=True)
q=np.load(arm/'close.npz')
rig=np.load(cut/'rig.npz')
skin=np.load(source/'base.npz')['vertices_cm'][rig['keep']]
ref=q['rest'][:29]
world=ref.reshape(-1,3)@q['basis']+q['elbow']
n,k=np.fromfile(model/'regions.bin','<i4',2)
assert len(skin)==n
weights=np.fromfile(model/'regions.bin','<f4',offset=8).reshape(n,k)
labels=[l.split() for l in (model/'regions.txt').read_text().splitlines()]
d=((world[:,None]-skin)**2).sum(2)
ids=d.argpartition(3)[:,:4]
w=1/(.01+np.take_along_axis(d,ids,axis=1))
mix=(weights[ids]*w[:,:,None]).sum(1)/w.sum(1)[:,None]
np.testing.assert_allclose(mix.sum(1),1,atol=2e-5)
print('max distance cm',np.sqrt(d.min(1)).max(),[(l[0],round(float(v),3)) for l,v in zip(labels,mix.mean(0)) if v>.001])
levels=mix@np.array([float(l[1]) for l in labels])
depth=mix@np.array([dict(innerarm=6,outerarm=4,upperarm=8,elbow=2,shoulder=4).get(l[0],5) for l in labels])
np.column_stack((q['normals'].reshape(-1,3),levels,depth*.1)).astype('<f4').tofile(arm/'map.bin')
# The free tube tapers from 220 mm to 169 mm. Preserve the pinned yoke and starting geometry.
r=np.linspace(22.,16.9,21)/(48*np.sin(np.pi/24))
blend=np.maximum(0,1-np.arange(21)/3)[:,None,None]
start=q['placed'][29:]
target=q['centers'][4:-4,None]+r[:,None,None]*q['normals'][4:-4]*(1-blend)+(start[0]-q['centers'][4])*blend
raw=bytearray((arm/'close.bin').read_bytes())
arr=np.frombuffer(raw,'<f4',offset=24).reshape(50,24,8)
arr[29:,:,:3]=target+[0,32,0]
(arm/'sport.bin').write_bytes(raw)
np.savez(arm/'sport.npz',**{**dict(q), 'rest':arr[:,:,:3].copy()})
header=(archive/'fixed/trials.csv').read_text().splitlines()[0]
with (arm/'trials.csv').open('w') as f:
    print(header,file=f)
    for fit in ('sport','close','loose'):
        for mode in (0,1,2):
            print(f'{fit}-T{mode},{fit},1,{1 if fit=="loose" else .97},0.45,6,4,55,1,0.91,40,0.2,1,0,0,0,60,0,1',file=f)
# Recreate the rigid target in SI. Compare later with the actual Chaos output on every frame.
def ramp(a,b):
    s=np.clip((np.arange(601)-a)/(b-a),0,1)
    return s*s*(3-2*s)
theta=np.radians(55)*(ramp(60,120)-ramp(150,210)+ramp(240,260)-ramp(275,295))
sn,cs=np.sin(theta),np.cos(theta)
rot=np.array([[cs,sn*0,sn],[sn*0,cs*0+1,sn*0],[-sn,sn*0,cs]]).transpose(2,1,0)
points=arr[:29,:,:3].reshape(-1,3)
body=points+(points@rot-points)*arr[:29,:,6].reshape(-1,1)
def tube(rows):
    a=np.arange((rows-1)*24)
    b=a-a%24+(a+1)%24
    return np.column_stack((a,b,b+24,a,b+24,a+24)).reshape(-1,3)
out=root/'newton'
out.mkdir(exist_ok=True)
path=out/'B03_A_sport.npz'
np.savez_compressed(path,body_m=(body*.01).astype('f4'),body_tri=tube(29),cloth_m=arr[29:,:,3:6].reshape(-1,3)*.01,
                    cloth_tri=tube(21),pinned=np.arange(24),rest_m=(arr[29:,:,:3].reshape(-1,3)-[0,32,0])*.01)
info=dict(file=path.name,sha256=hashlib.sha256(path.read_bytes()).hexdigest(),dt_s=1/240,pose_step_s=1/60,
          contact_m=.002,friction=.45,ramp_rest_s=40/60,ramp_gravity_s=40/60,density_kg_m2=.35,
          gravity_m_s2=(np.frombuffer(raw,'<f4',3,offset=12)*.01).tolist())
(out/'manifest.json').write_text(json.dumps({path.stem:info},indent=2))
