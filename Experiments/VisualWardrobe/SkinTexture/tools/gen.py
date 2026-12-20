# Procedural skin texture for Anny (MakeHuman UV). All patterns are evaluated on the
# surface position baked into UV space, so colour stays continuous across UV seams.
import sys, json, numpy as np, numba
from numba import prange
from scipy import ndimage
from PIL import Image
import os
from noise import perlin, fbm, worley, PERM, GRAD
KIT = os.environ.get('KIT', 'TRP-Body-UV-v1')   # unpacked TRP-Body-UV-v1.zip
WORK = os.environ.get('WORK', 'work')

OUT = sys.argv[1]; R = 4096
BAKE = sys.argv[2] if len(sys.argv)>2 else WORK+'/bake_S.npz'
d = np.load(BAKE)
pos = d['pos'].astype(np.float32); _nt = d['nor']; nrm = np.ascontiguousarray(_nt[...,:3]); tan = np.ascontiguousarray(_nt[...,3:]); del _nt
R = pos.shape[0]
cov = d['cov']
parts = [p['part'] for p in json.load(open(KIT+'/UV/Parts.json'))]
L = {p:i for i,p in enumerate(parts)}
X,Y,Z = pos[...,0], pos[...,1], pos[...,2]
AX = np.abs(X)

def is_(*names):
    m = np.zeros(lab.shape, bool)
    for n in names: m |= lab==L[n]
    return m
def blob(c, r, ax=None):
    c=np.array(c,np.float32); dx=AX-abs(c[0]) if ax is None else X-c[0]
    d2=(dx**2+(Y-c[1])**2+(Z-c[2])**2)/r**2
    return np.exp(-d2).astype(np.float32)
def sstep(e0,e1,x):
    t=np.clip((x-e0)/(e1-e0),0,1); return t*t*(3-2*t)

# ---------- landmarks (Anny S, metres) ----------
EYE = (0.029, 0.6275, 0.129); MOUTH_Y = 0.5658; MOUTH_W = 0.0215; NOSE = (0.0, 0.5937, 0.1635)
NIP = (0.0915, 0.2606, 0.1906)

# ---------- scalar fields (numba, parallel) ----------
@numba.njit(parallel=True, cache=True)
def fields(pos, out, P, G):
    H,W = pos.shape[:2]
    for y in prange(H):
        for x in range(W):
            px,py,pz = pos[y,x,0],pos[y,x,1],pos[y,x,2]
            out[y,x,0] = fbm(px*9.0, py*9.0, pz*9.0, 4, P, G)          # ~11cm tone
            out[y,x,1] = fbm(px*38.0+5, py*38.0, pz*38.0, 4, P, G)    # ~2.6cm mottling
            out[y,x,2] = fbm(px*140.0+9, py*140.0, pz*140.0, 3, P, G) # ~7mm fine
            f1,f2,idv = worley(px*420.0, py*420.0, pz*420.0, P)       # freckle cells (2.4mm)
            out[y,x,3] = f1; out[y,x,4] = idv/255.0
            out[y,x,5] = fbm(px*22.0+31, py*22.0, pz*22.0, 3, P, G)   # flush variation
F = np.zeros((R,R,6),np.float32); fields(pos, F, PERM, GRAD)
n_tone, n_mott, n_fine, fr_f1, fr_id, n_flush = [np.ascontiguousarray(F[...,i]) for i in range(6)]; del F

# ---------- height for normal map ----------
@numba.njit(parallel=True, cache=True)
def heightfield(pos, nrm, faceW, lipW, softW, out, P, G):
    H,W = pos.shape[:2]; eps = 8e-5
    for y in prange(H):
        for x in range(W):
            nx,ny,nz = nrm[y,x,0],nrm[y,x,1],nrm[y,x,2]
            fw=faceW[y,x]; lw=lipW[y,x]; sw=softW[y,x]
            cell = 1.0/(0.00150*(1-fw)+0.00095*fw)   # pore spacing
            cellF = 1.0/(0.0022*(1-fw)+0.0016*fw)    # skin furrow network
            hs = np.zeros(4)
            for k in range(4):
                px,py,pz = pos[y,x,0],pos[y,x,1],pos[y,x,2]
                if k==1: px+=eps
                elif k==2: py+=eps
                elif k==3: pz+=eps
                f1,f2,idv = worley(px*cell, py*cell, pz*cell, P)
                pr = 0.34 + 0.12*(idv/255.0)
                pore = -max(0.0, 1.0-f1/pr)**1.5 * (0.5+0.5*(idv/255.0))
                c1,c2,cid = worley(px*cellF+3.1, py*cellF+1.7, pz*cellF, P)
                furrow = -np.exp(-(c2-c1)/0.07)
                broad = fbm(px*90.0, py*90.0, pz*90.0, 3, P, G)
                # vertical lip lines
                lip = perlin(px*900.0, py*60.0, pz*120.0, P, G)
                hgt = (pore*0.026*(0.6+0.4*fw) + furrow*0.012)*(1.0-sw*0.6)*(1.0-lw) + broad*0.040 + lip*0.030*lw
                hs[k] = hgt*1e-3
            gx=(hs[1]-hs[0])/eps; gy=(hs[2]-hs[0])/eps; gz=(hs[3]-hs[0])/eps
            gn = gx*nx+gy*ny+gz*nz
            out[y,x,0]=gx-gn*nx; out[y,x,1]=gy-gn*ny; out[y,x,2]=gz-gn*nz

