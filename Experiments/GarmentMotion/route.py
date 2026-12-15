"""Independent reconstruction from accepted joint positions. Distances in cm."""
import numpy as np

def norm(v):return np.linalg.norm(v,axis=-1)
def unit(v):return v/norm(v)[...,None]
def points(sk,poses):
    ids=[sk['labels'].tolist().index(b) for b in ('upperarm01.L','lowerarm01.L','wrist.L')]
    return np.einsum('fnij,nj->nfi',poses[:,ids,:3,:],np.c_[sk['heads'][ids],np.ones(3)])
def route(joints,travel,indent,segments=128):
    a,e,w=joints
    u,v=unit(e-a),unit(w-e)
    axis=unit(np.cross(u,v))
    outward=np.cross(u,axis)
    angle=np.arccos(np.clip((u*v).sum(-1),-1,1))
    t=angle[:,None,None]*np.linspace(0,1,segments+1)[None,:,None]
    arc=e[:,None,:]+(6.5-np.asarray(indent).reshape(-1,1,1)*.1)*(np.cos(t)*outward[:,None,:]+np.sin(t)*u[:,None,:])
    return np.concatenate([(arc[:,0]-8*u)[:,None,:],arc,(arc[:,-1]+(8-.1*np.asarray(travel).reshape(-1,1))*v)[:,None,:]],axis=1)
