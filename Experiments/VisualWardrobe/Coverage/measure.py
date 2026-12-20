"""Final geometry vs gravity-settled P0. Report both sides of each pressure zone."""
from bands import dot, normal, length, flux, volume, np, root, sys
sys.path.insert(0,str(root/'Reserve'))
from sections import chain


def bend(n,a,b):
    u=n/length(n)[:,None]
    return np.rad2deg(np.arccos(dot(u[a],u[b]).clip(-1,1)))


def interior(f,n):
    a=f.astype(np.int64).ravel()
    b=np.roll(f,-1,axis=1).astype(np.int64).ravel()
    key=np.minimum(a,b)*n+np.maximum(a,b)
    order=np.argsort(key)
    i=np.flatnonzero(np.diff(key[order])==0)
    return order[i]//3,order[i+1]//3


class Measure:
    def __init__(self,x,f,p,rig,zone):
        self.x=x
        self.f=f
        self.p=p
        # Include the stationary neighbour across the outermost affected edges.
        border=np.zeros(len(x),bool)
        border[p.index]=True
        self.ix=f[border[f].any(1)]
        self.orig=x[self.ix]
        self.n=normal(self.orig)
        self.edges=length(self.orig-np.roll(self.orig,1,axis=1))
        self.a,self.b=interior(self.ix,len(x))
        self.bend=bend(self.n,self.a,self.b)
        self.rest=volume(x[f])
        self.plane=None
        if zone=='cuff':
            j=dict(zip(rig['labels'],rig['bone_heads_cm']*10))
            a=j['lowerarm01.L']
            ax=j['wrist.L']-a
            self.plane=(a+.48*ax,ax/length(ax))
        elif zone in ('belt','overlap'):
            self.plane=(np.array([0.,0.,float(rig['waist_z'])*10]),np.array([0.,0.,1.]))
        if self.plane:
            self.circ=self.circumference(x)
        self.front=zone in ('uniform','sheath','sealed','front')
        if self.front:
            h=abs(x[:,2]-float(rig['bust_z'])*10)<25
            self.mid=h&(abs(x[:,0])<10)&(x[:,1]<0)
            self.apex=h&(abs(x[:,0])>30)&(abs(x[:,0])<140)&(x[:,1]<0)
            self.relief=self.prominence(x)

    def circumference(self,x):
        result=chain(x,self.f,*self.plane)
        return result[1]['length_mm'] if result is not None else np.nan

    def prominence(self,x):
        # Robust prominence in a fixed material strip. Follow the same IDs.
        return np.median(x[self.mid,1])-np.percentile(x[self.apex,1],2)

    def row(self,depth,delta,inspector):
        p=self.p
        y=self.x.copy()
        y[p.ids]+=delta
        pos=y[self.ix]
        n=normal(pos)
        change=abs(bend(n,self.a,self.b)-self.bend)
        ratio=length(pos-np.roll(pos,1,axis=1))/self.edges
        sweep=flux(self.orig,pos-self.orig)
        dv=volume(y[self.f])-self.rest
        np.testing.assert_allclose(dv,sweep.sum(),atol=1.e-7,rtol=0)
        along=dot(delta,p.axis)
        need=p.w*depth
        deficit=(need+along)[p.active].clip(min=0)
        inward=-along[p.active]
        outward=along[~p.active]
        over=(inward-p.limit[p.active]).clip(min=0)
        def bulge(j):
            side=p.area.outlets[p.ids,j]>0
            return float(along[side].max(initial=0))
        clearance=inspector.distance(y[p.ids])
        stats=dict(request_peak_mm=need.max(),depth_mm=inward.max(),median_mm=-np.median(along[p.core]),
                   worst_unmet_mm=deficit.max(),over_limit_mm=over.max(),over_limit_ids=int((over>1.e-4).sum()),
                   under_load_out_mm=max(0.,-inward.min()),
                   half_load_out_mm=along[p.w>=.5].max(initial=0),free_in_mm=max(0.,-outward.min(initial=0)),
                   minus_mm=bulge(0),plus_mm=bulge(1),min_gap_mm=clearance.min(),
                   inward_cc=-sweep.clip(max=0).sum(),outward_cc=sweep.clip(min=0).sum(),balance_cc=dv,
                   bend95_deg=np.percentile(change,95),bend_max_deg=change.max(),
                   strain95_pct=100*np.percentile(abs(ratio-1),95),edge_min=ratio.min(),edge_max=ratio.max(),
                   rotated90=int((dot(n,self.n)<=0).sum()),base_girth_mm='',girth_mm='',base_relief_mm='',relief_mm='')
        if self.plane:
            stats.update(base_girth_mm=self.circ,girth_mm=self.circumference(y))
        if self.front:
            stats.update(base_relief_mm=self.relief,relief_mm=self.prominence(y))
        return stats,y
