"""Geometry exchange for R3. SI units, local XYZ retained, triangles indexed from zero."""
import hashlib
import json
from pathlib import Path
import sys
import numpy as np

study,arm=(Path(x).resolve() for x in sys.argv[1:])
dest=study/'neutral'
dest.mkdir(exist_ok=True)
manifest={}

def tube(rows,cols):
    a=np.arange((rows-1)*cols)
    b=a-a%cols+(a+1)%cols
    return np.column_stack((a,b,b+cols,a,b+cols,a+cols)).reshape(-1,3)

def save(name,meta,**data):
    f=dest/(name+'.npz')
    np.savez_compressed(f,**data)
    with np.load(f,allow_pickle=False) as saved:
        for key,v in data.items():
            np.testing.assert_array_equal(saved[key],v)
        for layer in ('body','cloth'):
            n=saved[layer+'_m'].shape[-2]
            tri=saved[layer+'_tri']
            assert tri.min()==0 and tri.max()<n and len(np.unique(tri))==n
            assert np.isfinite(saved[layer+'_m']).all()
    manifest[name]=dict(**meta,sha256=hashlib.sha256(f.read_bytes()).hexdigest(),file=f.name)

def rings(rows,radius):
    a=np.arange(32)*np.pi/16
    pos=np.zeros((rows,32,3))
    pos[:,:,:2]=radius*np.column_stack((np.cos(a),np.sin(a)))
    pos[:,:,2]=.01*(np.arange(rows)-rows//2)[:,None]
    return pos.reshape(-1,3)

for size in [105,96,89,80]:
    save('B01_'+str(size),dict(dt_s=1/240,gravity_m_s2=[0,0,0],contact_m=.001,friction=0,
        ramp_rest_s=1,density_kg_m2=.35),body_m=rings(13,.05),body_tri=tube(13,32),
        cloth_m=rings(5,.0525),cloth_tri=tube(5,32),rest_m=rings(5,.05*size/100))

src=arm/'fixed'
b=np.fromfile(src/'close.bin','<f4',offset=24).reshape(-1,8)[29*24:]
x=np.fromfile(src/'close-FPS60.f32','<f4').reshape(601,50*24,3)
np.testing.assert_allclose(b[:,3:6],x[0,29*24:],atol=1e-4)
save('B03_close',dict(dt_s=1/240,pose_step_s=1/60,contact_m=.002,friction=.45,ramp_rest_s=40/60,
    gravity_m_s2=(np.fromfile(src/'close.bin','<f4',3,offset=12)*.01).tolist(),ramp_gravity_s=40/60),
    body_m=x[:,:29*24]*.01,body_tri=tube(29,24),cloth_m=x[0,29*24:]*.01,cloth_tri=tube(21,24),
    pinned=np.flatnonzero(b[:,7]==0),rest_m=(b[:,:3]-[0,32,0])*.01)
for width in ['100','116']:
    p=study/'grid'/'A'/('width-'+width)
    g=np.load(p/'shirt.npz')
    faces=np.fromfile(p/'whole.bin','<i4',26692*3,offset=8+16*13348).reshape(-1,3)
    body=np.fromfile(p/'whole.bin','<f4',13348*4,offset=8).reshape(-1,4)[:,:3]
    start=np.fromfile(p/'sport/fit.bin','<f4',3*len(g['start']),offset=8).reshape(-1,3)
    seams=json.loads((p/'seams.json').read_text())
    for pairs in seams.values():
        a,b=np.array(pairs).T
        np.testing.assert_array_equal(g['weld'][a],g['weld'][b])
    theta=np.radians(json.loads((p/'pattern.json').read_text())['sleeve']['slope_degrees'])
    grain=np.array([[0.,1.],[np.cos(theta),-np.sin(theta)],[-np.cos(theta),-np.sin(theta)]])
    save('B04_A_'+width,dict(dt_s=1/240,gravity_m_s2=[0,0,-9.81],gravity_start_s=1,ramp_gravity_s=.5,
        contact_m=.002,friction=.25,density_kg_m2=.35,limits=[1.4,1.6],seams=seams),
        body_m=body*.01,body_tri=faces,cloth_m=start*.01,cloth_tri=g['faces'],panel_tri=g['tri'],
        panel_m=g['flat']*.01,weld=g['weld'],pieces=g['pieces'],part=g['part'],grain=grain[g['part']%3])
(dest/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
