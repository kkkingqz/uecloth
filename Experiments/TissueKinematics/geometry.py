from pathlib import Path
import ctypes as ct,csv,sys
import multiprocessing as mp
import numpy as np
from concurrent.futures import ProcessPoolExecutor
from prepare import modes,ids

def read(d,k,m):
    return np.memmap(d/(k+'_'+m+'.bin'),dtype='f',mode='r').reshape(1261,-1,3)

def check(arg):
    d,k=arg
    records=list(csv.DictReader((d/(k+'_crc.csv')).open()))
    for m in modes+['normals']:
        sub=[r for r in records if r['variant']==m]
        assert len(sub)==3 and len(set(r['crc'] for r in sub))==1
    s=np.load(d/(k+'.npz'))
    t=s['faces'].astype('i')
    a=s['active'].astype('i')
    x=read(d,k,'pose')
    offsets=[read(d,k,m) for m in modes[1:]]
    assert x.shape[1]==len(s['rest']) and all(v.shape[1]==len(a) and np.isfinite(v).all() for v in offsets)
    assert np.isfinite(x).all() and t.flags.c_contiguous and a.flags.c_contiguous
    ptr=ct.c_void_p
    args=(ptr*len(offsets))(*(v.ctypes.data for v in offsets))
    result=np.zeros((1261,len(modes),8))
    fn=ct.CDLL(str(d/'geometry.so')).geometry
    fn.argtypes=[ct.c_int]*5+[ptr]*5
    fn.restype=None
    fn(len(s['rest']),len(t),len(a),1261,len(modes),t.ctypes.data,a.ctypes.data,x.ctypes.data,args,result.ctypes.data)
    assert np.isfinite(result).all()
    np.save(d/(k+'_geometry.npy'),result)
    return k,result[:,0,0].min(),result[:,0,0].max(),result[:,:,1].max(0),result[:,:,4].max(0)
if __name__=='__main__':
    with ProcessPoolExecutor(7,mp_context=mp.get_context("fork")) as pool:
        for r in pool.map(check,[(Path(sys.argv[1]),k) for k in ids]):print(r,flush=True)
