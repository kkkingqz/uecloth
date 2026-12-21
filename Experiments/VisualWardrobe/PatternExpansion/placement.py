"""Initialize W13 from flat panels. Only the initial guess depends on body girths."""
from pathlib import Path
import sys
import numpy as np
from inputs import item, Geometry, previous, limits, MAXIMUM, strain
from static_fit import fit, body_inputs, profiles
from package_io import Package

known=Path('Artifacts/makehuman104')
control=Path('Artifacts/wardrobe104')


def strip(points,inner,outer):
    # Fraction along the curved rise, rather than y alone near its horizontal tangent.
    def param(path):
        lengths=np.r_[0,np.linalg.norm(np.diff(path,axis=0),axis=1).cumsum()]
        return lengths/lengths[-1]
    a,b=param(inner),param(outer)
    end=np.interp(270,outer[:,1],b)
    x,y=points.T
    lo,hi=np.zeros(len(x)),np.ones(len(x))
    for _ in range(28):
        v=(lo+hi)/2
        xi,yi=[np.interp(v,a,c) for c in inner.T]
        xo,yo=[np.interp(v*end,b,c) for c in outer.T]
        u=(x-xi)/(xo-xi)
        above=yi+(yo-yi)*u<y
        lo,hi=np.where(above,v,lo),np.where(above,hi,v)
    return u,v


def place(g,info,x,z):
    levels=np.arange(-30,391,30)
    rows=[]
    for d in levels:
        section=x[(abs(z-x[:,2]-d)<14)&(abs(x[:,0])<225)]
        rows.append((abs(section[:,0]).max(),section[:,1].min(),section[:,1].max()))
    def profile(depth):
        return [np.interp(depth,levels,c) for c in np.array(rows).T]
    pos=np.empty((len(g['uv']),3))
    for name in np.unique(g['panel']):
        mask=g['panel']==name
        pts=g['uv'][mask]
        if name=='waistband':
            a=np.interp(pts[:,0],[0,192.66,382.2,571.74,764.4],np.linspace(-np.pi,np.pi,5))
            depth=pts[:,1]-35
            w,front,back=profile(depth)
            pos[mask]=np.c_[(w+4)*np.sin(a),(front+back)/2-((back-front)/2+4)*np.cos(a),z-depth]
            continue
        front_panel=name.startswith('front')
        sign=1 if name.endswith('L') else -1
        orient=np.array([sign*(1 if front_panel else -1),1])
        def edge(k):
            path=g["uv"][info["contours"][name+"."+k]]*orient
            return path if sign==1 else path[::-1]
        inner=edge('cf')[::-1] if front_panel else edge('cb')
        outer=edge('side') if front_panel else edge('side')[::-1]
        u,v=strip(pts*orient,inner,outer)
        xx,yy=(pts*orient).T
        leg=yy>270
        seam=edge('inseam')
        if front_panel:
            seam=seam[::-1]
        left=np.interp(yy,*seam.T[::-1])
        right=np.interp(yy,*outer.T[::-1])
        u[leg]=((xx-left)/(right-left))[leg]
        depth=270*v+np.maximum(yy-270,0)
        w,front,back=profile(depth)
        ease=np.interp(depth,[0,100,220,270,360],[4,13,17,22,28])
        w+=ease
        a=u*np.pi/2
        t=np.clip((depth-185)/85,0,1)
        t=t*t*(3-2*t)
        split=np.maximum(depth-270,0)*.14
        side=(1-t)*w*np.sin(a)+t*(split+(w-split)*np.sin(a)**2)
        mid=(front+back)/2
        radius=(front-mid-ease if front_panel else back-mid+ease)
        sag=mid+radius*((1-t)*np.cos(a)+t*np.sin(2*a))
        pos[mask]=np.c_[sign*side,sag,z-depth]
    labels=g['labels']
    sewn=np.zeros((len(g['mass']),3))
    np.add.at(sewn,labels,pos)
    return sewn/np.bincount(labels)[:,None]


def run(root,trial,b,*,expanded=None):
    dest=root/trial/b/'static'
    dest.mkdir(parents=True)
    banks=(known/'rigs',known/'reserve',known/'rigs') if expanded is None else (expanded/'body',)*3
    model=body_inputs(b,profiles.parent/'inspect.so',*banks)
    source=control if expanded is None else expanded
    rig=Package(source/b/'fit/package').get('body')
    x=model[0]
    np.testing.assert_array_equal(x,rig['stand_mm'])
    g,info=item(root/'primary','W13')
    spec={'poplin':dict(zip(('warp','weft','bias'),MAXIMUM['linen']))}
    cap=limits(g,dict(info,hard_max_ratio=spec))
    geo=Geometry(previous/'geometry.so',rig['faces'],g)
    s=np.array(info['supports']['waistband'])
    y=place(g,info,x,float(rig['waist_z'])*10)
    if trial=='raised':
        # Trial from V03.4 band range. Move just the upper part of the guess.
        y[:,2]+=20*np.clip((y[:,2]-float(rig['waist_z'])*10+120)/120,0,1)
    if trial=='relaxed':
        y=geo.correct(x,y,g['work_ratio'])
    np.save(dest/'seed.npy',y)
    print('seed',b,geo.pairs(x,[y])[0],geo.closest(x,y)[0].min(),(strain(g,y)/cap).max(),flush=True)
    initial=g,info,rig,x,s,geo,cap,y
    fit(dest,'W13',b,model,False,archive_contours=False,initial=initial)


if __name__=='__main__':
    run(Path(sys.argv[1]),*sys.argv[2:])
