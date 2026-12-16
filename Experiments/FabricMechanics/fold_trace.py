"""Blender diagnostic of the first substep. One row per rule boundary."""
import csv
import sys
from pathlib import Path

import numpy as np
from mathutils.bvhtree import BVHTree

root = Path(sys.argv[sys.argv.index('--')+1])
meta = np.load(root/'sleeve.npz')
body = BVHTree.FromPolygons(meta['body'].tolist(),meta['faces'].tolist(),all_triangles=True)
def neighbor_distances(tri, n):
    # Reachability up to the default N5 exclusion only. Unknown beyond N5.
    dist = np.full((n,n),6,dtype=np.uint8)
    np.fill_diagonal(dist,0)
    for face in tri:
        for j in range(3):
            a,b = face[j],face[j-1]
            dist[a,b] = dist[b,a] = 1
    for _ in range(4):
        prev = dist.copy()
        for i in range(n):
            dist[i] = np.minimum(dist[i],1+prev[prev[i]==1].min(axis=0))
    return dist


def candidates(pairs, tri, dist):
    # Directed vertex-face combinations, counted per intersecting pair.
    if not pairs:
        return [0,0,0]
    a,b = np.array(tri)[np.array(pairs)].transpose(1,0,2)
    hops = dist[a[:,:,None],b[:,None,:]]
    return [sum(np.count_nonzero(hops.min(axis=k)>level) for k in (1,2)) for level in (1,2,5)]


def target_distances(pairs, tri, dist, x, predicted):
    from mathutils import Vector
    from mathutils.geometry import closest_point_on_tri, barycentric_transform

    def mm(pos, p, face):
        v = Vector(pos[p].tolist())
        return 10*(v-closest_point_on_tri(v,*(Vector(pos[j].tolist()) for j in tri[face]))).length

    def reference(p, face):
        vs = [Vector(pos[j].tolist()) for pos in (predicted,x) for j in tri[face]]
        q = closest_point_on_tri(Vector(predicted[p].tolist()),*vs[:3])
        return 10*(Vector(x[p].tolist())-barycentric_transform(q,*vs)).length

    targets = sorted({(p,b) for pair in pairs for a,b in (pair,pair[::-1]) for p in tri[a]})
    with (root/'target-distances.csv').open('w') as f:
        w = csv.writer(f,lineterminator='\n')
        w.writerow(['point','face','min_hops','initial_mm','predicted_mm','reference_at_predicted_mm'])
        for p,b in targets:
            w.writerow([p,b,dist[p,tri[b]].min(),mm(x,p,b),mm(predicted,p,b),reference(p,b)])


with (root/'operations.csv').open('w') as out:
    writer = csv.writer(out, lineterminator='\n')
    writer.writerow(['case','rep','iteration','op','body_pairs','self_pairs','local_pairs',
                     'distance_mm','signed_mm','max_move_mm','first_faces','possible_n1','possible_n2','possible_n5'])
    for file in sorted(root.glob('*.sample')):
        n,t = np.fromfile(file,'<i4',2)
        start = np.fromfile(file,'<f4',3*n,offset=60).reshape(n,3)
        tri = np.fromfile(file,'<i4',3*t,offset=60+12*n).reshape(t,3).tolist()
        dist = neighbor_distances(tri,n)
        cloth_set = list(map(set,tri))
        axis = start[292]-start[322]
        axis /= np.linalg.norm(axis)
        side = Path(str(file)+'.fold')
        if side.stat().st_size > 4:
            start = np.fromfile(side,'<f4',offset=4).reshape(n,3)
        for i in range(3):
            prefix = f'{file}.{i}'
            ops = Path(prefix+'.names').read_text().splitlines()
            seq = np.fromfile(prefix+'.ops','<f4').reshape(len(ops),n,3)
            assert np.isfinite(seq).all() and ops.count('contact') == ops.count('iteration') == 4
            end = np.fromfile(prefix+'.stages','<f4',9*n).reshape(3,n,3)
            np.testing.assert_array_equal(seq[-1],end[-1])
            prev, iteration = start, 0
            for label, x in zip(['start']+ops,[start,*seq]):
                iteration += int(label=='iteration')
                tree = BVHTree.FromPolygons(x.tolist(),tri,all_triangles=True)
                pairs = sorted((a,b) for a,b in tree.overlap(tree)
                               if a<b and cloth_set[a].isdisjoint(cloth_set[b]))
                if file.stem=='N5_native_stock' and iteration==2 and label=='aniso_edge':
                    if i==0:
                        target_distances(pairs,tri,dist,start,seq[ops.index('contact')-1])
                    np.savetxt(root/f'target-pairs-{i}.csv',pairs,fmt='%d',delimiter=',')
                local = sum((292 in tri[a] and 322 in tri[b]) or (322 in tri[a] and 292 in tri[b])
                            for a,b in pairs)
                delta = x[292]-x[322]
                writer.writerow([file.stem,i,iteration,label,len(body.overlap(tree)),len(pairs),
                                 local,10*np.linalg.norm(delta),10*delta@axis,
                                 10*np.linalg.norm(x-prev,axis=1).max(),str(pairs[:1]),*candidates(pairs,tri,dist)])
                prev = x