_P = np.asarray(Image.open(KIT+'/UV/Parts.png').convert('RGB'))
lab0 = np.full(cov.shape, -1, np.int16)
for _i,_p in enumerate(json.load(open(KIT+'/UV/Parts.json'))):
    lab0[(_P == tuple(int(_p['color'][k:k+2],16) for k in (1,3,5))).all(2)] = _i
del _P
# relabel by triangle so labels match the baked geometry exactly
tid = d['tid']; Ft = int(tid.max())+1
ok = (cov>0)&(lab0>=0)
cnt = np.zeros((Ft, len(parts)), np.int32)
np.add.at(cnt, (tid[ok], lab0[ok]), 1)
tri_part = cnt.argmax(1); lab = tri_part[tid]
head = is_('head'); body = is_('torso_and_limbs'); hands = is_('hand_L','hand_R'); feet = is_('foot_L','foot_R')
eyeF = is_('eye_front_L','eye_front_R'); eyeB = is_('eye_back_L','eye_back_R')
eyeC = is_('eye_cavity_L','eye_cavity_R'); mouth = is_('mouth_cavity'); tongue = is_('tongue')
skin = head|body|hands|feet
front_face = head & (nrm[...,2] > 0.15)

def srgb2lin(c): c=np.asarray(c,float)/255.0; return np.where(c<=0.04045,c/12.92,((c+0.055)/1.055)**2.4)
def lin2srgb(c): c=np.clip(c,0,1); return np.where(c<=0.0031308,c*12.92,1.055*c**(1/2.4)-0.055)
def mix(a, b, w):
    w = np.clip(w,0,1).astype(np.float32)[...,None]; return (a*(1-w)+b*w).astype(np.float32)
def col(rgb): return srgb2lin(rgb).astype(np.float32)[None,None,:]

# ---------- region weights ----------
faceW = blob((0,0.600,0.135),0.05,ax=0)*front_face
# lips (front projection around the closed mouth line)
u = X/MOUTH_W; dy = Y-MOUTH_Y
bow = 1-0.22*np.exp(-(u/0.16)**2)+0.10*np.exp(-((np.abs(u)-0.28)/0.14)**2)
hu = 0.0074*np.clip(1-u**2,0,1)**0.55*bow
hl = 0.0080*np.clip(1-(u/1.02)**2,0,1)**0.75
inside_u = sstep(-0.0012,0.0006,hu-dy)*sstep(-0.0004,0.0004,dy)
inside_l = sstep(-0.0012,0.0006,hl+dy)*sstep(-0.0004,0.0004,-dy)
lipW = np.clip(inside_u+inside_l,0,1)*head*(Z>0.125)*(np.abs(u)<1.05)
lipW = ndimage.gaussian_filter(lipW, 1.2)
# brows: filled soft shape + hair strokes, front projection
t = (AX-0.0095)/0.046
bc = 0.6400 + 0.0108*np.sin(np.clip(t,0,1)*np.pi*0.80) - 0.005*np.clip(t-0.70,0,1)
th = 0.0058*np.clip(1-t,0,1)**0.8+0.0016
inb = (t>-0.05)&(t<1.08)&head&(nrm[...,2]>0.2)&(Z>0.11)&(np.abs(Y-bc)<0.008)
browW = np.zeros(lab.shape,np.float32)
yy,xx = np.nonzero(inb)
tt=t[yy,xx]; vv=(Y[yy,xx]-bc[yy,xx]); shape = sstep(th[yy,xx]*0.55+0.0012, th[yy,xx]*0.55-0.0008, np.abs(vv-0.0006*(1-tt)))
shape *= sstep(-0.04,0.10,tt)*sstep(1.06,0.90,tt)
phi = np.radians(75-60*sstep(0.0,0.35,tt))          # hair direction: upward at the head, along the arc later
dxl = AX[yy,xx]; ux = -np.sin(phi)*dxl*0 + 0
along = np.cos(phi)*dxl*1.0 + np.sin(phi)*Y[yy,xx]
across = -np.sin(phi)*dxl + np.cos(phi)*Y[yy,xx]
@numba.njit(parallel=True, cache=True)
def strokes(a, b, P, G, out):
    for i in prange(a.shape[0]):
        out[i] = perlin(b[i]*5200.0, a[i]*420.0, 3.3, P, G) + 0.5*perlin(b[i]*9000.0+11, a[i]*700.0, 7.1, P, G)
