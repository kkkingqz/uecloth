# Rasterize Anny mesh into UV space: position, normal, tri id, coverage. Then dilate.
import sys, numpy as np, numba, glb
from scipy import ndimage
R = int(sys.argv[2]) if len(sys.argv)>2 else 4096
d = glb.load(sys.argv[1]); V=d['V']; F=d['F']; UV=d['UV']
N = np.concatenate([d['N'], d['T'][:,:3]],1)  # interpolate normal+tangent together
px = np.stack([UV[:,0]*R, UV[:,1]*R], 1)  # glTF v is image-down

@numba.njit(cache=True)
def rast(px, F, V, N, R, pos, nor, tid, cov):
    for t in range(F.shape[0]):
        a,b,c = F[t,0],F[t,1],F[t,2]
        x0,y0 = px[a]; x1,y1 = px[b]; x2,y2 = px[c]
        den = (y1-y2)*(x0-x2)+(x2-x1)*(y0-y2)
        if abs(den) < 1e-12: continue
        xmin = max(int(np.floor(min(x0,x1,x2)-0.5)),0); xmax=min(int(np.ceil(max(x0,x1,x2)+0.5)),R-1)
        ymin = max(int(np.floor(min(y0,y1,y2)-0.5)),0); ymax=min(int(np.ceil(max(y0,y1,y2)+0.5)),R-1)
        for y in range(ymin,ymax+1):
            py = y+0.5
            for x in range(xmin,xmax+1):
                pxx = x+0.5
                w0 = ((y1-y2)*(pxx-x2)+(x2-x1)*(py-y2))/den
                w1 = ((y2-y0)*(pxx-x2)+(x0-x2)*(py-y2))/den
                w2 = 1-w0-w1
                if w0>=-1e-6 and w1>=-1e-6 and w2>=-1e-6:
                    for k in range(3):
                        pos[y,x,k] = w0*V[a,k]+w1*V[b,k]+w2*V[c,k]
                    for k in range(6):
                        nor[y,x,k] = w0*N[a,k]+w1*N[b,k]+w2*N[c,k]
                    tid[y,x] = t; cov[y,x] = 1
pos = np.zeros((R,R,3),np.float32); nor=np.zeros((R,R,6),np.float32)
tid = np.full((R,R),-1,np.int32); cov=np.zeros((R,R),np.uint8)
rast(px,F,V,N,R,pos,nor,tid,cov)
nn = nor[...,:3]/np.maximum(np.linalg.norm(nor[...,:3],axis=2,keepdims=True),1e-9)
tt = nor[...,3:]; tt = tt - nn*(tt*nn).sum(2,keepdims=True); tt/=np.maximum(np.linalg.norm(tt,axis=2,keepdims=True),1e-9)
nor = np.concatenate([nn,tt],2).astype(np.float32)
# dilate: nearest covered pixel
_, (iy, ix) = ndimage.distance_transform_edt(cov==0, return_indices=True)
posd = pos[iy,ix]; nord = nor[iy,ix]; tidd = tid[iy,ix]
np.savez(sys.argv[3], pos=posd, nor=nord, tid=tidd, cov=cov)
print('covered', cov.sum())
