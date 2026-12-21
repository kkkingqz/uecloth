"""Change only working ratios on the same transferred starting garment."""
import csv
import ctypes as ct
import json
import sys
from pathlib import Path
import numpy as np
from compare import plans, Geometry, Binding, anchored, inspect
from measures import item, profile, save, norm, NAMES
from study import material_cases, strain


def main(out,direct,matrix,patterns,materials,dest):
    dest.mkdir()
    rib=json.loads(materials.read_text())['fabrics']['rib']['stretch_pct']
    with (out/'bodies.csv').open() as stream:
        metrics={r['body']:{k:float(v) for k,v in r.items() if k!='body'} for r in csv.DictReader(stream)}
    locator=ct.CDLL(str(out/'locate.so')).locate_pairs
    i=np.ctypeslib.ndpointer(np.int32,flags='C_CONTIGUOUS')
    d=np.ctypeslib.ndpointer(np.float64,flags='C_CONTIGUOUS')
    locator.argtypes=[ct.c_int,i,d,ct.c_int,i,d,ct.c_int,i]
    locator.restype=ct.c_int
    rows=[]
    with (out/'direct.csv').open() as stream:
        todo=[(r['code'],r['body']) for r in csv.DictReader(stream) if r['seconds']]
    assert len(todo)==7
    for code,b in todo:
        g,info=item(patterns,code)
        r=profile(b,matrix,direct)
        x=np.ascontiguousarray(r['vertices_cm'],float)*10
        geo=Geometry(out/'geometry.so',r['faces'],g)
        support=np.unique(np.concatenate([v for k,v in info['supports'].items() if k!='underband']))
        valid=[a for a in NAMES[:3] if (code,a)!=('W49','B')]
        t=next(t for t in plans(code,b,valid,metrics) if t['method']=='shape2')
        def mapped(name):
            with np.load(out/'states'/f'{code}_{name}.npz') as z:
                y=z['cloth']
                cage=Binding(geo,z['skin'],y).apply(x)['cage']
            return anchored(g,y,cage,support)['loose']
        p=(1-t['weight'])*mapped(t['a'])+t['weight']*mapped(t['b'])
        cases=material_cases(g,info,rib)
        with np.load(out/'primary'/f'{code}_{b}_shape2_loose.npz') as z:
            catalog=z['xyz_mm']
        for name in ('catalog','rib','test2'):
            limits=cases[name]
            _,y,_=inspect(locator,geo,x,geo.correct(x,p,limits))
            if np.array_equal(limits,cases['catalog']):
                np.testing.assert_array_equal(y,catalog)
            ratio=strain(g,y)
            pairs=geo.pairs(x,[y])[0]
            row=dict(code=code,body=b,setting=name,mean_move_mm=norm(y-catalog).mean(),
                     support_dz_mm=np.median(y[support,2]-catalog[support,2]),
                     contact=pairs[0],self=pairs[1],
                     over_pct=100*np.average((ratio>limits).any(1),weights=g['area_mm2']))
            for axis,k in enumerate(('warp','weft','bias1','bias2')):
                row['p95_'+k]=np.percentile(ratio[:,axis],95)
            rows.append(row)
            np.savez(dest/f'{code}_{b}_{name}.npz',xyz_mm=y,ratios=ratio,work_ratio=limits)
    save(dest/'fabrics.csv',rows)


if __name__=='__main__':
    main(*map(Path,sys.argv[1:]))
