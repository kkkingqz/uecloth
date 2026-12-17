"""Measure positions read from Unreal's procedural mesh sections. No simulation here."""
import csv
import ctypes as ct
import sys
from pathlib import Path
import numpy as np
from common import Metric, binding, norm, read_body, skinner, table, tracks

METHODS = ['bones','patch','bones_keys','patch_keys']


def measure(p, out, key, k):
    folder = out/key/k
    g = Metric(p)
    top, _ = read_body(p/k)
    tri = top['faces'].astype('i')
    fixed = np.load(out/'soft'/k/'stand_fixed.npz')
    skin, shirt = fixed['skin'], fixed['shirt']
    apply = skinner(top,skin)
    n, m = len(skin), len(shirt)
    ids, w, delta = [np.load(folder/'binding.npz')[name] for name in ('ids','w','delta')]
    clips = list(tracks(p/k,.5 if key!='direct90' else 1.))
    read = np.memmap(folder/'readback.bin','<f4','r').reshape(-1,n+4*m,3)
    assert len(read)==sum(len(c[1]) for c in clips) and read.flags.c_contiguous
    check = ct.CDLL(str(out/'check.so')).tee_frame
    check.argtypes = [ct.c_int]*4+[ct.c_void_p]*4
    check.restype = None
    cache = {}
    i = 0
    rows = []
    summary = []
    for name, poses, weights in clips:
        print(key,k,name,flush=True)
        first = i
        for j, (pose, blend) in enumerate(zip(poses,weights)):
            src = read[i]
            i += 1
            token = (pose.tobytes(),blend.tobytes())
            if token in cache:
                index, stats = cache[token]
                assert np.array_equal(src,read[index])
            else:
                target = apply(pose)
                diff = norm(src[:n]-target).max()*10
                x = src[n:].reshape(4,m,3).astype(float)
                ref, rotation = binding(top,skin,shirt,ids,w,pose,True)
                diff_key = np.einsum('i,mijk->mjk',blend,delta)
                if key=='local42':
                    diff_key[1] = np.einsum('ni,nij->nj',diff_key[1],rotation)
                expected = np.concatenate([ref,ref+diff_key])
                err = norm(x-expected).max(1)*10
                assert np.isfinite(src).all()
                result = np.empty((4,4))
                check(n,m,len(tri),len(g.tri),tri.ctypes.data,g.tri.ctypes.data,src.ctypes.data,result.ctypes.data)
                stats = []
                for z, garment in enumerate(x):
                    hits, folds, depth, worst = result[z]
                    r, over, edges = g.limits(garment)
                    elong = g.stretch(garment)
                    face = g.form[g.tri[int(worst)]].mean(0) if worst>=0 else [0,0,0]
                    stats.append(dict(hits=int(hits), folds=int(folds), depth_mm=depth, face=int(worst),
                                      cut_x=face[0], cut_z=face[2], ratio=r, over=over, edges=edges,
                                      across95=np.percentile(elong[:,0],95), along95=np.percentile(elong[:,1],95),
                                      body_error_mm=diff, tee_error_mm=err[z]))
                cache[token] = (i-1,stats)
            for method, values in zip(METHODS,stats):
                rows.append(dict(body=k, clip=name, method=method, frame=j, bend=blend[0], lift=blend[1], **values))
        assert np.array_equal(read[first],read[i-1]) and np.array_equal(read[0],read[first])
        for method in METHODS:
            selected = [r for r in rows if r['clip']==name and r['method']==method]
            maximum = lambda field: max(r[field] for r in selected)
            peak = max(selected, key=lambda r:r['depth_mm'])
            issues = [r['frame'] for r in selected if r['hits'] or r['folds']]
            summary.append(dict(body=k,clip=name,method=method,frames=len(selected),
                                contact_frames=sum(bool(r['hits']) for r in selected),
                                fold_frames=sum(bool(r['folds']) for r in selected),
                                any_frames=len(issues),first=issues[0] if issues else '',
                                max_pairs=maximum('hits'), max_self=maximum('folds'),
                                max_depth_mm=round(peak['depth_mm'],4), peak_frame=peak['frame'],
                                cut_x=round(peak['cut_x'],2),cut_z=round(peak['cut_z'],2),
                                over_frames=sum(r['ratio']>1 for r in selected),max_ratio=round(maximum('ratio'),5),
                                max_over_faces=maximum('over'),max_over_edges=maximum('edges'),
                                body_error_mm=round(maximum('body_error_mm'),7),
                                tee_error_mm=round(maximum('tee_error_mm'),7)))
    table(folder/'frames.csv',rows)
    table(folder/'summary.csv',summary)


if __name__=='__main__':
    p, out, key, k = sys.argv[1:]
    measure(Path(p),Path(out),key,k)
