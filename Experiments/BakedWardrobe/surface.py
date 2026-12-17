"""Independent of the garment tests. Blender BVH, same face exclusions as the panel."""
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
from mathutils.bvhtree import BVHTree

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here))
from motions import CLIPS, read_body, skinner, table


def audit(folder, step):
    top, body = read_body(folder)
    ref = json.loads((here/'reference.json').read_text())
    faces = top['faces'].tolist()
    v = body['vertices_cm']
    ids = top['indices'][np.arange(len(v)), top['weights'].argmax(1)]
    bones = top['labels'][ids]
    labels = [Counter(bones[f]).most_common(1)[0][0] for f in faces]
    skin = skinner(top, v)

    def hits(points):
        bvh = BVHTree.FromPolygons(points.tolist(), faces, all_triangles=True)
        return {(i, j) for i, j in bvh.overlap(bvh) if i < j and set(faces[i]).isdisjoint(faces[j])}

    rest = hits(v)
    digest = hashlib.sha256(json.dumps(sorted(rest)).encode()).hexdigest()
    assert digest == ref[folder.name+'_rest_pairs'], (folder.name, len(rest), digest)
    rows = []
    with (folder/'pairs.csv').open('w') as stream:
        writer = csv.writer(stream, lineterminator='\n')
        writer.writerow(['clip', 'frame', 'first', 'second', 'dominant_first', 'dominant_second'])
        for i, j in sorted(rest):
            writer.writerow(['neutral', 0, i, j, labels[i], labels[j]])
        for name in CLIPS:
            data = dict(np.load(folder/(name+'.npz')))
            frames = data['transform_cm']
            peak = int(data['peak'])
            cache = {}
            for n in sorted(set(range(0, len(frames), step)) | {peak, len(frames)-1}):
                key = frames[n].tobytes()
                if key not in cache:
                    pairs = hits(skin(frames[n]))
                    cache[key] = (len(rest-pairs), sorted(pairs-rest))
                lost, new = cache[key]
                zones = Counter()
                for i, j in new:
                    writer.writerow([name, n, i, j, labels[i], labels[j]])
                    zones['/'.join(sorted([labels[i], labels[j]]))] += 1
                rows.append(dict(body=folder.name, clip=name, frame=n, rest=len(rest),
                                 lost=lost, new=len(new), zones=json.dumps(zones, sort_keys=True)))
            print(folder.name, name, max(r['new'] for r in rows if r['clip']==name), flush=True)
    return rows


out, stride = sys.argv[sys.argv.index('--')+1:]
rows = []
for key in 'BST':
    rows.extend(audit(Path(out)/key, int(stride)))
table(Path(out)/'surfaces.csv', rows)
