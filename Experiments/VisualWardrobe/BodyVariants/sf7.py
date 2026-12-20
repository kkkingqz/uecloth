"""Compare imported LBS with the original SF7 order: coarse skin, then refine."""
import csv
import sys
from pathlib import Path

import numpy as np
from compare import ORDER, CLIPS, read_mesh, skin_matrix, column, table
from scipy.sparse import csr_matrix


def compare_order(src,run,b):
    root = src/b
    stencil = np.load(src/'stencil.npz')
    coarse = dict(np.load(root/'topology.npz'),**dict(np.load(root/'neutral.npz')))
    dense = dict(np.load(root/'dense.npz'))
    refinement = csr_matrix((stencil['weight'],stencil['ids'],stencil['start']),
                            shape=(len(dense['vertices_cm']),len(coarse['vertices_cm'])))
    sf7 = refinement @ skin_matrix(coarse)
    exact = skin_matrix(dict(labels=coarse['labels'],**dense))
    _,_,ue,_ = read_mesh(run/f'mesh{ORDER.index(b)}.bin')
    weights = np.rint(ue['weights']*65535).astype(int)
    assert np.all(weights%257==0)
    imported = skin_matrix(dict(labels=coarse['labels'],vertices_cm=dense['vertices_cm'],**ue))
    with (root/'dense_frames.csv').open() as stream:
        baseline = {(r['clip'],int(r['frame'])):float(r['direct_delta_max_mm']) for r in csv.DictReader(stream)}
    cache = {}
    for clip in CLIPS:
        track = np.load(root/f'{clip}.npz')
        rows = []
        for i,t in enumerate(track['transform_cm']):
            key = t.tobytes()
            if key not in cache:
                m = column(t)
                a,c,d = sf7@m,exact@m,imported@m
                def diff(x,y):
                    return np.linalg.norm(x-y,axis=1).max()*10
                cache[key] = diff(a,c),diff(c,d),diff(a,d)
            row = cache[key]
            assert abs(row[0]-baseline[clip,i])<1.e-7
            rows.append(row)
        result = dict(body=b,clip=clip,frames=len(rows),weight_levels=len(np.unique(weights)))
        for k,values in zip(('order','ue_weights','combined'),zip(*rows)):
            result[k+'_max_mm'] = max(values)
            result[k+'_frame'] = int(np.argmax(values))
        yield result


if __name__=='__main__':
    src,run = map(Path,sys.argv[1:])
    (run/'summary').mkdir(exist_ok=True)
    table(run/'summary/sf7.csv',[r for b in ORDER for r in compare_order(src,run,b)])
