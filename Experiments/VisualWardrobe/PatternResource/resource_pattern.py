"""V04.1. Prepare a garment in flat millimetres, without a figure or a clip."""
import csv
import json
from pathlib import Path
import sys

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

BAKED = Path(__file__).resolve().parents[2] / 'BakedWardrobe'
sys.path.insert(0, str(BAKED / 'SideFX/PatternShowcase'))
import patterns
from display import refine
from fit_inputs import norm, refine_contact

CODES = tuple(patterns.budget)
ITEMS = BAKED / 'UEPlayback/Wardrobe/items.json'
DIRECTIONS = ('warp', 'weft', 'bias+', 'bias-')


def write(path, rows):
    with path.open('w') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def outline(g, pieces):
    """Recover raw boundary IDs from SF7. Interior points follow the outer loop."""
    result = {}
    uv, tri = g['uv'], g['tri']
    edges = np.sort(np.stack((tri, np.roll(tri, -1, 1)), axis=-1).reshape(-1, 2))
    e, counts = np.unique(edges, axis=0, return_counts=True)
    boundary = {tuple(x) for x in e[counts == 1]}
    for name, piece in pieces.items():
        points = np.flatnonzero(g['panel'] == name)
        loop = np.array([i for i in points if (i, i+1) in boundary])
        ids = np.r_[loop, loop[-1]+1]
        assert np.array_equal(ids, points[:len(ids)]) and (ids[0], ids[-1]) in boundary
        spec = piece['edges']
        starts = [np.argmin(norm(uv[ids]-edge['path'][0][1])) for edge in spec]
        assert starts[0] == 0 and np.all(np.diff(starts) > 0)
        for edge, i, j in zip(spec, starts, starts[1:]+[len(ids)], strict=True):
            path = ids[np.arange(i, j+1) % len(ids)]
            np.testing.assert_allclose(uv[path[:-1]], patterns.sample(edge, j-i), atol=1e-9, rtol=0)
            np.testing.assert_allclose(uv[path[-1]], edge['path'][-1][-1], atol=1e-8, rtol=0)
            for pair in zip(path, path[1:]):
                boundary.remove(tuple(sorted(pair)))
            result[name+'.'+edge['name']] = path
    assert not boundary
    return result


def seams(code, g, size, paths):
    """Each side keeps its own rest metric. A dart may interrupt the raw path."""
    labels, uv = g['labels'], g['uv']
    used = set(size['finishes'])
    records, rows, supports = [], [], {}
    def chain(keys):
        pieces = []
        for key in keys:
            assert key not in used
            used.add(key)
            ids = paths[key]
            pieces.append(np.column_stack((ids[:-1], ids[1:])))
        v = np.concatenate(pieces)
        assert np.array_equal(labels[v[:-1, 1]], labels[v[1:, 0]])
        return v

    for i, s in enumerate(size['seams']):
        a = chain(s['a'])
        b = chain(s['b'])[::-1, ::-1]
        np.testing.assert_array_equal(labels[a], labels[b])
        assert np.all(labels[a[:, 0]] != labels[a[:, 1]])
        if 'shoulder' in s['a'][0]:
            supports[s['a'][0]] = np.unique(labels[a])
        lengths = [norm(uv[x[:, 1]]-uv[x[:, 0]]) for x in (a, b)]
        la, lb = s['length_a_mm'], s['length_b_mm']
        rows.append(dict(code=code, seam=i, kind=s['type'], side_a='+'.join(s['a']),
                         side_b='+'.join(s['b']), segments=len(a), a_mm=la, b_mm=lb,
                         a_mesh_mm=round(sum(lengths[0]), 5), b_mesh_mm=round(sum(lengths[1]), 5),
                         extend_b_to_a_pct=round(100*(la/lb-1), 4),
                         max_side_diff_mm=round(abs(lengths[0]-lengths[1]).max(), 6)))
        records.append(np.column_stack((np.full(len(a), i), a, b)))
    assert used == set(paths)
    for band in ('waistband', 'underband'):
        if band in size['pieces']:
            supports[band] = np.unique(labels[g['panel'] == band])
    assert supports
    return np.concatenate(records).astype('i'), supports, rows


