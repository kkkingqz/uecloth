"""Fixed-frame geometric checks on full Anny meshes. Same predicate and silhouette as V01/02."""
import ctypes as ct
from pathlib import Path
import sys
import numpy as np

from reconstruct import METHODS
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'TissueMotion'))
from observations import Recording, save
from check_contacts import groups


def selected(b,clip):
    if clip=='roll':
        return [108, 200, 312, 384, 391, 469, 470, 530]
    if b=='S':
        return [128, 165, 186, 194, 277, 347, 366, 372, 381, 436]
    return [67, 94, 129, 172, 193, 232, 247, 253, 262, 317]


def geometry(dest, source, basis, b, clip):
    base = dest/b/clip
    rec = Recording(source/b,'gravity' if clip=='roll' else 'reference')
    rig = dict(np.load(source/b/'rig.npz'))
    f = np.ascontiguousarray(rig['faces'],'i')
    cf = np.ascontiguousarray(np.load(source/b/'Reserve.npz')['f'],'i')
    category = groups(rig,f)
    ids = np.load(basis/b/'basis.npz')['ids']
    series = np.load(base/'displacements.npy',mmap_mode='r')
    lib = ct.CDLL(str(dest/'geometry.so'))
    ints = np.ctypeslib.ndpointer(np.int32,flags='C_CONTIGUOUS')
    real = np.ctypeslib.ndpointer(np.float64,flags='C_CONTIGUOUS')
    lib.inspect.argtypes = [ct.c_int]*3+[ints,real,ct.c_int,ct.c_int,ints,real,real,ints,ints]
    lib.inspect.restype = None
    lib.silhouette.argtypes = [ints,ct.c_int,real,real,ct.c_int]
    lib.silhouette.restype = ct.c_double
    names = ['sf7','skeleton']+METHODS
    rows=[]
    for i in selected(b,clip):
        target = rec.p[rec.ix[i]].astype(float)*1000
        pose = np.repeat(target[None],len(names),axis=0)
        inner = np.repeat(rec.core[rec.ix[i]][None].astype(float),len(names),axis=0)*1000
        mesh = pose.copy()
        mesh[0,rec.ids] = rec.x[i].astype(float)*1000
        mesh[2:,ids] += series[i]
        totals = np.zeros((len(names),9),'i')
        lib.inspect(len(names),len(target),len(f),f,pose,inner.shape[1],len(cf),cf,inner,mesh,category,totals)
        cm = mesh*.1
        assert totals[1,6:].sum()==0
        for j,name in enumerate(names):
            loss = [lib.silhouette(f,len(f),cm[0],cm[j],axis) for axis in (0,1)] if j else [0.,0.]
            assert min(loss)>=0
            rows.append(dict(body=b,clip=clip,frame=i,method=name,front_pct=loss[0],side_pct=loss[1],
                             target_self=totals[j,0],self_pairs=totals[j,1],core_pairs=totals[j,3],
                             new_self=totals[j,6],new_hip=totals[j,7],new_arm=totals[j,8]))
    save(base/'geometry.csv',rows)
    print(b,clip,len(rows),flush=True)


if __name__=='__main__':
    dest,motion,roll,basis=map(Path,sys.argv[1:5])
    for b in sys.argv[5:]:
        for clip,source in [('motion',motion),('roll',roll)]:
            geometry(dest,source,basis,b,clip)
