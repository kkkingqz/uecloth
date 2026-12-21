"""Read-only queries for the next experiments. No movement or cloth solver."""
import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra


def norm(x):
    return np.linalg.norm(x, axis=-1)


def release(depth, width):
    t = np.clip(depth/width, 0, 1)
    return (depth < 0), (t*t*(3-2*t)).astype('<f4')


def strain(g, xyz):
    """Ratios over 1 mm of each material direction. Input xyz in mm."""
    if xyz.shape != (len(g['mass']),3) or not np.isfinite(xyz).all():
        raise ValueError('invalid sewn garment positions')
    y = xyz[g['f']]
    return norm(g['direction_coeff'] @ (y[:,1:]-y[:,:1]))


def limits(g, info, *, working=False):
    """No hard maximum is inferred from the catalogue's light-load elongation."""
    if working:
        return g['work_ratio']
    spec = info.get('hard_max_ratio')
    if spec is None:
        raise ValueError('unknown hard limit')
    result = np.empty_like(g['work_ratio'])
    for panel,p in info['pattern']['pieces'].items():
        fields = spec[p['fabric']]
        mask = g['panel'][g['face_uv'][:,0]]==panel
        result[mask] = [fields[k] for k in ('warp','weft','bias','bias')]
    if not np.isfinite(result).all() or result.min() < 1:
        raise ValueError('invalid maximum ratio')
    return result


def refine_contact(g, rule, gap_mm=None):
    """Legacy eligibility window, optionally narrowed by proximity on the sewn graph."""
    h = g['height_mm']
    depth = np.full(len(h), -np.inf)
    for a, b in rule.get('release_mm', []):
        depth = np.maximum(depth, h-a if b is None else np.minimum(h-a,b-h))
    if gap_mm is not None:
        if gap_mm.shape != h.shape or not np.isfinite(gap_mm).all() or gap_mm.min() < 0:
            raise ValueError('invalid distance field')
        mm = g['rest']*1000
        graph = csr_matrix((mm,g['edges'].T),shape=(len(h),len(h)))
        path = dijkstra(graph,directed=False,indices=np.flatnonzero(gap_mm<=5),min_only=True)
        depth = np.minimum(depth, path-.5*np.median(mm))
    return release(depth,rule.get('blend_mm',1))
