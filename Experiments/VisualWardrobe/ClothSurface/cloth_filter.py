"""Display-only spatial filtering of a sewn garment. Input and output in millimetres."""
import numpy as np
from scipy.sparse import csr_matrix,diags
from scipy.sparse.linalg import spsolve
from geometry import smooth


class Surface:
    def __init__(self,tr):
        self.tr=tr
        self.m=tr.m
        g=tr.g
        n=len(g['mass'])
        e=g['edges']
        graph=csr_matrix((1./g['rest'],e.T),shape=(n,n))
        graph=graph+graph.T
        degree=graph.sum(1).A1
        self.mean=diags(1/degree)@graph
        self.hem=np.unique(np.r_[tr.zones['front'],tr.zones['back']])
        if tr.code!='W44':
            return
        f=g['f']
        edges,counts=np.unique(np.sort(np.vstack([f[:,[j,j-1]] for j in range(3)]),axis=1),axis=0,return_counts=True)
        border=np.unique(edges[counts==1])
        top=border[tr.pin[border]]
        bottom=border[~tr.pin[border]]
        active=np.setdiff1d(np.arange(n),border)
        lap=diags(degree)-graph
        t=np.zeros(n)
        t[bottom]=1
        t[active]=spsolve(lap[active][:,active],-lap[active]@t)
        self.t=t[:,None]
        xy=tr.y[0,:,:2].astype(float)
        xy-=xy.mean(0)
        xy=self.filter(xy,24)
        radial=xy/np.linalg.norm(xy,axis=1)[:,None]
        self.front=-radial[:,1,None]
        def map_ring(ring):
            w=np.exp(55*(radial@radial[ring].T-1))
            return ring,w/w.sum(1)[:,None]
        self.rings=[map_ring(r) for r in (top,bottom)]

    def filter(self,x,steps,amount=.70):
        for _ in range(steps):
            x=x+amount*(self.mean@x-x)
        return x

    def skirt(self,y):
        rate=np.full((len(y),1),.7)
        rate[self.hem]=.03
        rate[self.tr.pin]=.005
        a,b=[w@y[ix] for ix,w in self.rings]
        line=a+(b-a)*self.t
        return self.filter(y,36,rate),line,np.linalg.norm(a-b,axis=1,keepdims=True)

    def display(self,x,y,g):
        if self.tr.code=='W21':
            rate=np.full((len(y),1),.70)
            rate[self.hem]=.04
            p=g+self.filter(y-g,24,rate)
            gap,ix,w=self.m.geo.closest(x,p)
            d=p-np.einsum('ij,ijk->ik',w,x[ix])
            p+=d*(np.maximum(0.,1.95-gap)/np.where(abs(gap)>1e-8,gap,1.))[:,None]
            return p
        fair,line,span=self.skirt(y)
        compression=smooth((390-span)/130.)
        weight=compression*smooth((self.front+.05)/.65)*smooth((self.tr.g['height_mm'][:,None]+20.)/130.)
        target=fair+(line-fair)*weight
        p=self.m.geo.correct(x,target,self.tr.g['work_ratio'])
        return p+(g-p)*smooth(1-self.t/.29)
