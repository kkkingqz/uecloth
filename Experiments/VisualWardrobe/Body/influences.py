"""Bound the observed loss of keeping only the eight strongest weights."""
import sys
from pathlib import Path
import numpy as np

from dense_motion import CLIPS,skin_matrix
from motions import table


def run(out):
    rows = []
    for body in 'BST':
        folder = out/body
        rig = dict(np.load(folder/'dense.npz'),labels=np.load(folder/'topology.npz')['labels'])
        affected = np.flatnonzero((rig['weights'] > 0).sum(1)>8)
        reduced = {k:(v if k=='labels' else v[affected]) for k,v in rig.items()
                   if k in ('weights','indices','vertices_cm','labels')}
        w = reduced['weights']
        assert np.all(w[:,1:]<=w[:,:-1])
        full = skin_matrix(reduced)
        delta = full - skin_matrix({**reduced,'weights':w[:,:8],'indices':reduced['indices'][:,:8]})
        for clip in CLIPS:
            matrices = np.load(folder/f'{clip}.npz')['transform_cm']
            mat = matrices.transpose(1,3,0,2).reshape(-1,len(matrices)*3)
            difference = np.linalg.norm((delta@mat).reshape(len(w),len(matrices),3),axis=2)*10
            i,j = np.unravel_index(np.argmax(difference),difference.shape)
            rows.append(dict(body=body,clip=clip,affected=len(w),max_dropped_weight=round(float(w[:,8:].sum(1).max()),8),
                             max_change_mm=round(float(difference[i,j]),7),vertex=affected[i],frame=j))
    table(out/'summary/influences.csv',rows)


if __name__=='__main__':
    run(Path(sys.argv[1]))