st = np.zeros(len(yy)); strokes(along.astype(np.float64), across.astype(np.float64), PERM, GRAD, st)
hair = np.clip(0.35+1.6*st,0,1)
browW[yy,xx] = shape*(0.35+0.65*hair)
browW = ndimage.gaussian_filter(browW, 0.6)
# eye cavity proximity (lash line)
from scipy.spatial import cKDTree
ec_pts = pos[(eyeC)&(cov>0)][::3]
tree = cKDTree(ec_pts)
near = head & (np.abs(AX-EYE[0])<0.03) & (np.abs(Y-EYE[1])<0.025) & (Z>0.10)
dist = np.full(lab.shape, 1.0, np.float32); dist[near] = tree.query(pos[near])[0]
lashW = np.exp(-(dist/0.0011)**2)*(0.55+0.45*(Y>EYE[1]+0.001))
lidW = np.exp(-(dist/0.006)**2)*head
# areola / nipple
dn = np.sqrt((AX-NIP[0])**2+(Y-NIP[1])**2+(Z-NIP[2])**2)
areW = sstep(0.020,0.011,dn+0.0015*n_fine)*body; nipW = sstep(0.0068,0.0040,dn)*body
# flush
cheek = blob((0.045,0.602,0.120),0.021); nose = blob(NOSE,0.013,ax=0); chin=blob((0,0.541,0.142),0.014,ax=0)
ear = head*sstep(0.064,0.074,AX)*sstep(0.66,0.645,Y)*sstep(0.585,0.60,Y)
wrist = np.array([0.421,0.112,0.172]); ankle=np.array([0.172,-0.72,0.018])
dh = np.sqrt((AX-wrist[0])**2+(Y-wrist[1])**2+(Z-wrist[2])**2)
da = np.sqrt((AX-ankle[0])**2+(Y-ankle[1])**2+(Z-ankle[2])**2)
fingers = hands*sstep(0.075,0.12,dh); toes = feet*sstep(0.12,0.17,da)
knees = blob((0.118,-0.355,0.115),0.035); elbows=blob((0.30,0.215,0.005),0.03)
flush = (0.55*cheek + 0.45*nose + 0.25*chin + 0.6*ear + 0.35*fingers + 0.35*toes + 0.25*knees + 0.2*elbows)
flush = np.clip(flush*(1+0.35*n_flush),0,1)*skin
palm_sole = (hands|feet)*0.0  # refined later if needed

# ---------- base colour (linear) ----------
BASE = col((232,190,166)); DEEP = col((214,165,140)); WARM = col((236,186,158)); ROSE=col((226,150,140))
base = np.broadcast_to(BASE,(R,R,3)).astype(np.float32).copy()
base = mix(base, DEEP, 0.30*np.clip(n_tone*1.6+0.35,0,1))
base = mix(base, WARM, 0.35*np.clip(n_mott*1.8+0.3,0,1))
base *= (1+0.035*n_fine)[...,None]
base = mix(base, ROSE, 0.75*flush)
# faint freckles over nose and cheekbones (beauty mark-up, not medical realism)
frzone = (blob((0.025,0.605,0.150),0.028)+0.4*blob((0.12,0.43,0.05),0.06))*skin*front_face.astype(float)+0.4*blob((0.12,0.43,0.05),0.06)*body
fr = sstep(0.32,0.12,fr_f1)*(fr_id>0.62)*frzone

