# Measure the skin tone of a MetaHuman head at its neck border, for gen.py's TONE_RGB.
# Usage: python3 tone_from_head.py HEAD.obj HEAD_BaseColor.png [band_m=0.02]
# HEAD.obj: the head mesh with UVs, in metres or centimetres (exported from Blender, e.g.
# after DCC Export -> FBX -> Blender). Prints "r,g,b" (sRGB) on the last line.
import sys, numpy as np
from PIL import Image
Image.MAX_IMAGE_PIXELS = None

def load_obj(path):
    V, T, F, FT = [], [], [], []
    for line in open(path, encoding='utf-8', errors='ignore'):
        p = line.split()
        if not p: continue
        if p[0] == 'v': V.append([float(x) for x in p[1:4]])
        elif p[0] == 'vt': T.append([float(x) for x in p[1:3]])
        elif p[0] == 'f':
            idx = [q.split('/') for q in p[1:]]
            vi = [int(q[0]) for q in idx]; ti = [int(q[1]) if len(q) > 1 and q[1] else 0 for q in idx]
            for k in range(1, len(vi)-1):          # fan-triangulate polygons
                F.append([vi[0], vi[k], vi[k+1]]); FT.append([ti[0], ti[k], ti[k+1]])
    V, T, F, FT = np.array(V), np.array(T), np.array(F), np.array(FT)
    F = np.where(F > 0, F-1, F+len(V)); FT = np.where(FT > 0, FT-1, FT+len(T))
    return V, T, F, FT

def neck_loop(V, F):
    key = np.unique(np.round(V, 6), axis=0, return_inverse=True)[1].ravel()   # weld UV-split vertices
    W = key[F]
    e = np.sort(np.concatenate([W[:, [0, 1]], W[:, [1, 2]], W[:, [2, 0]]]), 1)
    u, c = np.unique(e, axis=0, return_counts=True)
    border = u[c == 1]
    if not len(border): raise SystemExit('the head mesh has no open border')
    # group border edges into loops, keep the widest one (the neck opening)
    adj = {}
    for a, b in border: adj.setdefault(a, []).append(b); adj.setdefault(b, []).append(a)
    seen, best = set(), None
    Vw = np.zeros((key.max()+1, 3)); Vw[key] = V
    for s in adj:
        if s in seen: continue
        stack, comp = [s], []
        while stack:
            x = stack.pop()
            if x in seen: continue
            seen.add(x); comp.append(x); stack.extend(adj[x])
        P = Vw[comp]; score = np.linalg.norm(P-P.mean(0), axis=1).mean()*len(comp)**.5
        if best is None or score > best[0]: best = (score, P)
    return best[1], key

def main():
    obj, png = sys.argv[1], sys.argv[2]; band = float(sys.argv[3]) if len(sys.argv) > 3 else 0.02
    V, T, F, FT = load_obj(obj)
    if np.ptp(V, 0).max() > 10: V = V*0.01                 # centimetres -> metres
    loop, _ = neck_loop(V, F)
    from scipy.spatial import cKDTree
    d = cKDTree(loop).query(V)[0]
    faces = np.flatnonzero((d[F] < band).all(1))
    rng = np.random.default_rng(0)
    w = rng.dirichlet([1, 1, 1], size=(len(faces), 6))
    uv = (T[FT[faces]][:, None, :, :]*w[..., None]).sum(2).reshape(-1, 2)
    img = np.asarray(Image.open(png).convert('RGB')).astype(np.float64)/255
    H, W = img.shape[:2]
    x = np.clip((uv[:, 0] % 1)*W, 0, W-1).astype(int); y = np.clip((1-(uv[:, 1] % 1))*H, 0, H-1).astype(int)
    c = img[y, x]; lin = np.where(c <= 0.04045, c/12.92, ((c+0.055)/1.055)**2.4)
    m = np.median(lin, 0); s = np.where(m <= 0.0031308, m*12.92, 1.055*m**(1/2.4)-0.055)*255
    print(f'border vertices {len(loop)}, faces in {band*100:.0f} cm band {len(faces)}, samples {len(c)}')
    print(','.join(str(int(round(v))) for v in s))

if __name__ == '__main__':
    main()
