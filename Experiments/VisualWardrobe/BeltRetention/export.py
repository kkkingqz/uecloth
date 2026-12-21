"""Diagnostic snapshots. The layout is private to the V05 editor test."""
from pathlib import Path
import json, sys
import numpy as np
from setup_case import matrix, edge
from measure import norm


def encode(result,out):
    path=out/(result.stem+'.wb5')
    with np.load(result) as z,path.open('wb') as stream:
        def write(x,dtype='<f4'):
            np.asarray(x,dtype=dtype).tofile(stream)
        def xyz(p):
            return p[..., [1,0,2]]*.1
        ring=z['rings'][1] if 'rings' in z else np.empty(0,'i')
        h=len(z['top'])
        n=len(z['frame'])
        write([0x35425054,z['garment_mm'].shape[1],len(z['faces']),h,len(z['band']),
               len(ring),len(z['skin_ids']),n,z['n']],'<i4')
        write([z['flat']*.1,z['delta'].sum()*.1 if len(ring) else 0.])
        for a in (z['faces'],z['top'],z['band'],ring,z['skin_ids']):
            write(a,'<i4')
        ctrl=np.dtype([('id','<i4'),('bary','<f4',3),('surface','<f4',3),('gap','<f4'),('inward','<f4')])
        assert ctrl.itemsize==36
        # Equal sectors use indices on the upper cut, which need not be evenly spaced.
        cfg=json.loads((result.parent.parent/result.stem/'case.json').read_text())
        g=np.load(matrix/cfg['body']/(cfg['code']+'.npz'))
        _,u=edge(g,0)
        flat=np.add.reduceat(np.diff(u),np.arange(8)*h//8)
        for i,k in enumerate(z['frame']):
            write(k,'<i4')
            p=z['garment_mm'][i]
            length=norm(p[ring]-np.roll(p[ring],1,0)).sum() if len(ring) else 0.
            write([z['sector_mm'][i].sum()*.1,length*.1])
            write(xyz(p))
            write(xyz(z['skin_delta_mm'][i]))
            write((z['sector_mm'][i]-flat)*.1)
            w=z['thread'][i]
            write(w if len(w) else np.zeros(8),'<i4')
            pos=z['belt_u_mm'][i]
            write(np.nan_to_num(pos*.1,nan=-1.) if len(pos) else np.full(8,-1.))
            rec=np.empty(len(z['band']),ctrl)
            rec['id']=z['support_tri'][i]
            rec['bary']=z['support_weights'][i]
            rec['surface']=xyz(z['contact_mm'][i])
            rec['gap']=z['gap_mm'][i]*.1
            rec['inward']=z['pressure_proxy_mm'][i]*.1
            rec.tofile(stream)
    return n


if __name__=='__main__':
    src,out=map(Path,sys.argv[1:])
    out.mkdir()
    items=sorted(src.glob('*.npz'))
    assert items
    count=sum(encode(p,out) for p in items)
    print('TRP_WAIST_READ cases=%d frames=%d'%(len(items),count))
