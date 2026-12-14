"""Sample 12 cm skin patches on Anny using the same rays as the arm study."""
import sys, importlib.util
from pathlib import Path
import numpy as np
source, out = map(Path,sys.argv[1:])
spec=importlib.util.spec_from_file_location('anny_export',Path(__file__).with_name('anny-export.py'))
export=importlib.util.module_from_spec(spec)
spec.loader.exec_module(export)
data=np.load(source/'base.npz')
top=np.load(source/'topology.npz')
v=data['vertices_cm']
faces=top['faces']
labels=list(top['labels'])
joint=lambda name: data['bone_heads_cm'][labels.index(name+'.L')]
hip,knee=joint('upperleg01'),joint('lowerleg01')
elbow=joint('lowerarm01')
waist=np.array([0.,-5.4,float(data['waist_z'])])
vertical=np.array([0.,0.,1.])
zones=[
 ('arm',joint('upperarm01'),elbow),
 ('forearm',elbow,joint('wrist')),
 ('thigh',hip,knee),
 ('waist',waist+vertical,waist-vertical),
 ('abdomen',waist-4*vertical,waist-6*vertical)]
export.COLS=192
mirror=np.array([-1.,1.,1.])
ground=[0.,0.,-v[:,2].min()]
with (out/'Anny.zones').open('wb') as file:
    for name,p,q in zones:
        radius,perim,center,basis=export.arm(v,faces,p,q,envelope=name in ("waist","abdomen"))
        cols=64 if name in ("waist","abdomen") else 32
        rad=np.arange(cols)*2*np.pi/cols
        r=radius[::4,::192//cols]
        pose=np.stack((r*np.cos(rad),r*np.sin(rad),np.broadcast_to(np.arange(-6,7)[:,None],r.shape)),2)
        model=np.linalg.norm(np.roll(pose[6],1,axis=0)-pose[6],axis=1).sum()
        print(name,'perimeter mm',round(perim[24]*10,2),'solver mm',round(model*10,2),
              'radius range cm',r.min().round(2),r.max().round(2),flush=True)
        for t in (center*mirror+ground,basis[[2,0,1]]*mirror,pose):
            np.asarray(t,dtype='<f4').tofile(file)