def metric(g, pieces, fabrics):
    t = g['tri'][:, ::-1]
    uv = g['uv'][t]
    panel = g['panel'][t]
    assert (panel == panel[:, :1]).all()
    grain = np.stack([pieces[k]['grain'] for k in panel[:, 0]])
    warp = grain / norm(grain)[:, None]
    weft = warp[:, ::-1]*[1, -1]
    axes = np.stack((warp, weft, (warp+weft)/np.sqrt(2), (warp-weft)/np.sqrt(2)), 1)
    # uv[j]-uv[0] as rows. Each material unit vector is a linear combination.
    base = uv[:, 1:]-uv[:, :1]
    inverse = np.linalg.inv(base)
    weights = axes @ inverse
    np.testing.assert_allclose(weights @ base, axes, atol=1e-11)
    ratios = {}
    for name, piece in pieces.items():
        ref = fabrics[piece['fabric']]['stretch_pct']
        ratios[name] = [1+ref[k]/100 for k in ('warp','weft','bias','bias')]
    working = np.stack([ratios[k] for k in panel[:, 0]])
    side = np.roll(uv, -1, 1)-uv
    lengths = norm(side)
    projections = side @ axes[:, :2].transpose(0, 2, 1)
    np.testing.assert_allclose(norm(projections), lengths)
    return dict(face_uv=t, direction_xy=axes, direction_coeff=weights, work_ratio=working,
                rest_side_mm=lengths, rest_components_mm=projections, area_mm2=abs(np.linalg.det(base))/2)


def zones(g, entry, supports):
    ids = g['labels']
    n = len(g['mass'])
    h = np.full(n, np.inf)
    band = np.isin(g['panel'], ['underband', 'waistband'])
    np.minimum.at(h, ids[~band], g['uv'][~band, 1])
    for tag, y in [('underband', 320.), ('waistband', -20.)]:
        h[ids[g['panel'] == tag]] = y
    assert np.isfinite(h).all()
    held, w = refine_contact({'height_mm': h}, entry)
    seeds = np.unique(np.concatenate(list(supports.values())))
    assert held[seeds].all()
    graph = csr_matrix((g['rest']*1000, g['edges'].T), shape=(n, n))
    distance = dijkstra(graph, directed=False, indices=seeds, min_only=True)
    assert np.isfinite(distance).all()
    return dict(height_mm=h, support_distance_mm=distance, design_hold=held, design_free=w)


def build(code, dest, *, rule=None, target=None):
    source = json.loads((patterns.root/'garments'/f'{code}.json').read_text())
    assert source['id'] == code and source['unit'] == 'mm'
    size = source['sizes']['L']
    pieces = size['pieces']
    materials = json.loads((patterns.root/'fabrics.json').read_text())['fabrics']
    fabrics = {p['fabric']: materials[p['fabric']] for p in pieces.values()}
    if rule is None:
        rule = json.loads(ITEMS.read_text())[code]
    assert rule['fabric'] == source['main_fabric']
    # Probe the existing W09 window on every figure. No figure-specific keys in the output.
    trial = dict(rule)
    if code == 'W09':
        trial.update(release_mm=[[180,None]], blend_mm=20)
    patterns.construct(code, target)
    path = Path(code+'_flat.npz')
    with np.load(path) as raw:
        g = dict(raw)
    paths = outline(g, pieces)
    pairs, anchors, rows = seams(code, g, size, paths)
    m = metric(g, pieces, fabrics)
    z = zones(g, rule, anchors)
    np.testing.assert_array_equal(g['labels'][m['face_uv']], g['f'])
    folder = dest/code
    folder.mkdir()
    np.savez_compressed(folder/'pattern.npz', **g, **m, **z, seam_pairs=pairs,
                        **refine(m['face_uv'], g['labels']))
    info = dict(code=code, size='L', name=source['name'], fit=source['fit'], notes=source['notes'],
                origin=source['frame'], pattern=size, materials=fabrics, hard_max_ratio=None,
                directions=DIRECTIONS, design=rule, contact_candidate=trial, supports={k:v.tolist() for k,v in anchors.items()},
                contours={k:v.tolist() for k,v in paths.items()})
    (folder/'pattern.json').write_text(json.dumps(info, ensure_ascii=False, indent=2)+'\n')
    path.unlink()
    return rows


if __name__ == '__main__':
    dest = Path.cwd()
    write(dest/'seams.csv', [r for k in CODES for r in build(k, dest)])
