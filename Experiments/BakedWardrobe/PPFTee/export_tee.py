"""Run with the Python distributed with PPF. Only session files in its private tree."""
from pathlib import Path
import sys
import numpy as np
from frontend import App, get_backend


def export(root,k,variant,tag):
    assert get_backend()=='cuda'
    f=np.load(root/k/'input.npz')
    x,tri,rest=f['start'],f['tri'],f['rest']
    avatar=f['body']
    if variant in ('direct','relaxed'):
        x=np.load(root/k/(variant+'.npy'))
    app=App.create(tag)
    app.asset.add.tri('tee',x,tri)
    app.asset.add.tri('body',avatar[0],f['faces'])
    scene=app.scene.create()
    tee=scene.add('tee')
    body=scene.add('body')
    def area(pts):
        d=pts[tri[:,1:]]-pts[tri[:,:1]]
        return np.linalg.norm(np.cross(d[:,0],d[:,1]),axis=1).sum()*.5
    density=.17*area(rest)/area(x)
    cloth={'density':float(density),'young-mod':600. if variant=='stiff' else 60.,'bend':.1,
           'strain-limit':0. if variant in ('open','stiff') else .30,
           'deformation-damping':.01,'bending-damping':.001}
    for key,value in cloth.items():
        tee.param.set(key,value)
    for obj in (tee,body):
        for key,value in [('contact-offset',.00075),('contact-gap',.001),('friction',0. if variant=='slide' else .30)]:
            obj.param.set(key,value)
    pin=body.pin().interp('linear')
    for i in range(1,len(avatar)):
        if not np.array_equal(avatar[i],avatar[i-1]):
            pin.move_to(avatar[i],t_start=(29+i)/60,t_end=(30+i)/60)
    built=scene.build()
    packed=built._vert[1]
    print('PACKED',packed.shape,built._static_vert[1].shape,flush=True)
    # Per-vertex motion is stored as a pinned part of the solved mesh.
    source=np.vstack([x,avatar[0]])
    lookup={tuple(v):i for i,v in enumerate(source)}
    order=np.array([lookup[tuple(v)] for v in packed])
    np.testing.assert_array_equal(np.sort(order),np.arange(len(source)))
    built._concat_rest_vert=np.vstack([rest,avatar[0]])[order].copy()
    built._rest_vert_mask=(order<len(x)).astype(np.uint8)
    session=app.session.create(built)
    params={'dt':1./(480 if variant=='fine' else 120),'fps':60.,'gravity':[0.,0.,-9.81],'frames':45 if variant in ('direct','relaxed') else 210,'air-density':0.}
    for key,value in params.items():
        session.param.set(key,value)
    fixed=session.build()
    print('TRP_EXPORT',tag,fixed.info.path,flush=True)

if __name__=='__main__':
    export(Path(sys.argv[1]),*sys.argv[2:])
