"""Offline geometric projection onto four independent length bounds via Clarabel."""
import numpy as np
from scipy import sparse as sp
import clarabel
from inputs import strain


def project(geo,x,p,cap,trace):
    g=geo.g
    # Affine maps from sewn vertices to one millimetre of each pattern direction.
    f=g['f']
    a=g['direction_coeff']
    coef=np.concatenate([-a.sum(2,keepdims=True),a],axis=2)
    gap,ids,w=geo.closest(x,p)
    near=np.einsum('ij,ijk->ik',w,x[ids])
    n=(p-near)/np.where(abs(gap)>1.e-10,gap,1.)[:,None]
    # Fixed tangent half-spaces are local approximations. Audit actual triangles after.
    plane=sp.csr_matrix((n.ravel(),np.arange(p.size),np.arange(0,p.size+1,3)),
                        shape=(len(p),p.size))
    current=strain(g,p)
    active=current>.96*cap
    out=p
    for step in range(4):
        if (current<=cap).all() and gap.min()>0:
            break
        active|=current>.99*cap
        # For dense problems include all nearby constraints from the first solve.
        if active.mean()>.025 or step==3:
            active[:]=True
        i,j=np.nonzero(active)
        count=len(i)
        mat=sp.csr_matrix((coef[i,j].ravel(),f[i].ravel(),np.arange(0,3*count+1,3)),
                          shape=(count,len(p)))
        op=sp.kron(mat,np.vstack([np.zeros(3),np.eye(3)]),format='csc')
        A=sp.vstack([-plane,-op],format='csc')
        rhs=np.empty((count,4))
        rhs[:,0]=cap[i,j]-1.e-5
        rhs[:,1:]=mat@p
        h=np.r_[gap-1.7,rhs.ravel()]
        cones=[clarabel.NonnegativeConeT(len(p))]+[clarabel.SecondOrderConeT(4)]*count
        opts=clarabel.DefaultSettings()
        opts.verbose=False
        opts.max_threads=1
        opts.max_iter=65
        opts.direct_solve_method='qdldl'
        solution=clarabel.DefaultSolver(sp.eye(p.size,format='csc'),np.zeros(p.size),A,h,cones,opts).solve()
        status=str(solution.status)
        trace.append((step,count,status,solution.iterations,round(solution.solve_time,4)))
        if status not in ('Solved','AlmostSolved'):
            break
        out=p+np.array(solution.x).reshape(p.shape)
        current=strain(g,out)
        if (current<=cap).all():
            break
    return out


if __name__=='__main__':
    from inputs import load
    for code,b in [('W21','S'),('W49','B'),('W30','T')]:
        g,info,r,x,s,geo,cap,y=load(code,b)
        trace=[]
        q=project(geo,x,y,cap,trace)
        print(code,b,trace,(strain(g,q)/cap).max(),geo.pairs(x,[q])[0,:2],geo.closest(x,q)[0].min(),flush=True)
