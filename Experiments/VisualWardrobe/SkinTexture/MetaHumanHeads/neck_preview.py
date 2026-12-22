# Neck previews for any MetaHuman head: everything above the cut shows the head's face maps (continued up the
# neck from the cut table), with the 4 mm UV blend strip of M_AnnyMira, rendered on Anny S, B and T.
# Above ~3 cm the continued face map is distorted: it stands in for the head, it is not the head.
#   python neck_preview.py MAPS_PREFIX BAKE4096 NECK_CSV FACE_BASECOLOR FACE_NORMAL|- MESHES_DIR OUTDIR
import sys, os, numpy as np, glob
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))   # glb.py
from PIL import Image, ImageDraw
from scipy.spatial import cKDTree
import neckcsv, glb, render
Image.MAX_IMAGE_PIXELS = None
prefix, bake, neck, fbp, fnp, meshes, outd = sys.argv[1:8]
pos = np.load(bake+'/pos.npy', mmap_mode='r'); R = pos.shape[0]
nor = np.concatenate([np.load(f, mmap_mode='r') for f in sorted(glob.glob(bake+'/nor_*.npy'))],0)
fb = np.asarray(Image.open(fbp).convert('RGB')); FS = fb.shape[0]
if fnp in ('-', ''): fn = np.full((FS,FS,3), (128,128,255), np.uint8)      # no face normal map: flat head side
else: fn = np.asarray(Image.open(fnp).convert('RGB').resize((FS,FS), Image.BILINEAR)) if Image.open(fnp).size[0] != FS else np.asarray(Image.open(fnp).convert('RGB'))
B0 = np.asarray(Image.open(prefix+'_BaseColor.png').convert('RGB')); N0 = np.asarray(Image.open(prefix+'_Normal_DX.png').convert('RGB')); G0 = np.asarray(Image.open(prefix+'_Roughness.png').convert('L'))
assert B0.shape[0] == R, 'maps and bake must have the same size'
P_all = np.asarray(pos[...,:]); regm = (P_all[...,1]>0.40)&(np.abs(P_all[...,0])<0.13)
ys0, xs0 = np.nonzero(regm); P0 = P_all[ys0,xs0].astype(np.float64)
views = {'neckF': dict(eye=(0.05,0.52,0.42), target=(0,0.505,0.04), fov=26, W=800, H=700),
         'neckS': dict(eye=(0.40,0.53,0.10), target=(0,0.505,0.03), fov=26, W=800, H=700),
         'neckB': dict(eye=(-0.05,0.53,-0.38), target=(0,0.505,0.0), fov=26, W=800, H=700)}
rows = []
for fig in 'SBT':
    T = neckcsv.load(neck, pos, figs=fig)
    mpath = os.path.join(meshes, 'Anny_%s.glb'%fig)
    if not len(T['w']) or not os.path.exists(mpath): continue
    MMPX = neckcsv.mm_per_uv(T)/FS/1000
    hs = T['w'] >= 0.5; HP = T['P'][hs]; HU = T['head'][hs]; bodyP = T['P'][~hs]
    zc = np.median(bodyP[:,2]); ang = lambda Q: np.arctan2(Q[...,0], Q[...,2]-zc)
    ha = ang(HP); atree = cKDTree(np.c_[np.cos(ha), np.sin(ha)])
    o = np.argsort(ha); du = np.diff(HU[o,0]); da = np.diff(ha[o]); okd = (np.abs(du)<0.2)&(np.abs(da)>1e-4)
    sgn = np.sign(np.median(du[okd]/da[okd]))
    a = ang(P0); _, j = atree.query(np.c_[np.cos(a), np.sin(a)]); db, _ = cKDTree(bodyP).query(P0)
    above = P0[:,1] > HP[j,1]; w = np.where(above, 1.0, np.clip(1-db/0.004, 0, 1)); s = w > 0
    ys, xs, P, a, j, w = ys0[s], xs0[s], P0[s], a[s], j[s], w[s]
    r = np.hypot(P[:,0], P[:,2]-zc)
    mu = HU[j,0] + sgn*(a-ha[j])*r/(MMPX*FS); mv = HU[j,1] - np.maximum(P[:,1]-HP[j,1],0)/(MMPX*FS)
    px = np.clip((mu%1.0)*FS,0,FS-1).astype(int); py = np.clip(mv*FS,0,FS-1).astype(int)
    cf = fb[py,px].astype(np.float32); nf = fn[py,px].astype(np.float32)/127.5-1
    N = nor[ys,xs,:3].astype(np.float64); Tn = nor[ys,xs,3:].astype(np.float64)
    tang = np.c_[(P[:,2]-zc)/r, np.zeros(len(r)), -P[:,0]/r]*sgn
    tang -= N*(tang*N).sum(1,keepdims=True); tang /= np.linalg.norm(tang,axis=1,keepdims=True)
    Bv = np.cross(N, tang); Bv[Bv[:,1]<0] *= -1
    nw = tang*nf[:,0:1] + Bv*(-nf[:,1:2]) + N*nf[:,2:3]          # face map assumed DirectX (UE export)
    bit = np.cross(N, Tn); nt = np.c_[(nw*Tn).sum(1), (nw*bit).sum(1), (nw*N).sum(1)]; nt /= np.linalg.norm(nt,axis=1,keepdims=True)
    ndx = np.c_[nt[:,0], -nt[:,1], nt[:,2]]; ww = w[:,None]
    base = B0.copy(); nrm = N0.copy(); rgh = G0.copy()
    base[ys,xs] = (base[ys,xs]*(1-ww) + cf*ww).astype(np.uint8)
    cur = nrm[ys,xs].astype(np.float32)/127.5-1; mx = cur*(1-ww)+ndx*ww; mx /= np.linalg.norm(mx,axis=1,keepdims=True)
    nrm[ys,xs] = ((mx*0.5+0.5)*255+0.5).clip(0,255).astype(np.uint8); rgh[ys,xs] = (rgh[ys,xs]*(1-w)+0.51*255*w).astype(np.uint8)
    tex = dict(base=base.astype(np.float32), normal=nrm.astype(np.float32), rough=rgh.astype(np.float32))
    mesh = glb.load(mpath)
    from scipy.spatial import cKDTree as KT
    _, vi = KT(mesh['UV']).query(T['anny'][~hs]); d = mesh['V'][vi].mean(0) - np.array([0.0, 0.5143, 0.042])
    ims = []
    for k, v in views.items():
        v = dict(v); v['eye'] = tuple(np.array(v['eye'])+d); v['target'] = tuple(np.array(v['target'])+d)
        ims.append(render.render(mesh, tex, **v).resize((480,420)))
    row = Image.new('RGB',(1440,420)); [row.paste(im,(i*480,0)) for i,im in enumerate(ims)]
    ImageDraw.Draw(row).text((10,10), fig, fill=(0,0,0)); rows.append(row); print('preview', fig, flush=True)
sheet = Image.new('RGB',(1440,420*len(rows))); [sheet.paste(r,(0,i*420)) for i,r in enumerate(rows)]
sheet.save(os.path.join(outd, 'neck_S_B_T.png'))
