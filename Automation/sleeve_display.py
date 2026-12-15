import numpy as np

def norm(x):
    return np.linalg.norm(x,axis=-1)

def spread(d):
    # Diffuse the visible correction across adjacent cloth samples while
    # retaining its component along the original contact displacement.
    raw=d.reshape(len(d),21,24,3)
    axis=raw/np.maximum(norm(raw)[...,None],1.e-9)
    y=raw.copy()
    for _ in range(4):
        mid=np.roll(y,1,2)+np.roll(y,-1,2)
        mid[:,1:]+=y[:,:-1]
        mid[:,:-1]+=y[:,1:]
        mid[:,-1]+=y[:,-1]
        y=(mid+raw*.3)/4.3
        y+=axis*np.maximum(0,((raw-y)*axis).sum(-1,keepdims=True))
        y[:,0]=0
        y*=np.minimum(1,.15/np.maximum(norm(y)[...,None],1.e-9))
    return y.reshape(d.shape)

def metric(x,tri):
    # Intrinsic triangle basis independent of rigid rotation in the frame.
    u,v,w=x[:,tri].transpose(2,0,1,3)
    h=norm(v-u)
    g=((v-u)*(w-u)).sum(-1)/h
    k=norm(np.cross(v-u,w-u))/h
    assert np.min(h*k)>1.e-8
    return h,g,k

def principal_strain(reference,display):
    H,G,K=reference
    h,g,k=display
    xx=h/H
    xy=(g-xx*G)/K
    yy=k/K
    high=np.hypot(xx+yy,xy)
    low=np.hypot(xx-yy,xy)
    smax=(high+low)/2
    smin=(high-low)/2
    return smax,smin,100*np.maximum(abs(smax-1),abs(smin-1))