# areola, nipple
base = mix(base, col((204,140,126)), 0.80*areW*(0.85+0.3*n_mott)); base = mix(base, col((186,116,108)), 0.65*areW*sstep(0.016,0.007,dn)); base = mix(base, col((178,106,100)), 0.7*nipW)
# navel: vertical slit under a soft upper hood (pigment only, no baked shading)
NAV = (0.0, 0.1035, 0.158)
navzone = body & (np.abs(X)<0.02) & (np.abs(Y-NAV[1])<0.025) & (Z>0.13)
def navel_h(x, y):
    ex = x/0.0026; ey = (y-NAV[1]+0.0005)/0.0075
    slit = -0.0014*np.exp(-(ex**2+ey**2)**1.2)
    hood = 0.00050*np.exp(-((x/0.0058)**2+((y-NAV[1]-0.0060)/0.0028)**2))
    rim = -0.00025*np.exp(-((np.sqrt((x/0.0062)**2+((y-NAV[1])/0.0085)**2)-1.0)/0.35)**2)
    return slit+hood+rim
nx_ = X/0.0021; ny_ = (Y-NAV[1]+0.0005)/0.0068
navIn = np.exp(-(nx_**2+ny_**2)**1.5)*navzone
navRim = np.exp(-((np.sqrt((X/0.0062)**2+((Y-NAV[1])/0.0100)**2)-0.9)/0.45)**2)*navzone
navHood = np.exp(-((X/0.0050)**2+((Y-NAV[1]-0.0045)/0.0020)**2))*navzone
base = mix(base, col((214,160,140)), 0.45*navRim)
base = mix(base, col((186,128,114)), 0.50*navHood)
base = mix(base, col((142,98,88)), 0.85*navIn)
# lips with soft gradient (fuller centre)
lipcol = mix(np.broadcast_to(col((204,122,120)),(R,R,3)), col((190,104,106)), sstep(0.0,0.004,-dy)*0.5)
base = mix(base, lipcol, 0.88*lipW)
# brows: strand texture
browA = browW
base = mix(base, col((78,55,42)), 0.88*np.clip(browA*1.25,0,1))
# lash line and soft upper-lid tint
base = mix(base, col((196,140,124)), 0.32*lidW*sstep(EYE[1]-0.002,EYE[1]+0.004,Y))
base = mix(base, col((92,62,58)), 0.75*lashW)
# palms/soles a touch lighter and pinker
base = mix(base, col((238,196,178)), 0.0)

# nails: dorsal side of finger and toe tips
from scipy.spatial import cKDTree as _KD
def tipzone(mask, ref, dorsal_fn, r=0.015, depth=0.0105):
    pts = pos[mask & (cov>0)][::7]; dd = np.linalg.norm(np.abs(pts)*[1,1,1]-ref*[1,1,1],axis=1) if False else None
    P = pos[mask].astype(np.float64); Q = P.copy(); Q[:,0]=np.abs(Q[:,0])
    dref = np.linalg.norm(Q-ref,axis=1)
    sub = np.arange(0,len(Q),60); tr=_KD(Q[sub]); 
    # local maximum of distance-from-reference within radius r
    nb = tr.query_ball_point(Q[sub], r)
    lm = np.array([dref[sub][n].max() for n in nb])
    _, nn = tr.query(Q); tip = dref > lm[nn]-depth
    nv = nrm[mask]; nv2 = nv.copy(); nv2[:,0]*=np.sign(P[:,0])
    w = np.zeros(mask.shape,np.float32); w[mask] = tip*np.clip((dorsal_fn(nv2)-0.35)/0.3,0,1)
    return ndimage.gaussian_filter(w,1.0)
