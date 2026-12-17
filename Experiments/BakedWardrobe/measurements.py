"""Additional geometric controls for the two upper garments, in cm."""
from collections import defaultdict
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'Automation'))
from torso_section import circumference_section
from motions import read_body, table


def strap(v, tri, x, z):
    # Intersect a vertical plane with each triangle and connect the cut by edge IDs.
    edges = np.stack([tri, np.roll(tri, -1, 1)], axis=2).reshape(-1, 2)
    edges.sort(axis=1)
    a, b = v[edges.T]
    cut = (a[:, 0] < x) != (b[:, 0] < x)
    a, b = a[cut], b[cut]
    points = a+(b-a)*((x-a[:, 0])/(b[:, 0]-a[:, 0]))[:, None]
    links = defaultdict(list)
    for i, edge in enumerate(edges[cut]):
        links[tuple(edge)].append(i)
    paired = {}
    for i, j in links.values():
        paired[i], paired[j] = j, i
    paths = []
    for i in np.flatnonzero((points[:, 2] < z) & (points[np.arange(len(points))^1, 2] >= z)):
        route = [points[i], points[i^1]]
        j = i^1
        while route[-1][2] >= z:
            j = paired[j]^1
            route.append(points[j])
            assert len(route) <= len(points)
        for end, near in ((0, 1), (-1, -2)):
            p, q = route[end], route[near]
            route[end] = p+(q-p)*(z-p[2])/(q[2]-p[2])
        if route[0][1] < route[-1][1]:
            paths.append(np.array(route))
    route, = paths
    return route


def measure(out):
    rows = []
    for k in 'BST':
        folder = out/k
        top, body = read_body(folder)
        v, tri = body['vertices_cm'], top['faces']
        band = float(v[10698, 2])
        assert body['waist_z'] < band < body['bust_z']
        floor = v[:, 2].min()
        width = body['bone_heads_cm'][top['labels'].tolist().index('upperarm01.L'), 0]
        routes = {}
        for sign, side in ((1, 'L'), (-1, 'R')):
            # Most anterior point of the upper torso within a fixed lateral window.
            region = (sign*v[:, 0] > .27*width) & (sign*v[:, 0] < .8*width)
            sel = np.flatnonzero(region & (v[:, 2] > band) & (v[:, 2] < body['bust_z']+5))
            apex = sel[np.argmin(v[sel, 1])]
            x, y, z = v[apex]
            path = strap(v, tri, sign*.58*width, band)
            routes[side] = path
            lengths = np.r_[0., np.linalg.norm(np.diff(path, axis=0), axis=1).cumsum()]
            shoulder = path[:, 2].argmax()
            # Front attachment 6 cm above apex on the same sagittal section.
            clip = np.flatnonzero(path[:, 2] >= z+6)[0]
            start = np.interp(z+6, path[clip-1:clip+1, 2], lengths[clip-1:clip+1])
            assert 0 < start < lengths[shoulder] < lengths[-1]
            rows.append(dict(body=k, side=side, band_z=band-floor,
                             underbust=circumference_section(v, tri, band),
                             apex_index=apex, apex_x=x, apex_y=y, apex_z=z-floor,
                             rise=z-band, projection=strap(v, tri, x, band)[0, 1]-y, plane_x=path[0, 0],
                             strap_arc=lengths[-1]-start, full_arc=lengths[-1]))
        np.savez(folder/'strap_paths_cm.npz', **routes)
    table(out/'upper_cm.csv', [{n:round(float(a), 4) if isinstance(a, (float, np.floating)) else a
                                for n, a in row.items()} for row in rows])


if __name__=='__main__':
    measure(Path(sys.argv[1]))
