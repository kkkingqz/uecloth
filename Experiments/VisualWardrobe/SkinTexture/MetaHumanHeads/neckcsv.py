# Reads the neck-cut tables (Anny UV0 <-> MetaHuman face UV on the blend strip) for any head.
# A table has, per triangle corner: anny_u, anny_v_down, <head>_u, <head>_v_down, <head>_weight
# (<head> is e.g. "mira"; weight 0 = Anny side, 1 = head side). Pass a folder (all Anny_[SBT]_*.csv in it)
# or a comma-separated list of files.
import os, glob, csv, numpy as np

def files(arg):
    if arg is None: return []
    if os.path.isdir(arg): return sorted(glob.glob(os.path.join(arg, 'Anny_[SBT]_*.csv')))
    return [f for f in arg.split(',') if f]

def load(arg, pos, figs=None):
    """pos: baked Anny position image (R,R,3). Returns dict of arrays over all corners of the chosen figures."""
    R = pos.shape[0]; out = {k: [] for k in ('fig','anny','head','w','P')}
    for fn in files(arg):
        fig = os.path.basename(fn).split('_')[1]
        if figs is not None and fig not in figs: continue
        with open(fn, newline='') as stream: rows = list(csv.DictReader(stream))
        if not rows: continue
        keys = rows[0].keys()
        pre = [k[:-7] for k in keys if k.endswith('_weight') and not k.startswith('anny')][0]
        for r in rows:
            au, av = float(r['anny_u']), float(r['anny_v_down'])
            out['fig'].append(fig); out['anny'].append((au, av))
            out['head'].append((float(r[pre+'_u']), float(r[pre+'_v_down']))); out['w'].append(float(r[pre+'_weight']))
            out['P'].append(np.asarray(pos[min(int(av*R),R-1), min(int(au*R),R-1)], np.float64))
    if not out['w']:
        raise ValueError(f'Нет точек стыка в {arg}')
    return {k: np.array(v) for k, v in out.items()}

def mm_per_uv(T):
    """Size of one face-UV unit on the surface at the cut, in mm (from triangle edges of the strip)."""
    P = T['P'].reshape(-1,3,3); H = T['head'].reshape(-1,3,2)
    L3, L2 = [], []
    for i, j in ((0,1),(1,2),(0,2)):
        L3.append(np.linalg.norm(P[:,i]-P[:,j],axis=1)); L2.append(np.linalg.norm(H[:,i]-H[:,j],axis=1))
    L3 = np.concatenate(L3); L2 = np.concatenate(L2)
    ok = (L2 > 1e-4) & (L2 < 0.1) & (L3 > 0)
    return float(np.median(L3[ok]/L2[ok]))*1000
