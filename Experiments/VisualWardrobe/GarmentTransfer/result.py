"""Read the final candidate, recheck the saved mesh and export compact measurements."""
from pathlib import Path
import sys
import json
import numpy as np

METHODS=('height_adjust','loose_adjust')


def candidate(run,code,body,method='loose_adjust'):
    if body=='B' and code=='W49':
        raise ValueError('negative control only: W49 dropped on B')
    if method not in METHODS:
        raise ValueError(method)
    key=f'{code}_{body}'
    folder=run/'interiors/primary'
    edit=folder/f'{key}_{method}.npz'
    # Absence of an edit is acceptable only when the audit saw no hits.
    import csv
    with (folder/'points.csv').open() as stream:
        row,=[r for r in csv.DictReader(stream)
              if (r['code'],r['body'],r['method'])==(code,body,method)]
    fields=('xyz_mm','gap_mm','zone','ratios')
    if int(row['pairs']):
        with np.load(edit) as z:
            return {k:z[k] for k in fields}
    with np.load(run/'anchors/primary'/(key+'.npz')) as z:
        i,=np.flatnonzero((z['keys'][:,0]==method)&(z['keys'][:,2]=='catalog'))
        return {k:z[k][i] for k in fields}


if __name__=='__main__':
    from study import load, Geometry, material_cases, check, CODES, BODIES, save
    run,patterns,matrix,rigs,basis,materials,folder=map(Path,sys.argv[1:])
    rows=[]
    for code in CODES:
        info,g,f,free,dressed,truth=load(code,patterns,matrix,rigs,basis)
        geo=Geometry(run/'geometry.so',f,g)
        cases=material_cases(g,info,json.loads(materials.read_text())['fabrics']['rib']['stretch_pct'])
        for b in BODIES:
            if b=='B' and code=='W49':
                try:
                    candidate(run,code,b)
                except ValueError:
                    continue
                raise AssertionError('lost support treated as valid')
            states={}
            for k in METHODS:
                z=candidate(run,code,b,k)
                assert z['ratios'].shape==(len(g['f']),4)
                with np.load(run/'anchors/primary'/f'{code}_{b}.npz') as data:
                    names,=data['keys'][(data['keys'][:,0]==k)&(data['keys'][:,2]=='catalog')]
                states[k,names[1],'catalog']=z['xyz_mm'].astype(float)
            r=check(geo,g,info,b,free[b],dressed[b],truth[b],states,None,cases,folder)
            rows.extend(r[1:])
    assert len(rows)==28
    save(folder/'final.csv',rows)
