"""Repeat the V04.4 local repair on a copy of a rejected open state."""
import sys, shutil, json, csv
from pathlib import Path
import numpy as np
from inputs import Geometry, item, previous, sew_paths, contour_lengths, save
from static_fit import constrain, describe
from FitCapacity.support import repair
from package_io import Package
from placement import control


def run(root,b):
    src=root/'oriented'/b/'static'
    dst=root/'repaired'/b/'static'
    dst.mkdir(parents=True)
    for path in src.glob('*_press.*'):
        shutil.copyfile(path,dst/path.name)
    stem='W13_'+b+'_none'
    g,info=item(root/'primary','W13')
    geo=Geometry(previous/'geometry.so',Package(control/b/'fit/package').get('body')['faces'],g)
    s=np.array(info['supports']['waistband'])
    ref=contour_lengths(sew_paths(g,info),np.load(src/'seed.npy')[g['labels']])
    first,=list(csv.DictReader((src/(stem+'.csv')).open()))
    assert first['ok']=='0' and int(first['contact']) and float(first['peak_cap'])<=1
    assert int(first['new_skin'])==int(first['reserve'])==0
    data=dict(np.load(src/(stem+'.npz')))
    x,cap,work=data['skin_mm'],data['hard_ratio'],data['work_ratio']
    trace=[]
    v=constrain(geo,x,repair(geo,x,data['open_xyz_mm']),cap,trace)
    rows=[]
    for step in ('open','return'):
        if step=='return':
            v=repair(geo,x,geo.correct(x,v,work))
        v=constrain(geo,x,v,cap,trace)
        check,arr=describe(g,info,geo,x,s,v,work,cap,ref)
        ok=int(check['clear'] and check['peak_cap']<=1)
        rows.append(dict(first,**check,step=step,ok=ok,status='repair',work_move_mm='',
                         solve_s=sum(t[-1] for t in trace)))
        save(dst/(stem+'.csv'),rows)
        (dst/(stem+'.json')).write_text(json.dumps(trace))
        print(step,check,flush=True)
        if not ok:
            raise ValueError('repair failed')
        data.update({step+'_'+k:value for k,value in arr.items()})
        trace=[]
    np.savez_compressed(dst/(stem+'.npz'),**data)


if __name__=='__main__':
    run(Path(sys.argv[1]),sys.argv[2])
