"""P1 binary fixtures. Input contains transforms, two residual shapes per method, no cloth tracks."""
import sys
from pathlib import Path
import numpy as np
from mathutils.kdtree import KDTree
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import binding, Metric, tracks, read_body, norm, table
from start import tree, pairs
from attachment import neighborhood

def bind(positions, shirt):
    kd = KDTree(len(positions))
    for i, pt in enumerate(positions):
        kd.insert(tuple(pt),i)
    kd.balance()
    ids = np.array([[j for _,j,_ in kd.find_n(tuple(pt),8)] for pt in shirt])
    w = 1/np.maximum(np.sum((positions[ids]-shirt[:,None])**2,axis=2),1.e-10)
    return ids, w/w.sum(1,keepdims=True)


def write_binding(stream, idx, w):
    data = np.empty(len(idx),dtype=[('joint','<i4',idx.shape[1:]),('weight','<f4',idx.shape[1:])])
    data['joint'], data['weight'] = idx, w
    data.tofile(stream)


def pack(p, out, k, key, dest):
    local = key=='local42'
    if local:
        key = 'direct42'
    g = Metric(p)
    top, body = read_body(p/k)
    folder = out/k
    dest = dest/k
    dest.mkdir(parents=True)
    stand = np.load(folder/'stand_fixed.npz')
    rest, shirt = stand['skin'], stand['shirt']
    ids, w = bind(rest,shirt)
    reference = neighborhood(rest,shirt)
    corr = []
    for clip, name, frame in [('bend','bend_fixed',90), ('arms_up',key,42 if key=='direct42' else 90)]:
        pose = np.load(p/k/(clip+'.npz'))['transform_cm'][frame]
        target = np.load(folder/(name+'.npz'))
        x, rotation = binding(top,rest,shirt,ids,w,pose,True)
        np.testing.assert_allclose(x[1], reference(target['skin']), atol=1.e-7)
        diff = target['shirt']-x
        if local:
            diff[1] = np.einsum('ni,nji->nj',diff[1],rotation)
        corr.append(diff)
    delta = np.stack(corr,1)
    np.savez(dest/'binding.npz', ids=ids, w=w, delta=delta)
    clips = list(tracks(p/k,.5 if key=='direct42' else 1.))
    with (dest/'input.bin').open('wb') as f:
        def put(data, dtype='<f4'):
            np.asarray(data,dtype=dtype).tofile(f)
        put([0x32505254 if local else 0x31505254,len(rest),len(shirt),len(top['faces']),len(g.tri),104,sum(len(m) for _,m,_ in clips)],'<i4')
        put(rest)
        put(shirt)
        for tri in (top['faces'],g.tri):
            put(tri[:,[0,2,1]],'<i4')
        weights = top['weights'].astype(float)
        write_binding(f,top['indices'],weights/weights.sum(1,keepdims=True))
        write_binding(f,ids,w)
        put(delta)
        for _, m, blend in clips:
            put(np.column_stack([blend,m.reshape(len(m),-1)]))
    old = body['vertices_cm']
    a, b = tree(old,top['faces']),tree(rest,top['faces'])
    cloth = tree(shirt,g.tri)
    return dict(body=k, original_hits=len(a.overlap(cloth)), compressed_hits=len(b.overlap(cloth)),
                new_skin=len(pairs(b,top['faces'])-pairs(a,top['faces'])),
                depth_mm=norm(rest-old).max()*10, input_bytes=(dest/'input.bin').stat().st_size)


if __name__=='__main__':
    p, out, key, dest = sys.argv[sys.argv.index('--')+1:]
    rows = [pack(Path(p),Path(out),k,key,Path(dest)) for k in 'BST']
    table(Path(dest)/'static.csv', rows)
