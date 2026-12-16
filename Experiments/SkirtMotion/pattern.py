"""Fixed eight-gore skirt patterns. All geometry in cm, including planar rest lengths."""
import numpy as np

N=56
LENGTH=54
levels=np.arange(0,LENGTH+1,2)
styles=('narrow','flare')
sizes=(70,76,82)

def norm(v):return np.linalg.norm(v,axis=-1)
def draft(style,waist):
    assert waist in sizes and style in styles
    # Integral upper edge, identical hip line and grain in both cuts.
    drop=np.array([0,2,6,12,16,20,LENGTH])
    width=waist+np.array([0,1,9,21,27,30,24 if style=='narrow' else 88])
    return dict(style=style,waist=waist,drop=drop.tolist(),circumference=width.tolist(),gores=8)

def pattern(spec,profile):
    scale=1+np.array([profile['across'],profile['along']])
    width=np.interp(levels,spec['drop'],spec['circumference'])
    uv=[];idx=[];panels=[]
    k=N//8
    for j in range(8):
        for i,d in enumerate(levels):
            for c in range(k+1):
                a=len(idx)
                idx.append(i*N+(j*k+c)%N)
                uv.append(((c/k-.5)*width[i]/8,d))
                if c==k or i==len(levels)-1:continue
                b=a+k+1
                if (j*k+c+i)%2:
                    panels.extend([[a,b,b+1],[a,b+1,a+1]])
                else:panels.extend([[a,b,a+1],[a+1,b,b+1]])
    uv=np.array(uv,'d');idx=np.array(idx,'i');panels=np.array(panels,'i')
    tri=idx[panels]
    raw=np.stack((panels.ravel(),np.roll(panels,-1,1).ravel()),axis=1)
    edges,ix,count=np.unique(np.sort(idx[raw],axis=1),axis=0,return_inverse=True,return_counts=True)
    assert (count==1).sum()==2*N and (count<=2).all()
    assert (np.unique(idx,return_counts=True)[1]==2).sum()==8*len(levels)
    seam=(edges[:,0]%k==0)&(np.diff(edges,axis=1).ravel()==N)
    assert seam.sum()==8*(len(levels)-1)
    cap=np.full(len(edges),np.inf)
    np.minimum.at(cap,ix.ravel(),norm((uv[raw[:,1]]-uv[raw[:,0]])*scale))
    flat=uv[panels]
    inv=np.linalg.inv(flat[:,1:]-flat[:,:1])/scale[None,:,None]
    grad=np.ascontiguousarray(np.concatenate((-inv.sum(2,keepdims=True),inv),axis=2))
    assert (np.linalg.det(flat[:,1:]-flat[:,:1])<0).all()
    return dict(width=width,edges=edges,cap=cap,tri=tri,gradient=grad,seam=seam,panels=panels,
                idx=idx,uv=uv,scale=scale,support=np.arange(N,dtype='i'),hem=np.arange(N*(len(levels)-1),N*len(levels),dtype='i'))

def guide(body,waist_z):
    # Sample a convex envelope of trunk and legs from cross-sections.
    angles=np.arange(128)*2*np.pi/128
    axes=np.stack((np.sin(angles),-np.cos(angles)),axis=1)
    levels_z=waist_z+1.5-levels*.94
    rings=[]
    for h in levels_z:
        a,b,c=body.transpose(1,0,2)
        sel=(body[:,:,2].min(1)<=h)&(body[:,:,2].max(1)>h)
        p=body[sel].reshape(-1,3);q=np.roll(body[sel],-1,axis=1).reshape(-1,3)
        u=(p[:,2]<=h)&(q[:,2]>h)
        p=p[u];q=q[u]
        xy=p[:,:2]+((h-p[:,2])/(q[:,2]-p[:,2]))[:,None]*(q-p)[:,:2]
        xy=xy[abs(xy[:,0])<25]
        assert len(xy)>10
        bnd=(xy@axes.T).max(0)+.53
        # Consecutive supporting planes of the rounded convex hull.
        normals=np.stack([axes,np.roll(axes,-1,axis=0)],axis=1)
        pts=(np.linalg.inv(normals)@np.stack([bnd,np.roll(bnd,-1)],axis=1)[:,:,None])[:,:,0]
        length=np.r_[0,np.cumsum(norm(np.roll(pts,-1,0)-pts))]
        turn=np.r_[pts,pts[:1]]
        # The front tangent may bridge both legs. Place the seam at x=0 inside it.
        j,=np.flatnonzero((turn[:-1,0]<=0)&(turn[1:,0]>0))
        origin=length[j]-turn[j,0]*(length[j+1]-length[j])/(turn[j+1,0]-turn[j,0])
        v=(np.arange(N)/N*length[-1]+origin)%length[-1]
        xy=np.stack([np.interp(v,length,c) for c in turn.T],axis=1)
        assert abs(xy[0,0])<1e-8 and xy[0,1]<xy[:,1].mean()
        rings.append(np.column_stack((xy,np.full(N,h))))
    return np.array(rings)

def seed(guide,width):
    a=guide.copy()
    centre=a.mean(1,keepdims=True)
    length=norm(a-np.roll(a,1,axis=1)).sum(1)
    a=centre+(a-centre)*np.maximum(1,width/length)[:,None,None]
    return np.ascontiguousarray(a.reshape(-1,3))

def winding(ring,centre):
    a=ring[...,:2]-centre[...,None,:2];b=np.roll(a,-1,axis=-2)
    return np.rint(np.arctan2(a[...,0]*b[...,1]-a[...,1]*b[...,0],(a*b).sum(-1)).sum(-1)/(2*np.pi)).astype(int)
