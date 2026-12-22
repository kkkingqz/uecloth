# Procedural skin texture for Anny (MakeHuman UV), any resolution (tested 4096 and 8192).
# Every pattern is evaluated on the surface position baked into UV space (bake2.py), so colour
# and relief stay continuous across UV seams. Processed in horizontal strips to bound memory.
import sys, os, json, glob, numpy as np, numba
from numba import prange
from scipy import ndimage
from scipy.spatial import cKDTree
from PIL import Image
from noise import perlin, fbm, worley, PERM, GRAD
import glb
import underwear
if 'TRP_SKIN_SEED' in os.environ:
    rng = np.random.RandomState(int(os.environ['TRP_SKIN_SEED']))
    PERM = np.tile(rng.permutation(256), 2).astype(np.int64)
Image.MAX_IMAGE_PIXELS = None
KIT = os.environ.get('KIT', 'TRP-Body-UV-v1')
OUT = sys.argv[1]; BAKE = sys.argv[2]; FIG = KIT+'/Meshes/Anny_S.glb'
cov_all = np.load(BAKE+'/cov.npy', mmap_mode='r'); R = cov_all.shape[0]; SC = R/4096
pos_all = np.load(BAKE+'/pos.npy', mmap_mode='r'); tid_all = np.load(BAKE+'/tid.npy', mmap_mode='r')
NSTRIP = 1024
# Body-only mode for a separate MetaHuman head: no face, a neck band that fades into the head's tone.
BODY_ONLY = os.environ.get('BODY_ONLY','0') == '1'
NECK_FULL = float(os.environ.get('NECK_FULL', '0.04'))   # m from Anny's head/torso seam: full head tone
NECK_FADE = float(os.environ.get('NECK_FADE', '0.09'))   # m: band ends, body texture as before
TONE_RGB = os.environ.get('TONE_RGB')                     # sRGB of the head skin at its neck border, e.g. "225,182,160"
NECK_REF = (231,187,163)                                  # average sRGB of this body texture near the neck
nor_files = sorted(glob.glob(BAKE+'/nor_*.npy'))
def load_nor(a, b):
    out = []
    for r0 in range((a//NSTRIP)*NSTRIP, b, NSTRIP):
        blk = np.load(BAKE+'/nor_%05d.npy'%r0, mmap_mode='r')
        out.append(blk[max(a-r0,0):min(b-r0,NSTRIP)])
    return np.ascontiguousarray(np.concatenate(out,0))

parts = [p['part'] for p in json.load(open(KIT+'/UV/Parts.json'))]
L = {p:i for i,p in enumerate(parts)}
mesh = glb.load(FIG); MV, MF, MN = mesh['V'], mesh['F'], mesh['N']

# ---------- global: triangle -> part ----------
Pimg = np.asarray(Image.open(KIT+'/UV/Parts.png').convert('RGB').resize((R,R), Image.NEAREST))
cnt = np.zeros((len(MF), len(parts)), np.int64)
cols = [tuple(int(p['color'][k:k+2],16) for k in (1,3,5)) for p in json.load(open(KIT+'/UV/Parts.json'))]
for r0 in range(0, R, 256):
    pi = Pimg[r0:r0+256]; lab0 = np.full(pi.shape[:2], -1, np.int16)
    for i,c in enumerate(cols): lab0[(pi==c).all(2)] = i
    ok = (np.asarray(cov_all[r0:r0+256])>0)&(lab0>=0); t = np.asarray(tid_all[r0:r0+256])
    np.add.at(cnt, (t[ok], lab0[ok]), 1)
tri_part = cnt.argmax(1)
del Pimg, pi, lab0, ok, cnt, t

# ---------- landmarks (Anny S, metres) ----------
EYE = (0.029, 0.6275, 0.129); MOUTH_Y = 0.5658; MOUTH_W = 0.0215; NOSE = (0.0, 0.5937, 0.1635)
NIP = (0.0915, 0.2606, 0.1906); NAV = (0.0, 0.1035, 0.158)
wrist = np.array([0.421,0.112,0.172]); ankle = np.array([0.172,-0.72,0.018])

# ---------- global: nail weights per mesh vertex ----------
vpart = np.full(len(MV), -1);
for k in range(3): vpart[MF[:,k]] = tri_part
def vert_tips(partnames, ref, dorsal_axis, dmin, r, depth):
    m = np.isin(vpart, [L[p] for p in partnames])
    Q = MV.copy(); Q[:,0] = np.abs(Q[:,0]); dref = np.linalg.norm(Q-ref,axis=1)
    m &= dref > dmin
    idx = np.nonzero(m)[0]; tr = cKDTree(Q[idx])
    lm = np.array([dref[idx][n].max() for n in tr.query_ball_point(Q[idx], r)])
    n2 = MN[idx].copy(); n2[:,0] *= np.sign(MV[idx,0])
    w = np.zeros(len(MV)); w[idx] = (dref[idx] > lm-depth)*np.clip((n2[:,dorsal_axis]-0.35)/0.3,0,1)
    return w
nailV = np.clip(vert_tips(['hand_L','hand_R'], wrist, 0, 0.06, 0.015, 0.0105) +
                vert_tips(['foot_L','foot_R'], ankle, 1, 0.10, 0.013, 0.008), 0, 1)

# ---------- global: eye-cavity points for lash line ----------
ec_tris = MF[np.isin(tri_part, [L['eye_cavity_L'], L['eye_cavity_R']])]
A,B,C = MV[ec_tris[:,0]], MV[ec_tris[:,1]], MV[ec_tris[:,2]]
samp = [A, (A+B)/2, (B+C)/2, (A+C)/2, (A+B+C)/3]
ec_tree = cKDTree(np.concatenate(samp,0))

# ---------- global: Anny head/torso seam (for the neck band) ----------
def _key(P): return [tuple(x) for x in np.round(P*1e6).astype(np.int64)]
_hv = set(_key(MV[np.unique(MF[tri_part==L['head']])])); _tv = set(_key(MV[np.unique(MF[tri_part==L['torso_and_limbs']])]))
seam_pts = np.array(sorted(_hv & _tv))/1e6
seam_pts = seam_pts[(np.abs(seam_pts[:,0])<0.07)&(seam_pts[:,1]>0.50)]
seam_tree = cKDTree(seam_pts)

# ---------- numba kernels ----------
@numba.njit(parallel=True, cache=True)
def fields(pos, out, P, G):
    H,W = pos.shape[:2]
    for y in prange(H):
        for x in range(W):
            px,py,pz = pos[y,x,0],pos[y,x,1],pos[y,x,2]
            out[y,x,0] = fbm(px*9.0, py*9.0, pz*9.0, 4, P, G)          # ~11 cm tone
            out[y,x,1] = fbm(px*38.0+5, py*38.0, pz*38.0, 4, P, G)    # ~2.6 cm mottling
            out[y,x,2] = fbm(px*140.0+9, py*140.0, pz*140.0, 3, P, G) # ~7 mm
            out[y,x,3] = fbm(px*650.0+2, py*650.0, pz*650.0, 3, P, G) # ~1.5 mm pigment grain
            out[y,x,4] = fbm(px*260.0+19, py*260.0, pz*260.0, 3, P, G)# ~4 mm capillary blush
            out[y,x,5] = fbm(px*22.0+31, py*22.0, pz*22.0, 3, P, G)   # flush variation

@numba.njit(parallel=True, cache=True)
def heightfield(pos, nrm, faceW, lipW, softW, out, P, G):
    H,W = pos.shape[:2]; eps = 5e-5
    for y in prange(H):
        for x in range(W):
            nx,ny,nz = nrm[y,x,0],nrm[y,x,1],nrm[y,x,2]
            fw=faceW[y,x]; lw=lipW[y,x]; sw=softW[y,x]
            cell = 1.0/(0.00115*(1-fw)+0.00072*fw)   # pore spacing
            cellF = 1.0/(0.0017*(1-fw)+0.0012*fw)    # furrow network
            hs = np.zeros(4); pore0 = 0.0
            for k in range(4):
                px,py,pz = pos[y,x,0],pos[y,x,1],pos[y,x,2]
                if k==1: px+=eps
                elif k==2: py+=eps
                elif k==3: pz+=eps
                f1,f2,idv = worley(px*cell, py*cell, pz*cell, P)
                pr = 0.30 + 0.14*(idv/255.0)
                pore = -max(0.0, 1.0-f1/pr)**1.6 * (0.45+0.55*(idv/255.0))
                c1,c2,cid = worley(px*cellF+3.1, py*cellF+1.7, pz*cellF, P)
                furrow = -np.exp(-(c2-c1)/0.06)
                c3,c4,cid2 = worley(px*cellF*2.3+8.3, py*cellF*2.3, pz*cellF*2.3+2.2, P)
                fine = -np.exp(-(c4-c3)/0.05)
                grain = perlin(px*2600.0, py*2600.0, pz*2600.0, P, G)
                broad = fbm(px*90.0, py*90.0, pz*90.0, 3, P, G)
                lip = perlin(px*900.0, py*60.0, pz*120.0, P, G) + 0.4*perlin(px*2200.0, py*150.0, pz*300.0, P, G)
                hgt = (pore*0.030*(0.65+0.35*fw) + furrow*0.013 + fine*0.006 + grain*0.004)*(1.0-sw*0.6)*(1.0-lw) \
                      + broad*0.040 + lip*0.030*lw
                hs[k] = hgt*1e-3
                if k==0: pore0 = pore
            gx=(hs[1]-hs[0])/eps; gy=(hs[2]-hs[0])/eps; gz=(hs[3]-hs[0])/eps
            gn = gx*nx+gy*ny+gz*nz
            out[y,x,0]=gx-gn*nx; out[y,x,1]=gy-gn*ny; out[y,x,2]=gz-gn*nz; out[y,x,3]=pore0

@numba.njit(parallel=True, cache=True)
def strokes(a, b, P, G, out):
    for i in prange(a.shape[0]):
        out[i] = perlin(b[i]*5200.0, a[i]*420.0, 3.3, P, G) + 0.5*perlin(b[i]*9000.0+11, a[i]*700.0, 7.1, P, G) \
                 + 0.35*perlin(b[i]*15000.0+5, a[i]*1100.0, 1.7, P, G)

def srgb2lin(c): c=np.asarray(c,float)/255.0; return np.where(c<=0.04045,c/12.92,((c+0.055)/1.055)**2.4)
def lin2srgb(c): c=np.clip(c,0,1); return np.where(c<=0.0031308,c*12.92,1.055*c**(1/2.4)-0.055)
def col(rgb): return srgb2lin(rgb).astype(np.float32)[None,None,:]
def sstep(e0,e1,x):
    t=np.clip((x-e0)/(e1-e0),0,1); return t*t*(3-2*t)
def mix(a, b, w):
    w = np.clip(w,0,1).astype(np.float32)[...,None]; return (a*(1-w)+b*w).astype(np.float32)

def navel_h(x, y):
    ex = x/0.0026; ey = (y-NAV[1]+0.0005)/0.0075
    slit = -0.0014*np.exp(-(ex**2+ey**2)**1.2)
    hood = 0.00050*np.exp(-((x/0.0058)**2+((y-NAV[1]-0.0060)/0.0028)**2))
    rim = -0.00025*np.exp(-((np.sqrt((x/0.0062)**2+((y-NAV[1])/0.0085)**2)-1.0)/0.35)**2)
    return slit+hood+rim

out_base = np.zeros((R,R,3),np.uint8); out_n = np.zeros((R,R,3),np.uint8); out_r = np.zeros((R,R),np.uint8)
MARGIN = int(24*SC)

def process(r0, r1):
    a = max(0, r0-MARGIN); b = min(R, r1+MARGIN)
    pos = np.ascontiguousarray(pos_all[a:b]).astype(np.float32); cov = np.asarray(cov_all[a:b]); tid = np.asarray(tid_all[a:b])
    nt6 = load_nor(a, b); nrm = np.ascontiguousarray(nt6[...,:3]); tan = np.ascontiguousarray(nt6[...,3:]); del nt6
    H, W = pos.shape[:2]
    X,Y,Z = pos[...,0], pos[...,1], pos[...,2]; AX = np.abs(X)
    lab = tri_part[tid]
    def is_(*names):
        m = np.zeros(lab.shape, bool)
        for n in names: m |= lab==L[n]
        return m
    def blob(c, r, ax=None):
        c=np.array(c,np.float32); dx=AX-abs(c[0]) if ax is None else X-c[0]
        return np.exp(-(dx**2+(Y-c[1])**2+(Z-c[2])**2)/r**2).astype(np.float32)
    head = is_('head'); body = is_('torso_and_limbs'); hands = is_('hand_L','hand_R'); feet = is_('foot_L','foot_R')
    eyeF = is_('eye_front_L','eye_front_R'); eyeB = is_('eye_back_L','eye_back_R')
    eyeC = is_('eye_cavity_L','eye_cavity_R'); mouth = is_('mouth_cavity'); tongue = is_('tongue')
    skin = head|body|hands|feet
    front_face = head & (nrm[...,2] > 0.15)
    F = np.zeros((H,W,6),np.float32); fields(pos, F, PERM, GRAD)
    n_tone, n_mott, n_fine, n_grain, n_cap, n_flush = [np.ascontiguousarray(F[...,i]) for i in range(6)]; del F

    faceW = blob((0,0.600,0.135),0.05,ax=0)*front_face
    # lips
    u = X/MOUTH_W; dy = Y-MOUTH_Y
    bow = 1-0.22*np.exp(-(u/0.16)**2)+0.10*np.exp(-((np.abs(u)-0.28)/0.14)**2)
    hu = 0.0074*np.clip(1-u**2,0,1)**0.55*bow
    hl = 0.0080*np.clip(1-(u/1.02)**2,0,1)**0.75
    inside_u = sstep(-0.0005,0.0004,hu-dy)*sstep(-0.0003,0.0003,dy)
    inside_l = sstep(-0.0006,0.0005,hl+dy)*sstep(-0.0003,0.0003,-dy)
    lipW = np.clip(inside_u+inside_l,0,1)*head*(Z>0.125)*(np.abs(u)<1.05)
    lipW = ndimage.gaussian_filter(lipW.astype(np.float32), 0.8*SC)
    # brows
    t = (AX-0.0095)/0.046
    bc = 0.6400 + 0.0108*np.sin(np.clip(t,0,1)*np.pi*0.80) - 0.005*np.clip(t-0.70,0,1)
    th = 0.0058*np.clip(1-t,0,1)**0.8+0.0016
    inb = (t>-0.05)&(t<1.08)&head&(nrm[...,2]>0.2)&(Z>0.11)&(np.abs(Y-bc)<0.008)
    browW = np.zeros((H,W),np.float32)
    yy,xx = np.nonzero(inb)
    if len(yy):
        tt=t[yy,xx]; vv=(Y[yy,xx]-bc[yy,xx])
        shape = sstep(th[yy,xx]*0.55+0.0012, th[yy,xx]*0.55-0.0008, np.abs(vv-0.0006*(1-tt)))
        shape *= sstep(-0.04,0.10,tt)*sstep(1.06,0.90,tt)
        phi = np.radians(75-60*sstep(0.0,0.35,tt)); dxl = AX[yy,xx]
        along = np.cos(phi)*dxl + np.sin(phi)*Y[yy,xx]; across = -np.sin(phi)*dxl + np.cos(phi)*Y[yy,xx]
        st = np.zeros(len(yy)); strokes(along.astype(np.float64), across.astype(np.float64), PERM, GRAD, st)
        browW[yy,xx] = shape*(0.30+0.70*np.clip(0.35+1.6*st,0,1))
        browW = ndimage.gaussian_filter(browW, 0.6*SC)
    # lash line, lid
    near = head & (np.abs(AX-EYE[0])<0.03) & (np.abs(Y-EYE[1])<0.025) & (Z>0.10)
    dist = np.full((H,W), 1.0, np.float32)
    if near.any(): dist[near] = ec_tree.query(pos[near])[0]
    lashW = np.exp(-(dist/0.0011)**2)*(0.55+0.45*(Y>EYE[1]+0.001))
    lidW = np.exp(-(dist/0.006)**2)*head
    if BODY_ONLY:
        lipW[:] = 0; browW[:] = 0; lashW = np.zeros_like(lashW); lidW = np.zeros_like(lidW)
        faceparts = head|eyeF|eyeB|eyeC|mouth|tongue
        head = head|eyeF|eyeB|eyeC|mouth|tongue
        eyeF = eyeB = eyeC = mouth = tongue = np.zeros_like(head)
        skin = head|body|hands|feet
    # areola, nipple
    dn = np.sqrt((AX-NIP[0])**2+(Y-NIP[1])**2+(Z-NIP[2])**2)
    areW = sstep(0.0190,0.0130,dn+0.0012*n_fine)*body; nipW = sstep(0.0068,0.0040,dn)*body
    # flush
    cheek = blob((0.045,0.602,0.120),0.021); nose = blob(NOSE,0.013,ax=0); chin = blob((0,0.541,0.142),0.014,ax=0)
    ear = head*sstep(0.064,0.074,AX)*sstep(0.66,0.645,Y)*sstep(0.585,0.60,Y)
    dh = np.sqrt((AX-wrist[0])**2+(Y-wrist[1])**2+(Z-wrist[2])**2)
    da = np.sqrt((AX-ankle[0])**2+(Y-ankle[1])**2+(Z-ankle[2])**2)
    fingers = hands*sstep(0.075,0.12,dh); toes = feet*sstep(0.12,0.17,da)
    knees = blob((0.118,-0.355,0.115),0.035); elbows = blob((0.30,0.215,0.005),0.03)
    if BODY_ONLY: cheek = cheek*0; nose = nose*0; chin = chin*0; ear = ear*0
    flush = (0.55*cheek + 0.45*nose + 0.25*chin + 0.6*ear + 0.35*fingers + 0.35*toes + 0.25*knees + 0.2*elbows)
    flush = np.clip(flush*(1+0.35*n_flush),0,1)*skin
    # nails: barycentric interpolation of vertex weights
    nails = np.zeros((H,W),np.float32)
    hm = (hands|feet)
    if hm.any():
        tt_ = tid[hm]; tri = MF[tt_]; A,B,C = MV[tri[:,0]], MV[tri[:,1]], MV[tri[:,2]]; p = pos[hm].astype(np.float64)
        e1=B-A; e2=C-A; q=p-A
        d11=(e1*e1).sum(1); d12=(e1*e2).sum(1); d22=(e2*e2).sum(1); q1=(q*e1).sum(1); q2=(q*e2).sum(1)
        den=d11*d22-d12*d12; den[den==0]=1
        v=(d22*q1-d12*q2)/den; w=(d11*q2-d12*q1)/den; uu=1-v-w
        nails[hm] = uu*nailV[tri[:,0]]+v*nailV[tri[:,1]]+w*nailV[tri[:,2]]
        nails = np.clip(ndimage.gaussian_filter(nails, 0.8*SC)*1.15,0,1)
    # relief (also gives pore field for colour)
    softW = np.clip(lipW + (eyeF|eyeB|eyeC|mouth|tongue),0,1).astype(np.float32)
    g4 = np.zeros((H,W,4),np.float32)
    heightfield(pos, nrm, faceW.astype(np.float32), lipW.astype(np.float32), softW, g4, PERM, GRAD)
    g = np.ascontiguousarray(g4[...,:3]); poref = g4[...,3]; del g4

    # ---------- base colour (linear) ----------
    base = np.broadcast_to(col((232,190,166)),(H,W,3)).astype(np.float32).copy()
    base = mix(base, col((214,165,140)), 0.30*np.clip(n_tone*1.6+0.35,0,1))
    base = mix(base, col((236,186,158)), 0.35*np.clip(n_mott*1.8+0.3,0,1))
    base *= (1+0.035*n_fine+0.045*n_grain)[...,None]
    base = mix(base, col((226,150,140)), 0.75*flush)
    base = mix(base, col((222,148,138)), 0.22*np.clip(n_cap*2.2,0,1)*np.clip(cheek+nose+0.4*chin,0,1))  # fine capillary blush
    base *= (1+0.07*poref*skin*(1-lipW))[...,None]          # pores a touch darker
    base = mix(base, col((204,140,126)), 0.80*areW*(0.85+0.3*n_mott)); base = mix(base, col((186,116,108)), 0.65*areW*sstep(0.016,0.007,dn)); base = mix(base, col((178,106,100)), 0.7*nipW)
    base *= (1+0.06*n_grain*areW)[...,None]
    navzone = body & (np.abs(X)<0.02) & (np.abs(Y-NAV[1])<0.025) & (Z>0.13)
    navIn = np.exp(-((X/0.0021)**2+((Y-NAV[1]+0.0005)/0.0068)**2)**1.5)*navzone
    navRim = np.exp(-((np.sqrt((X/0.0062)**2+((Y-NAV[1])/0.0100)**2)-0.9)/0.45)**2)*navzone
    navHood = np.exp(-((X/0.0050)**2+((Y-NAV[1]-0.0045)/0.0020)**2))*navzone
    base = mix(base, col((214,160,140)), 0.45*navRim); base = mix(base, col((186,128,114)), 0.50*navHood); base = mix(base, col((142,98,88)), 0.85*navIn)
    lipcol = mix(np.broadcast_to(col((204,122,120)),(H,W,3)), col((190,104,106)), sstep(0.0,0.004,-dy)*0.5)
    lipcol *= (1+0.05*n_grain)[...,None]
    base = mix(base, lipcol, 0.88*lipW)
    base = mix(base, col((78,55,42)), 0.88*np.clip(browW*1.25,0,1))
    base = mix(base, col((196,140,124)), 0.32*lidW*sstep(EYE[1]-0.002,EYE[1]+0.004,Y))
    base = mix(base, col((92,62,58)), 0.75*lashW)
    base = mix(base, col((236,182,172)), 0.75*nails)
    base = mix(base, col((248,222,212)), 0.5*nails*sstep(0.6,0.95,nails)*0)  # (free edge kept off)
    base[mouth] = srgb2lin((168,74,78))*(1+0.05*n_grain[mouth])[:,None]; base[tongue] = srgb2lin((205,112,114))*(1+0.08*n_grain[tongue])[:,None]
    base[eyeC] = srgb2lin((214,142,140))
    if BODY_ONLY:
        ref = srgb2lin(NECK_REF).astype(np.float32)
        tgt = srgb2lin([float(c) for c in TONE_RGB.split(',')]).astype(np.float32) if TONE_RGB else ref
        if TONE_RGB:   # move the whole skin towards the head tone, keeping its variation
            gain = (tgt/ref)[None,None,:]
            base = np.where(skin[...,None], base*gain, base).astype(np.float32)
        dseam = seam_tree.query(pos.reshape(-1,3).astype(np.float64))[0].reshape(H,W)
        neckW = np.where(head, 1.0, sstep(NECK_FADE, NECK_FULL, dseam)*body).astype(np.float32)
        flat = tgt[None,None,:]*(1+0.035*n_fine+0.045*n_grain)[...,None]*(1+0.07*poref*skin)[...,None]
        base = mix(base, flat, 0.9*neckW)
    # eyes
    sclera = srgb2lin((240,236,230)).astype(np.float32)
    eye = np.broadcast_to(sclera,(H,W,3)).astype(np.float32).copy()
    yy_, xx_ = np.mgrid[a:b,0:W].astype(np.float32)+0.5
    for (cx,cy,rad) in [((3113+3165)/2*SC,(176+228)/2*SC,26*SC),((3280+3331)/2*SC,(176+228)/2*SC,25.5*SC)]:
        win = (np.abs(xx_-cx)<rad+4*SC)&(np.abs(yy_-cy)<rad+4*SC)
        if not win.any(): continue
        rr = np.hypot(xx_[win]-cx, yy_[win]-cy)/rad; aa = np.arctan2(yy_[win]-cy, xx_[win]-cx)
        streak = 0.5+0.5*np.sin(aa*29+np.sin(aa*5)*2)*np.cos(aa*11+rr*7)
        streak2 = 0.5+0.5*np.sin(aa*67+rr*13)
        ir = np.clip((rr-0.05)/0.25,0,1)
        c_in = srgb2lin((128,120,84)); c_mid=srgb2lin((92,132,150)); c_out=srgb2lin((54,84,108))
        a1 = sstep(0.05,0.35,ir); a2 = sstep(0.55,1.0,ir)
        ic = c_in[None]*(1-a1)[:,None]+c_mid[None]*(a1*(1-a2))[:,None]+c_out[None]*a2[:,None]
        ic *= (0.80+0.28*streak+0.12*streak2)[:,None]
        e = eye[win]
        w_ir = sstep(0.325,0.275,rr)[:,None]; w_pu = sstep(0.095,0.045,rr)[:,None]; w_lim = (sstep(0.23,0.295,rr)*sstep(0.35,0.295,rr))[:,None]
        e = e*(1-w_ir)+ic*w_ir; e = e*(1-w_lim*0.65)+srgb2lin((34,44,52))[None]*w_lim*0.65; e = e*(1-w_pu)+srgb2lin((10,9,9))[None]*w_pu
        eye[win]=e
    base[eyeF] = eye[eyeF]; base[eyeB] = sclera
    # ---------- roughness ----------
    rough = np.full((H,W), 0.56, np.float32)
    tz = blob((0,0.655,0.14),0.03,ax=0)+nose*0.8
    rough -= 0.10*np.clip(tz,0,1)*skin
    rough += 0.04*n_mott + 0.05*n_grain
    rough -= 0.06*poref*skin                                   # pore cavities hold a bit of sheen
    rough = rough*(1-lipW)+(0.45+0.06*n_grain)*lipW
    rough = rough*(1-areW*0.3)+0.5*areW*0.3
    rough = rough*(1-navIn*0.5)+0.40*navIn*0.5
    rough[mouth]=0.30; rough[tongue]=0.32; rough[eyeC]=0.22; rough[eyeF]=0.05; rough[eyeB]=0.08
    rough = rough*(1-nails)+0.28*nails
    rough = np.clip(rough + 0.03*n_fine,0.03,1)
    # ---------- normal ----------
    nonskin = (eyeF|eyeB|eyeC|mouth)
    _e = 5e-5; _h0 = navel_h(X, Y)
    _gx = (navel_h(X+_e, Y)-_h0)/_e; _gy = (navel_h(X, Y+_e)-_h0)/_e
    _gn = np.stack([_gx, _gy, np.zeros_like(_gx)],-1)*navzone[...,None]
    _gn -= nrm*(_gn*nrm).sum(-1,keepdims=True)
    g += _gn.astype(np.float32)
    g[nonskin] = 0; g[tongue] *= 0.5
    npert = nrm - g*2.6
    npert /= np.linalg.norm(npert,axis=-1,keepdims=True)
    bit = np.cross(nrm, tan)
    ntn = np.stack([(npert*tan).sum(-1), (npert*bit).sum(-1), (npert*nrm).sum(-1)],-1)
    ntn /= np.linalg.norm(ntn,axis=-1,keepdims=True)
    ndx = np.stack([ntn[...,0], -ntn[...,1], ntn[...,2]],-1)
    bad = ~np.isfinite(ndx).all(-1); ndx[bad] = (0,0,1)
    base = np.nan_to_num(base, nan=0.5)
    underwear.paint(pos, body, base, ndx, rough, R)
    s0 = r0-a; s1 = s0+(r1-r0)
    out_base[r0:r1] = (lin2srgb(base[s0:s1])*255+0.5).astype(np.uint8)
    out_n[r0:r1] = ((ndx[s0:s1]*0.5+0.5)*255+0.5).clip(0,255).astype(np.uint8)
    out_r[r0:r1] = (rough[s0:s1]*255+0.5).astype(np.uint8)
    return int(bad.sum())

STEP = int(sys.argv[3]) if len(sys.argv)>3 else 1024
for r0 in range(0, R, STEP):
    nb = process(r0, min(R, r0+STEP)); print('rows', r0, 'nan', nb, flush=True)
for arr, name, mode in [(out_base,'BaseColor','RGB'),(out_n,'Normal_DX','RGB'),(out_r,'Roughness','L')]:
    Image.fromarray(arr, mode).save(OUT+'_%s.png'%name, compress_level=6)
print('done', R, 'body_only' if BODY_ONLY else '')
