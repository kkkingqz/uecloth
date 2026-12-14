"""Bake the full Anny body with material boundaries and a denser upper arm."""
import sys
from pathlib import Path

import numpy as np
import swimwear

source, output = map(Path, sys.argv[1:3])
zones = []
if len(sys.argv)>3:
    with open(sys.argv[3],'rb') as stream:
        for cols in (32,32,32,64,64):
            zones.append(np.fromfile(stream,'<f4',(13*cols+4)*3).reshape(-1,3))
        assert not stream.read()
a = np.load(source / "base.npz")
v = a["vertices_cm"].copy()
topology = np.load(source / "topology.npz")
faces = topology["faces"].astype(int)
women = "bust_z" in a
center = a["arm_center_cm"]
axes = a["arm_basis"][[2, 0, 1]]
r = a["arm_radius_cm"][::4, ::3]
assert r.shape == (13, 32)
angles = np.arange(32) * np.pi / 16
pose = np.stack([r*np.cos(angles), r*np.sin(angles), np.broadcast_to(np.arange(-6, 7)[:, None], r.shape)], -1)
if not women:
    # Smooth the fabric of the shorts across the pelvis.
    edges = np.concatenate([faces[:, (0, 1)], faces[:, (1, 2)], faces[:, (2, 0)]])
    i, j = edges.T
    weight = np.clip((13 - np.abs(v[:, 2]-13))/6, 0, 1) * np.clip((14-np.abs(v[:, 0]))/6, 0, 1)
    for _ in range(10):
        total = np.zeros_like(v)
        np.add.at(total, i, v[j])
        v += 0.45*weight[:, None]*(total/np.maximum(1, np.bincount(i, minlength=len(v))[:, None])-v)

# Split all triangles incident on a selected edge, including the transition
# to the original mesh. The animated area has no separate boundary vertices.
for _ in range(3):
    local = (v-center) @ axes.T
    near = (np.abs(local[:, 2]) < 11) & (np.linalg.norm(local[:, :2], axis=1) < 9.5)
    for zone in zones:
        ue = v*[-1,1,1]-[0,0,v[:,2].min()]
        loc = (ue-zone[0]) @ zone[1:4].T
        near |= (abs(loc[:,2])<7.5)&(np.linalg.norm(loc[:,:2],axis=1)<np.linalg.norm(zone[4:,:2],axis=1).max()+1)
    pts = v.tolist()
    mids, result = {}, []
    for tri in faces:
        x, y, z = map(int, tri)
        if not (near[x] or near[y] or near[z]):
            result.append((x,y,z))
            continue
        choices = []
        for u,w in ((x,y),(y,z),(z,x)):
            if (near[u] or near[w]) and np.linalg.norm(v[u]-v[w]) > 0.33:
                key = min(u,w), max(u,w)
                if key not in mids:
                    mids[key] = len(pts)
                    pts.append(((v[u]+v[w])/2).tolist())
                choices.append(mids[key])
            else:
                choices.append(None)
        m,n,p = choices
        if all(choices):
            result.extend([(x,m,p),(y,n,m),(z,p,n),(m,n,p)])
        elif any(choices):
            while not m or p:
                x,y,z,m,n,p = y,z,x,n,p,m
            result.append((x,m,z))
            result.extend([(m,y,n),(m,n,z)] if n else [(m,y,z)])
        else:
            result.append((x,y,z))
    v, faces = np.array(pts), np.array(result)
    # Relax the faceted display mesh outside the central rings. Taper the
    # smoothing at both ends, independent of the cloth's fixed boundaries.
    local = (v-center) @ axes.T
    z = np.abs(local[:, 2])
    mask = np.clip((z-3.5)/1.75, 0, 1)*np.clip((11-z)/2.5, 0, 1)
    mask *= np.clip((9.5-np.linalg.norm(local[:, :2],axis=1))/1.5, 0, 1)
    i, j = np.concatenate([faces[:, (0,1)], faces[:, (1,2)], faces[:, (2,0)]]).T
    degree = np.maximum(1, np.bincount(i, minlength=len(v)))[:, None]
    for scale in (0.48, -0.34, 0.48, -0.34, 0.35):
        total = np.zeros_like(v)
        np.add.at(total, i, v[j])
        v += scale*mask[:, None]*(total/degree - v)

if women:
    points, parts = swimwear.surface(v, faces, a, list(topology["labels"]))
else:
    # Retain the original control scene for reproducing the male cuff study.
    # Fit a navy training suit, sleeveless teal top and contrasting piping.
    # Each cut is shared by adjacent faces, including across material slots.
    points = v.tolist()
    pending = faces.tolist()
    parts = []
    def split(distance, part):
        global pending
        intersections, remaining = {}, []
        dist = distance(np.array(points).T)
        for tri in pending:
            positive, negative = [], []
            for x,y in zip(tri, tri[1:] + tri[:1]):
                if dist[x] >= 0:
                    positive.append(x)
                else:
                    negative.append(x)
                if (dist[x] >= 0) != (dist[y] >= 0):
                    key = min(x,y),max(x,y)
                    if key not in intersections:
                        t = dist[x]/(dist[x]-dist[y])
                        intersections[key] = len(points)
                        points.append(((1-t)*np.array(points[x])+t*np.array(points[y])).tolist())
                    positive.append(intersections[key])
                    negative.append(intersections[key])
            for k in range(2,len(positive)):
                parts.append([positive[0], positive[k-1], positive[k], part])
            for k in range(2,len(negative)):
                remaining.append([negative[0], negative[k-1], negative[k]])
        pending = remaining

    def openings(xyz):
        x,y,z = xyz
        side = np.abs(x) - np.maximum(np.clip(20 + (z-60)*0.33, 20, 23.5), np.clip(35 - z*0.38, 20, 35))
        return np.maximum.reduce([side, z - 79.5 + np.maximum(0, -y-3)*0.55, -z - 9.5])
    split(openings, 0)
    split(lambda xyz: openings(xyz)+0.52, 3)
    split(lambda xyz: 33.4-xyz[2], 1)
    split(lambda xyz: 34.1-xyz[2], 3)
    parts.extend([*tri,2] for tri in pending)
# Reflect X to UE's left-handed frame. Source indices then wind clockwise.
mirror = [-1, 1, 1]
offset = [0,0,-v[:,2].min()]
body = np.array(points)*mirror + offset
blocks = [center*mirror+offset, axes*mirror, pose, body]
assert all(np.isfinite(b).all() for b in blocks)
with output.open('wb') as f:
    np.asarray([0x41525031,len(body),len(parts)],'<i4').tofile(f)
    for b in blocks:
        np.asarray(b,'<f4').tofile(f)
    np.asarray(parts,'<i4').tofile(f)
print('Anny', len(body), 'vertices', len(parts), 'triangles', output)
