"""Existing V04 fits and V06 poses. All distances in Anny mm. No clothing trajectories."""
from pathlib import Path
import sys,csv
import numpy as np
from scipy.spatial import cKDTree
from scipy.sparse import csr_matrix
lab=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(lab/'MotionStream'),str(lab/'FitCapacity')]
from feed import motion,Layers
from layers import unit,cap,dot,length
from motion import correction,skin_matrix,column
from slide import advance
from geometry import smooth,volume
from series import Inspector
from inputs import root,previous,patterns,reserve,item,Geometry,strain

stream=root/'2026-12-20_17-34-24Z_V06_4_Anny_Gait_Transitions_and_Shared_Motion'
fit=root/'2026-12-20_15-58-47Z_V04_4_L_Anny_Capacity_Pressure_Release_and_Hold'
rigs=root/'2026-12-20_11-14-09Z_V02_1_Bare_B_S_T_Gravity_and_Inertia'
probe=root/'2026-12-20_14-20-23Z_V03_4_Anny_Travelling_Pressure_and_Slip/inspect.so'


def save(path,rows):
    with path.open('w') as file:
        writer=csv.DictWriter(file,fieldnames=rows[0],lineterminator='\n')
        writer.writeheader()
        for row in rows:
            writer.writerow({k:round(float(v),7) if isinstance(v,(float,np.floating)) else v for k,v in row.items()})


def field(src,dst,n=24,radius=12.):
    d,ids=cKDTree(src).query(dst,n)
    w=1/(d*d+radius**2)
    w/=w.sum(1,keepdims=True)
    return csr_matrix((w.ravel(),(np.repeat(np.arange(len(ids)),n),ids.ravel())),shape=(len(dst),len(src)))


def mul(r,x):
    return np.einsum('nij,nj->ni',r,x)


def sine(x):
    return .5-.5*np.cos(np.pi*np.clip(x,0,1))


def edit(i):
    # Explicit edit on a stationary pose. The motion resource is left untouched.
    return 1.-sine((i-903)/15)+sine((i-933)/15)


