"""Locate residuals and separate pose from settling under a constant skeleton."""
import ctypes as ct
from pathlib import Path
import sys
import numpy as np
from package_io import Package,SETS
from costs import read,save
from DressedMotion.audit import peak,strain


def run(root,profiles):
    proc=ct.CDLL(str(root/'folds.so')).locate_folds
    proc.argtypes=[ct.c_int,ct.c_void_p,ct.c_void_p,ct.c_void_p]
    proc.restype=None
    hist=[]
    areas=[]
    for body in profiles:
        p=Package(root/body/'fit/package')
        out=root/body/'live'
        t=np.load(out/'joined.npy',mmap_mode='r')
        assert np.all(t[299:]==t[299])
        for uid in SETS:
            folder=out/(uid+'_fast0')
            y,g,x=[np.load(folder/(k+'.npy'),mmap_mode='r') for k in ('shown','guide','skin')]
            mix=np.load(folder/'mixed.npy',mmap_mode='r')
            outer=p.open(uid)[1][-1]
            n=len(outer[1]['pin'])
            def change(a):
                return peak((a[300].astype(float)-a[389])*1000)
            drift=(y[300,:n].astype(float)-g[300,:n]-y[389,:n]+g[389,:n])*1000
            correction=(y[300,:n].astype(float)-mix[300,:n]-y[389,:n]+mix[389,:n])*1000
            hist.append(dict(body=body,uid=uid,skin_mm=change(x),guide_mm=change(g),mixed_mm=change(mix),
                shown_mm=change(y),residual_mm=peak(drift),residual_rms_mm=np.sqrt((drift**2).sum(1).mean()),
                correction_mm=peak(correction)))
            trace=[r for r in read(folder/'geometry.csv') if int(r['tick'])>=36 and r['stage']=='display']
            assert len(trace)==354
            offset=0
            for code,(pattern,fit),col in zip(uid.split('_')[::-1],p.open(uid)[1][::-1],['outer_self','top_self']):
                f=np.ascontiguousarray(pattern['f'],'i')
                panel=pattern['panel'][pattern['face_uv'][:,0]]
                pin=fit['pin'][f]
                total=np.zeros(len(f),'i')
                hit_ticks=[]
                over=np.zeros(len(f),'i')
                for r in trace:
                    i=int(r['tick'])
                    if not int(r[col]) and float(r['limit'])<1:
                        continue
                    q=np.ascontiguousarray(y[i,offset:offset+len(fit['pin'])],float)*1000.
                    if int(r[col]):
                        hits=np.zeros(len(f),'i')
                        proc(len(f),f.ctypes.data,q.ctypes.data,hits.ctypes.data)
                        assert hits.sum()==2*int(r[col])
                        total+=hits
                        hit_ticks.append(i)
                    over+=(strain(pattern,q)>pattern['hard_ratio']).any(1)
                offset+=len(fit['pin'])
                areas.append(dict(body=body,uid=uid,layer=code,pairs=int(total.sum()//2),
                    start=min(hit_ticks,default=''),end=max(hit_ticks,default=''),steps=len(hit_ticks),
                    front=int(total[panel=='front'].sum()),back=int(total[panel=='back'].sum()),
                    held=int(total[pin.all(1)].sum()),edge=int(total[pin.any(1)&~pin.all(1)].sum()),
                    free=int(total[~pin.any(1)].sum()),over_faces=int(over.sum()),
                    over_held=int(over[pin.all(1)].sum()),over_front=int(over[panel=='front'].sum()),over_back=int(over[panel=='back'].sum()),over_free=int(over[~pin.any(1)].sum())))
    save(root/'history.csv',hist)
    save(root/'residual.csv',areas)


if __name__=='__main__':
    run(Path(sys.argv[1]),sys.argv[2:] or 'BST')
