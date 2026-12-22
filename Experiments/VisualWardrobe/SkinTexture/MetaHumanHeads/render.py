# Tiny software renderer for previews: perspective, z-buffer, PBR-ish skin shading.
import os, sys, numpy as np, numba
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
import glb
from PIL import Image

@numba.njit(cache=True, parallel=False)
def raster(sx, sy, sz, F, W, H, zb, fid, b0, b1):
    for t in range(F.shape[0]):
        a,b,c = F[t,0],F[t,1],F[t,2]
        if sz[a]<=0 or sz[b]<=0 or sz[c]<=0: continue
        x0,y0,x1,y1,x2,y2 = sx[a],sy[a],sx[b],sy[b],sx[c],sy[c]
        den = (y1-y2)*(x0-x2)+(x2-x1)*(y0-y2)
        if abs(den)<1e-12: continue
        xmin=max(int(min(x0,x1,x2)),0); xmax=min(int(max(x0,x1,x2))+1,W-1)
        ymin=max(int(min(y0,y1,y2)),0); ymax=min(int(max(y0,y1,y2))+1,H-1)
        for y in range(ymin,ymax+1):
            py=y+0.5
            for x in range(xmin,xmax+1):
                px=x+0.5
                w0=((y1-y2)*(px-x2)+(x2-x1)*(py-y2))/den
                w1=((y2-y0)*(px-x2)+(x0-x2)*(py-y2))/den
                w2=1-w0-w1
                if w0<0 or w1<0 or w2<0: continue
                z = w0*sz[a]+w1*sz[b]+w2*sz[c]
                if z < zb[y,x]:
                    zb[y,x]=z; fid[y,x]=t; b0[y,x]=w0; b1[y,x]=w1

def look(eye, target, up=(0,1,0)):
    eye=np.array(eye,float); target=np.array(target,float)
    f=target-eye; f/=np.linalg.norm(f); r=np.cross(f,up); r/=np.linalg.norm(r); u=np.cross(r,f)
    return eye, r, u, f

def srgb2lin(c): c=c/255.0; return np.where(c<=0.04045,c/12.92,((c+0.055)/1.055)**2.4)
def lin2srgb(c): c=np.clip(c,0,1); return np.where(c<=0.0031308,c*12.92,1.055*c**(1/2.4)-0.055)

def sample(img, uv):
    H,W = img.shape[:2]
    x = np.clip(uv[:,0]*W-0.5,0,W-1.001); y=np.clip(uv[:,1]*H-0.5,0,H-1.001)
    x0=x.astype(int); y0=y.astype(int); fx=(x-x0)[:,None]; fy=(y-y0)[:,None]
    if img.ndim==2: img=img[...,None]
    c = img[y0,x0]*(1-fx)*(1-fy)+img[y0,x0+1]*fx*(1-fy)+img[y0+1,x0]*(1-fx)*fy+img[y0+1,x0+1]*fx*fy
    return c

def render(mesh, tex, eye, target, fov=30, W=900, H=1200, ss=2, bg=(0.93,0.93,0.94), lights=None, exposure=1.0):
    V,N,T,UV,F = mesh['V'],mesh['N'],mesh['T'],mesh['UV'],mesh['F']
    Wp,Hp=W*ss,H*ss
    e,r,u,f = look(eye,target)
    rel=V-e; cx=rel@r; cy=rel@u; cz=rel@f
    fl = 0.5*Hp/np.tan(np.radians(fov)/2)
    sx = Wp/2 + fl*cx/np.maximum(cz,1e-6); sy = Hp/2 - fl*cy/np.maximum(cz,1e-6)
    zb=np.full((Hp,Wp),1e9); fid=np.full((Hp,Wp),-1,np.int64); b0=np.zeros((Hp,Wp)); b1=np.zeros((Hp,Wp))
    raster(sx,sy,cz,F,Wp,Hp,zb,fid,b0,b1)
    m = fid>=0; t=fid[m]; w0=b0[m][:,None]; w1=b1[m][:,None]; w2=1-w0-w1
    def interp(A): return A[F[t,0]]*w0+A[F[t,1]]*w1+A[F[t,2]]*w2
    uv=interp(UV); n=interp(N); tg=interp(T[:,:3]); p=interp(V)
    n/=np.linalg.norm(n,axis=1,keepdims=True); tg-=n*(tg*n).sum(1,keepdims=True); tg/=np.linalg.norm(tg,axis=1,keepdims=True)
    bt=np.cross(n,tg)
    alb = srgb2lin(sample(tex['base'],uv)[:,:3])
    rough = sample(tex['rough'],uv)[:,0]/255.0
    nm = sample(tex['normal'],uv)[:,:3]/255.0*2-1
    nm[:,1]*=-1  # DX -> GL
    nn = tg*nm[:,0:1]+bt*nm[:,1:2]+n*nm[:,2:3]; nn/=np.linalg.norm(nn,axis=1,keepdims=True)
    vdir = e-p; vdir/=np.linalg.norm(vdir,axis=1,keepdims=True)
    if lights is None:
        lights=[((0.6,0.7,0.9),(3.0,2.85,2.6)),((-0.8,0.2,0.5),(0.75,0.85,1.0)),((0.0,0.5,-1.0),(1.3,1.3,1.4))]
    col=np.zeros_like(alb)
    wrap=np.array([0.45,0.25,0.18])
    a2=np.maximum(rough,0.04)**2
    for d,c in lights:
        L=np.array(d,float); L/=np.linalg.norm(L); c=np.array(c)
        ndl=(nn@L)[:,None]
        diff=np.clip((ndl+wrap)/(1+wrap),0,1)**1.0 * (1+wrap)**-0.3
        h=vdir+L; h/=np.linalg.norm(h,axis=1,keepdims=True)
        ndh=np.clip(nn@h if False else (nn*h).sum(1),0,1); ndv=np.clip((nn*vdir).sum(1),1e-3,1)
        D=a2**2/(np.pi*((ndh**2)*(a2**2-1)+1)**2)
        k=a2/2; G=(ndv/(ndv*(1-k)+k))*(np.clip(ndl[:,0],1e-3,1)/(np.clip(ndl[:,0],1e-3,1)*(1-k)+k))
        F0=0.028; vh=np.clip((vdir*h).sum(1),0,1); Fr=F0+(1-F0)*(1-vh)**5
        spec=(D*G*Fr/(4*ndv*np.clip(ndl[:,0],1e-3,1)))*np.clip(ndl[:,0],0,1)
        col+= alb*diff*c/np.pi*np.pi*0.32 + spec[:,None]*c*0.32
    amb = 0.18*(0.6+0.4*nn[:,1:2]) * np.array([1.0,0.97,0.95])
    col += alb*amb
    col*=exposure
    col = col*(2.51*col+0.03)/(col*(2.43*col+0.59)+0.14)  # ACES fit
    img=np.zeros((Hp,Wp,3)); img[:]=srgb2lin(np.array(bg)*255)
    img[m]=col
    out=lin2srgb(img)
    out=(out*255+0.5).astype(np.uint8)
    im=Image.fromarray(out).resize((W,H),Image.LANCZOS)
    return im

def load_tex(prefix):
    return dict(base=np.asarray(Image.open(prefix+'_BaseColor.png').convert('RGB')).astype(np.float32),
                normal=np.asarray(Image.open(prefix+'_Normal_DX.png').convert('RGB')).astype(np.float32),
                rough=np.asarray(Image.open(prefix+'_Roughness.png').convert('L')).astype(np.float32))
