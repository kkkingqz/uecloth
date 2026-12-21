"""Locate self-contact on displayed W21 and measure transport of the strap support."""
import ctypes as ct
from pathlib import Path
import sys
import numpy as np
from StrapTransfer.check import resource,read,save

def measure(cache,out,mode,uid):
    _,b,l,g,v,m,x,y,zones,_,_=resource(cache,uid)
    d=out/mode/(uid+'_joined')
    f=np.ascontiguousarray(g['f'],'i')
    panel=g['panel'][g['face_uv'][:,0]]
    h=g['height_mm'][f].mean(1)
    hold=v['pin'][f]
    proc=ct.CDLL(str(out/'folds.so')).locate_folds
    proc.argtypes=[ct.c_int,ct.c_void_p,ct.c_void_p,ct.c_void_p]
    proc.restype=None
    shown=np.load(d/'shown.npy',mmap_mode='r')
    skin=np.load(d/'skin.npy',mmap_mode='r')
    guide=np.load(d/'guide.npy',mmap_mode='r')
    rotations=np.load(d.parent/'joined.npy')[:,:,:,:3]
    ix=zones['left']
    rows=[]
    for item in read(d/'measure.csv'):
        i=int(item['tick'])
        if i<36 or item['stage']!='display':
            continue
        count=np.zeros(len(f),'i')
        if int(item['outer_self']):
            q=shown[i].astype(float)*1000.
            proc(len(f),f.ctypes.data,q.ctypes.data,count.ctypes.data)
            assert count.sum()==2*int(item['outer_self'])
        sel=count>0
        base=m.bind[ix]@((skin[i].astype(float)-skin[35])*1000.)
        z=rotations[i].astype(float)
        angle=np.rad2deg(np.arccos(np.clip((np.trace(z[48])-1)*.5,-1.,1.)))
        rows.append(dict(mode=mode,uid=uid,tick=i,arm_rotation_deg=angle,
            skin_z_mm=base[:,2].mean(),guide_z_mm=(guide[i,ix,2]-guide[35,ix,2]).mean()*1000.,
            shown_z_mm=(shown[i,ix,2]-shown[35,ix,2]).mean()*1000.,
            pairs=count.sum()//2,front=count[panel=='front'].sum(),back=count[panel=='back'].sum(),
            held=count[hold.all(1)].sum(),transition=count[hold.any(1)&~hold.all(1)].sum(),
            free=count[~hold.any(1)].sum(),height_min=h[sel].min() if sel.any() else '',
            height_max=h[sel].max() if sel.any() else ''))
    return rows

if __name__=='__main__':
    cache,out=map(Path,sys.argv[1:3])
    rows=[]
    for mode in ['standard','narrow','guard','confirm']:
        for uid in ['W21','W09_W21']:
            if mode=='guard' and uid=='W21':
                continue
            if '--partial' in sys.argv and not (out/mode/(uid+'_joined')/'measure.csv').is_file():
                continue
            rows.extend(measure(cache,out,mode,uid))
    save(out/'locations.csv',[r for r in rows if r['pairs'] or r['tick'] in [89,143,197,251,269,299,389]])