class Model:
    def __init__(self,k,b):
        self.key=k+'_'+b
        self.reader=Layers(stream/'parts',b,stream/'parts-run')
        self.b=b
        self.n=dict(np.load(fit/'fit'/(self.key+'_none.npz')))
        self.p=dict(np.load(fit/'fit'/(self.key+'_press.npz')))
        self.g,info=item(patterns,k)
        rig=dict(np.load(rigs/b/'rig.npz'))
        guard=dict(np.load(rigs/b/'Reserve.npz'))
        self.attach_geometry(rig,guard)
        self.bind_static(rig)

    def attach_geometry(self,rig,guard):
        self.ins=Inspector(probe,guard)
        self.fix=correction(guard['v'],rig)
        self.shell=skin_matrix(dict(vertices_cm=guard['v']/10,indices=guard['indices'],
                                     weights=guard['weights'],labels=rig['labels']))
        self.geo=Geometry(previous/'geometry.so',rig['faces'],self.g)
        self.f=self.geo.f

    def bind_static(self,rig):
        # Fit-space maps have no dependence on clip selection, time or spring history.
        x=self.n['skin_mm']
        y=self.n['return_xyz_mm']
        self.ids=ids=self.p['load_ids']
        self.faces=self.f[np.isin(self.f,ids).any(1)]
        self.w=self.p['load']
        self.active=self.w>0
        self.core=self.w>.5
        self.press=self.p['inward_mm']
        self.rim=self.p['delta_mm'].copy()
        self.rim[self.active]=0.
        self.depth=self.p['room_mm']
        assert np.allclose(x[ids]+self.p['delta_mm'],self.p['skin_mm'][ids])
        self.held=self.n['return_held'].astype(bool)
        self.held_tri=self.held[self.g['f']].all(1)
        self.boundary=self.held[self.g['f']].any(1)&~self.held_tri
        self.bind=field(x,y,48,10)
        self.back=field(y,x[ids],16,8)
        self.near=field(x[ids],x[ids],24,10)
        self.follow=field(x[ids],y,16,8)
        self.fade=1-smooth((cKDTree(x[ids]).query(y)[0]-8)/25)
        wt=rig['weights'].astype(float)
        wt/=wt.sum(1,keepdims=True)
        i,j=np.nonzero(wt)
        bone=csr_matrix((wt[i,j],(i,rig['indices'][i,j])),shape=(len(x),len(rig['labels'])))
        self.skin=bone[ids]
        self.cloth=self.bind@bone
        self.guide=y
        self.rest=x
        self.rel=self.back@y-x[ids]
        self.ax=unit(-self.p['delta_mm'])
        # Only active points use this pressure axis. Outlet vectors retain their original direction.
        self.ax[~self.active]=0
        self.t0=self.tension(y)
        self.weights=self.w/self.w.sum()
        self.warp=self.g['work_ratio']
        self.envelope=self.p['hard_ratio']
        self.dist=cKDTree(y).query(x[ids])[0]
        self.hold=0.
        self.prev=0.

    def tension(self,y):
        g=self.g
        ratios=strain(g,y)
        e=np.maximum(0,ratios-1)/np.maximum(.01,g['work_ratio']-1)
        force=np.zeros(len(y))
        np.maximum.at(force,g['f'].ravel(),np.repeat(e.max(1),3))
        return self.back@force

    def drive(self,pose,x,d,*,base_mm=None,gain=None):
        m=pose.matrix_cm.astype(float)
        r=(self.skin@m[:,:,:3].reshape(-1,9)).reshape(-1,3,3)
        t=(self.cloth@m.reshape(-1,12)).reshape(-1,3,4)
        guide=mul(t[:,:,:3],self.guide)+10*t[:,:,3]
        axis=unit(mul(r,self.ax))
        up=r[:,:,2]
        up=unit(up-axis*dot(up,axis)[:,None])
        # Guide is skinned independently. Measure extension and projected opening
        # against the same material neighbourhood as at dressing time.
        tension=self.tension(guide)
        ref=self.back@guide-mul(r,self.rel)
        rel=ref-x[self.ids]-d[self.ids]
        open_mm=dot(rel,axis)
        drive=dot(rel,up)
        tension_curve=smooth((tension+.25)/(.55+self.t0*.5))
        proximity=1-smooth((self.dist+open_mm-4.)/14)
        pressure=self.near@(tension_curve*proximity*self.active)
        pressure*=self.active
        if pose.reset:
            self.prev=self.hold=0.
        if gain is None:
            gain=edit(pose.step)
        load=float(self.weights@pressure)*gain
        travel=float((drive*pressure)@self.weights/max(1.e-9,self.weights@pressure))
        if pose.reset:
            self.prev=travel
        self.hold=advance(self.prev,self.hold,travel,load,4.)
        self.prev=travel
        # Counterfactual only. Same matrices, inertia and cloth. Remove just the sag.
        no_sag=(self.reader.data[pose.step]['base'][self.ids].astype(float)*10
                if base_mm is None else base_mm[self.ids])
        gap0=open_mm+dot(x[self.ids]-no_sag,axis)
        alt=self.near@(tension_curve*(1-smooth((self.dist+gap0-4.)/14))*self.active)
        return dict(axis=axis,up=up,r=r,pressure=pressure*gain,travel=travel,load=load,held=self.hold,
                    gravity_effect=float(self.weights@abs(pressure-alt*self.active))*gain,
                    tension=float(self.weights@tension),opening=float(self.weights@open_mm),gain=gain)

    def frames(self):
        for pose in motion(stream/'parts',self.b):
            x,d,_=self.reader.at(pose)
            if pose.step==0:
                np.testing.assert_allclose(x[self.ids],self.rest[self.ids],rtol=0,atol=.001)
            yield pose,x,d,self.drive(pose,x,d)
