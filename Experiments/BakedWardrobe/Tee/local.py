"""Offline ablation. Rotate residuals with surface patches and try one extra lift shape."""
import ctypes as ct
from pathlib import Path
import sys
import numpy as np
from common import Metric, read_body, skinner, tracks, table


def evaluate(p, out, k):
    top, _ = read_body(p/k)
    g = Metric(p)
    tri = top['faces'].astype('i')
    folder = out/'soft'/k
    fixed = np.load(folder/'stand_fixed.npz')
    s, x = fixed['skin'], fixed['shirt']
    frozen = np.load(out/'direct42'/k/'binding.npz')
    ids, w = frozen['ids'], frozen['w']
    mean = lambda a: np.einsum('ni,nij->nj',w,a)
    a = s[ids]
    origin = mean(a)
    left = ((a-origin[:,None])*w[:,:,None]).transpose(0,2,1)
    def transform(v):
        b = v[ids]
        center = mean(b)
        u,_,vh = np.linalg.svd(left @ (b-center[:,None]))
        u[:,:,-1] *= np.sign(np.linalg.det(u@vh))[:,None]
        rot = u @ vh
        return center+np.einsum('ni,nij->nj',x-origin,rot),rot
    def residual(name):
        target = np.load(folder/(name+'.npz'))
        base, r = transform(target['skin'])
        shift = target['shirt']-base
        return shift,np.einsum('ni,nji->nj',shift,r)
    bend, small, half = [residual(name) for name in ('bend_fixed','direct33','direct42')]
    step = np.load(p/k/'arms_up.npz')['envelope'][33]*2
    apply = skinner(top,s)
    check = ct.CDLL(str(out/'check.so')).tee_frame
    check.argtypes = [ct.c_int]*4+[ct.c_void_p]*4
    check.restype = None
    rows = []
    for clip, poses, blend in tracks(p/k,.5):
        if clip not in ('arms_up','bend_arms'):
            continue
        for j in range(15,70):
            v = apply(poses[j])
            base, rot = transform(v)
            b, h = blend[j]
            rotate = lambda d: np.einsum('ni,nij->nj',d,rot)
            d1 = b*bend[1]+h*half[1]
            alpha = max((h-step)/(1-step),0)
            d2 = b*bend[1]+alpha*half[1]+(min(1,h/step)-alpha)*small[1]
            models = [base,base+b*bend[0]+h*half[0],base+rotate(d1),base+rotate(d2)]
            raw = np.vstack([v]+models).astype('f')
            scores = np.empty((4,4))
            check(len(v),len(x),len(tri),len(g.tri),tri.ctypes.data,g.tri.ctypes.data,raw.ctypes.data,scores.ctypes.data)
            for y, measures, mode in zip(models,scores,['none','fixed','local','local2']):
                rows.append(dict(body=k,clip=clip,frame=j,mode=mode,hits=int(measures[0]),folds=int(measures[1]),
                                 mm=round(measures[2],5),ratio=round(g.limits(y)[0],5)))
    table(out/k/'local.csv',rows)

if __name__=='__main__':
    p,out,k = sys.argv[1:]
    evaluate(Path(p),Path(out),k)
