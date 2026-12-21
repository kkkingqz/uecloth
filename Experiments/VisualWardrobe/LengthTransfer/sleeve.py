"""W22 left sleeve, L. Sew the two underarm edges. Use the cap as a prescribed support."""
from tracks import Path, sys, np, here, rigs, unit
import os
import json
from model import Geometry,previous
sys.path.insert(0,str(here.parent/'PatternResource'))
os.environ['patt']=str(here.parents[2]/'Patterns/Womenswear')
from resource_pattern import patterns as builders, metric, outline


def make(out):
    path=Path(os.environ['patt'])
    source=json.loads((path/'garments/W22.json').read_text())['sizes']['L']
    panels={'sleeve_L':source['pieces']['sleeve_L']}
    seams=[s for s in source['seams'] if s['a']==['sleeve_L.under_front']]
    assert len(seams)==1
    spec=dict(pieces=panels,seams=seams)
    fabrics=json.loads((path/'fabrics.json').read_text())['fabrics']
    uv,tri,labels,panel,mass=builders.panels(spec,10.)
    f=labels[tri[:,::-1]]
    assert (np.diff(np.sort(f,axis=1),axis=1)>0).all()
    edges=np.unique(np.sort(np.stack([f,np.roll(f,1,axis=1)],axis=2).reshape(-1,2)),axis=0)
    g=dict(f=f,edges=edges,uv=uv,labels=labels,panel=panel,tri=tri,
           mass=np.bincount(f.ravel(),np.repeat(mass/3,3)))
    g.update(metric(g,panels,fabrics))
    edge=outline(g,panels)
    np.savez(out/'sleeve.npz',**g,hem=labels[edge['sleeve_L.hem']])
    print('W22',len(g['mass']),len(f))
    for b in 'SBT':
        rig=np.load(rigs/b/'rig.npz')
        folder=out/'tracks'/('W22_'+b+'_flex')
        skin=np.load(folder/'skin.npy',mmap_mode='r')[0].astype(float)
        geo=Geometry(previous/'geometry.so',rig['faces'],g)
        t=np.load(folder/'matrices.npy').astype(float)
        j=list(rig['labels'])
        joints=[j.index(k+'.L') for k in ('upperarm01','lowerarm01','wrist')]
        p,q,w=rig['bone_heads_cm'][joints]*10
        a=(q-p)/np.linalg.norm(q-p)
        c=(w-q)/np.linalg.norm(w-q)
        side=np.cross(a,c)
        side/=np.linalg.norm(side)
        # Only the initial 3D wrap spans the available arm length. Rest lengths use L UVs.
        ix=np.unique(labels,return_index=True)[1]
        u,v=uv[ix].T
        width=np.interp(v,[86.81,605.],[140.12,84.])
        phi=np.pi*u/width
        elbow=np.linalg.norm(q-p)
        wrist=elbow+np.linalg.norm(w-q)
        offset=32.+v/605.*(wrist-28.)
        k=offset-elbow
        center=q+np.minimum(k,0)[:,None]*a+np.maximum(k,0)[:,None]*c
        alpha=np.clip(.5+k/90,0.,1.)
        direction=unit(a+(c-a)*alpha[:,None])
        radial=np.cross(direction,side)
        y=center+(width/np.pi+19+7*np.clip((elbow-offset)/110,0,1))[:,None]*(radial*np.cos(phi)[:,None]+side*np.sin(phi)[:,None])
        # Existing static fitting pass improves clearance before the first simulation step.
        y=geo.correct(skin,y,g["work_ratio"])
        pin=v<=87.
        # Interpolate bone transforms for the kinematic reference only.
        y0=np.c_[y,np.ones(len(y))*10]
        z=np.stack([y0@tf[joints[0]].T*(1-alpha[:,None])+y0@tf[joints[1]].T*alpha[:,None] for tf in t])
        np.save(folder/'guide.npy',z.astype('f'))
        np.savez(folder/'arm.npz',stations=offset,elbow=elbow,wrist=wrist,phi=phi,pin=pin,joints=joints)
        print(b,elbow,wrist,'cuff',offset.max(),'pin',pin.sum(),'pairs',geo.pairs(skin,[y]))
if __name__=='__main__':
    make(Path(sys.argv[1]))
