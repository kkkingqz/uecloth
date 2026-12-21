"""Separate changes in stature and garment length. Replay the same cage and weights."""
import sys
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
import json
import numpy as np
from study import load, Geometry, material_cases, check, CODES, BODIES, save


def anchored(g, translated, on_cage, support):
    rigid = translated + np.median((on_cage-translated)[support],axis=0)
    height = on_cage.copy()
    height[:,2] = rigid[:,2]
    # An intentionally simple release at the old design boundary for comparison.
    loose = height+(rigid-height)*g['design_free'][:,None]
    return dict(rigid=rigid,height=height,loose=loose)


def run(code,body,folder,lib,patterns,matrix,rigs,basis,materials,prior):
    info,g,f,free,dressed,actual = load(code,patterns,matrix,rigs,basis)
    geo = Geometry(lib,f,g)
    rib = json.loads(materials.read_text())['fabrics']['rib']['stretch_pct']
    cases = material_cases(g,info,rib)
    groups = info['supports']
    ids = np.unique(np.concatenate([v for k,v in groups.items() if k!='underband']))
    assert len(ids)
    # Read each single-donor prediction, before correction, from the main experiment.
    import csv
    with (prior/(code+'_'+body+'.csv')).open() as stream:
        records = list(csv.DictReader(stream))
    raw = float(records[0]['raw_weight']) if records[0]['raw_weight'] else None
    with np.load(prior/(code+'_'+body+'.npz')) as packed:
        index = {a[1]:i for i,a in enumerate(packed['keys']) if a[0]=='cage'}
        assert body not in index and not (code=='W49' and 'B' in index)
        outputs = [anchored(g,actual[k],packed['xyz_mm'][i].astype(float),ids)
                   for k,i in index.items()]
    states = {}
    for label in outputs[0]:
        base = outputs[0][label]
        if len(outputs)==2:
            w = np.clip(raw,0.,1.)
            base = (1-w)*base+w*outputs[1][label]
        states[(label,''.join(index),'none')] = base
        for name in ('clearance','catalog'):
            states[(label+'_adjust',''.join(index),name)] = geo.correct(free[body],base,cases[name])
    rows = check(geo,g,info,body,free[body],dressed[body],actual[body],states,raw,cases,folder)
    print(code,body,len(rows),flush=True)
    return rows


if __name__=='__main__':
    args = list(map(Path,sys.argv[1:]))
    with ProcessPoolExecutor(max_workers=15) as pool:
        jobs=[pool.submit(run,c,b,*args) for c in CODES for b in BODIES]
        rows=[r for j in jobs for r in j.result()]
    save(args[0]/'cases.csv',rows)