nailH = tipzone(hands & (dh>0.06), wrist, lambda n: n[:,0])
nailF = tipzone(feet & (da>0.10), ankle, lambda n: n[:,1], r=0.013, depth=0.008)
nails = np.clip(nailH+nailF,0,1)
base = mix(base, col((236,182,172)), 0.75*nails)
# non-skin parts
base[mouth] = srgb2lin((168,74,78)); base[tongue] = srgb2lin((205,112,114))
base[eyeC] = srgb2lin((214,142,140))
# eyes: sclera + iris on the front cap, sclera on the back cap
sclera = srgb2lin((240,236,230))
yy_, xx_ = np.mgrid[0:R,0:R].astype(np.float32)+0.5
eye = np.broadcast_to(sclera,(R,R,3)).astype(np.float32).copy()
for (cx,cy,rad) in [((3113+3165)/2*R/4096,(176+228)/2*R/4096,26*R/4096),((3280+3331)/2*R/4096,(176+228)/2*R/4096,25.5*R/4096)]:
    win = (np.abs(xx_-cx)<rad+4)&(np.abs(yy_-cy)<rad+4)
    rr = np.hypot(xx_[win]-cx, yy_[win]-cy)/rad; aa = np.arctan2(yy_[win]-cy, xx_[win]-cx)
    streak = 0.5+0.5*np.sin(aa*29+np.sin(aa*5)*2)*np.cos(aa*11+rr*7)
    ir = np.clip((rr-0.05)/0.25,0,1)
    c_in = srgb2lin((128,120,84)); c_mid=srgb2lin((92,132,150)); c_out=srgb2lin((54,84,108))
    a1 = sstep(0.05,0.35,ir); a2 = sstep(0.55,1.0,ir)
    ic = c_in[None]*(1-a1)[:,None]+c_mid[None]*(a1*(1-a2))[:,None]+c_out[None]*a2[:,None]
    ic *= (0.82+0.32*streak)[:,None]
    e = eye[win]
    w_ir = sstep(0.325,0.275,rr)[:,None]; w_pu = sstep(0.095,0.045,rr)[:,None]; w_lim = (sstep(0.23,0.295,rr)*sstep(0.35,0.295,rr))[:,None]
    e = e*(1-w_ir)+ic*w_ir; e = e*(1-w_lim*0.65)+srgb2lin((34,44,52))[None]*w_lim*0.65; e = e*(1-w_pu)+srgb2lin((10,9,9))[None]*w_pu
    eye[win]=e
base[eyeF] = eye[eyeF]; base[eyeB] = sclera

# ---------- roughness ----------
rough = np.full((R,R), 0.56, np.float32)
tz = blob((0,0.655,0.14),0.03,ax=0)+nose*0.8
rough -= 0.10*np.clip(tz,0,1)*skin
rough += 0.04*n_mott
rough = rough*(1-lipW)+0.45*lipW
rough = rough*(1-areW*0.3)+0.5*areW*0.3
rough = rough*(1-navIn*0.5)+0.40*navIn*0.5
rough[mouth]=0.30; rough[tongue]=0.32; rough[eyeC]=0.22; rough[eyeF]=0.05; rough[eyeB]=0.08
rough = rough*(1-nails)+0.28*nails
rough = np.clip(rough + 0.03*n_fine,0.03,1)



# ---------- normal ----------
softW = np.clip(lipW + browW*0 + (eyeF|eyeB|eyeC|mouth|tongue),0,1)
g = np.zeros((R,R,3),np.float32); heightfield(pos, nrm, faceW.astype(np.float32), lipW.astype(np.float32), softW.astype(np.float32), g, PERM, GRAD)
nonskin = (eyeF|eyeB|eyeC|mouth)
_e = 5e-5; _h0 = navel_h(X, Y)
_gx = (navel_h(X+_e, Y)-_h0)/_e; _gy = (navel_h(X, Y+_e)-_h0)/_e
_gn = np.stack([_gx, _gy, np.zeros_like(_gx)],-1)*navzone[...,None]
_gn -= nrm*(_gn*nrm).sum(-1,keepdims=True)
g += _gn.astype(np.float32)
g[nonskin] = 0
g[tongue] *= 0.5
npert = nrm - g*2.2
npert /= np.linalg.norm(npert,axis=-1,keepdims=True)
bit = np.cross(nrm, tan)
nt = np.stack([(npert*tan).sum(-1), (npert*bit).sum(-1), (npert*nrm).sum(-1)],-1)
nt /= np.linalg.norm(nt,axis=-1,keepdims=True)
ndx = np.stack([nt[...,0], -nt[...,1], nt[...,2]],-1)  # DirectX: green = -Y
bad = ~np.isfinite(ndx).all(-1); ndx[bad] = (0,0,1); print('nan normals', bad.sum())

# ---------- write ----------
def save(a, path, mode):
    Image.fromarray(a, mode).save(path, optimize=False, compress_level=6)
print('nan base', (~np.isfinite(base)).any(-1).sum()); base=np.nan_to_num(base, nan=0.5)
save((lin2srgb(base)*255+0.5).astype(np.uint8), OUT+'_BaseColor.png', 'RGB')
save(((ndx*0.5+0.5)*255+0.5).clip(0,255).astype(np.uint8), OUT+'_Normal_DX.png', 'RGB')
save((rough*255+0.5).astype(np.uint8), OUT+'_Roughness.png', 'L')
print('done')
