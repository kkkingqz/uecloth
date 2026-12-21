"""V04.3 sparse states. Only neutral dimensions and the library enter selection."""
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations
from pathlib import Path
import csv
import ctypes as ct
import hashlib
import sys
import time
import numpy as np
from measures import CODES, NAMES, profile, item, save, norm, contour_lengths, sew_paths
from transfer import Geometry, Binding
from anchors import anchored
from interiors import inspect
from fit_inputs import strain


def groups(code):
    if code in ('W44','W49'):
        return {'girth':['waist_path','hips'],'shape':['waist_width','waist_depth','hips_width','hips_depth'],
                'vertical':['rise']}
    values = {'girth':['bust'],'shoulder':['shoulders','neck_arm'],
              'arm':['prox_arm'],'diagonal':['diag'],'vertical':['shoulder_waist'],
              'shape':['bust_width','bust_depth']}
    if code!='W09':
        values['girth'].append('waist')
    if code=='W30':
        values['girth'].append('hips')
        values['vertical'].append('rise')
    return values


def plans(code,body,available,measure):
    specs=groups(code)
    first=specs['girth'][0]
    # Relative length errors, equal total weight per group.
    def project(donors,features):
        def v(name):
            return np.array([np.log(measure[name][key])/np.sqrt(len(keys))
                             for keys in features.values() for key in keys])
        target=v(body)
        best=None
        for a,b in combinations(donors,2) if len(donors)>1 else [(donors[0],donors[0])]:
            x=v(a)
            d=v(b)-x
            u=float((target-x)@d/(d@d)) if d@d>1e-20 else 0.
            w=np.clip(u,0.,1.)
            err=norm(x+w*d-target)/np.sqrt(len(features))
            if best is None or err<best[0]:
                best=err,a,b,u,w
        return best
    def row(label,names,features):
        err,a,b,u,w=project(names,features)
        return dict(method=label,library='+'.join(names),a=a,b=b,raw=u,weight=w,miss=err)
    assert body not in available
    span=sorted(available,key=lambda b:measure[b][first])
    pair=[span[0],span[-1]] if len(span)>1 else span
    yield row('one',[available[0]],specs)
    closest=min(available,key=lambda k:project([k],specs)[0])
    yield row('nearest',[closest],specs)
    yield row('girth2',pair,{'main':[first]})
    yield row('shape2',pair,specs)
    best=row('all',available,specs)
    yield best
    # Compare segment selection to the actual convex interior for three donors.
    if len(available)==3:
        def vec(name):
            return np.array([np.log(measure[name][key])/np.sqrt(len(group))
                             for group in specs.values() for key in group])
        i,j,k=available
        m=np.column_stack([vec(j)-vec(i),vec(k)-vec(i)])
        delta=vec(body)-vec(i)
        w,z=np.linalg.lstsq(m,delta,rcond=None)[0]
        if min(w,z,1-w-z)>=0:
            yield dict(method='triangle',library='+'.join(available),a=i,b=j,raw=w,weight=w,
                       miss=norm(m@[w,z]-delta)/np.sqrt(len(specs)),c=k,third=z)
        else:
            yield dict(best,method='triangle')
    for k in specs:
        yield row('omit_'+k,available,{a:s for a,s in specs.items() if a!=k})
    if body in ('Wide','Deep'):
        yield row('with_mid',available+['Mid'],specs)


def assess(geo,g,info,paths,support,truth,reference,skin,y):
    f=geo.t
    near=abs(geo.closest(truth,y,f)[0])
    back=abs(geo.closest(y,truth,f)[0])
    dist=norm(y-truth)
    rim=np.unique(g['labels'][info['contours'].get('underband.bottom',info['contours']['front.hem'])])
    stretch=strain(g,y)
    area=np.average((stretch>g['work_ratio']).any(1),weights=g['area_mm2'])*100
    lengths=contour_lengths(paths,y[g['labels']])
    pair=geo.pairs(skin,[y])[0]
    def error(tag):
        diff=[abs(v-reference[k]) for k,v in lengths.items() if k.startswith(tag)]
        return np.mean(diff) if diff else ''
    return dict(surface=.5*(near.mean()+back.mean()),points=dist.mean(),
                support_z=np.median(y[support,2]-truth[support,2]),rim_z=np.median(y[rim,2]-truth[rim,2]),
                armhole=error('armhole'),diagonal=error('front_diagonal'),shoulder=error('shoulder'),
                belt=error('belt'),underband=error('underband'),side=error('side'),
                contact=pair[0],self=pair[1],over_pct=area,peak=stretch.max())


def run(code,b,dest,matrix,direct,patterns,lib,locator,samples,quick=False):
    started=time.monotonic()
    with (dest.parent/'bodies.csv').open() as f:
        metrics={r['body']:{k:float(v) for k,v in r.items() if k!='body'} for r in csv.DictReader(f)}
    g,info=item(patterns,code)
    r=profile(b,matrix,direct)
    x=np.ascontiguousarray(r['vertices_cm'],float)*10
    geo=Geometry(lib,r['faces'],g)
    locator=ct.CDLL(str(locator)).locate_pairs
    I=np.ctypeslib.ndpointer(np.int32,flags='C_CONTIGUOUS')
    D=np.ctypeslib.ndpointer(np.float64,flags='C_CONTIGUOUS')
    locator.argtypes=[ct.c_int,I,D,ct.c_int,I,D,ct.c_int,I]
    locator.restype=ct.c_int
    support=np.unique(np.concatenate([v for k,v in info['supports'].items() if k!='underband']))
    valid=[a for a in NAMES[:3] if a!=b and (code,a)!=('W49','B')]
    tests=list(plans(code,b,valid,metrics))
    for t in tests:
        t.setdefault('c','')
        t.setdefault('third',0.)
    donors=dict.fromkeys(a for t in tests for a in [t['a'],t['b'],t['c']] if a)
    assert b not in donors
    estimates={}
    skirt=code in ('W44','W49')
    for a in donors:
        with np.load(samples/f'{code}_{a}.npz') as donor:
            y=donor['cloth']
            link=Binding(geo,donor['skin'],y)
        cage=link.apply(x)['cage']
        loose=anchored(g,y,cage,support)['loose']
        estimates[a]={'loose':loose,'cage':cage}
        if skirt:
            # Keep the donor's observed height relative to its own waist landmark.
            level=loose.copy()
            level[:,2]=y[:,2]+metrics[b]['waist_z']-metrics[a]['waist_z']
            estimates[a]['waist']=level
    # Read the target garment only for measurement. Never feed back the error.
    truth=np.load(samples/f'{code}_{b}.npz')['cloth']
    paths=sew_paths(g,info)
    refs=contour_lengths(paths,truth[g['labels']])
    cache={}; rows=[]; ready={}
    for t in tests:
        for mode in (['loose','cage','waist'] if skirt and t['method']=='all' else ['loose']):
            a,c,w=t['a'],t['b'],t['weight']
            p=(1-w-t['third'])*estimates[a][mode]+w*estimates[c][mode]
            if t['third']:
                p+=t['third']*estimates[t['c']][mode]
            key=hashlib.sha256(p.tobytes()).hexdigest()
            if key not in cache:
                cache[key]={'raw':assess(geo,g,info,paths,support,truth,refs,x,p)}
            stages=['raw']
            if not t['method'].startswith('omit_') and not quick:
                stages+=['corrected']
                if 'corrected' not in cache[key]:
                    q=geo.correct(x,p,g['work_ratio'])
                    _,z,_=inspect(locator,geo,x,q)
                    cache[key]['corrected']=assess(geo,g,info,paths,support,truth,refs,x,z)
                    ready[key]=z
                if t['method'] in ('all','with_mid','triangle','shape2'):
                    z=ready[key]
                    np.savez(dest/f"{code}_{b}_{t['method']}_{mode}.npz",xyz_mm=z,ratios=strain(g,z),
                             gap_mm=geo.closest(x,z)[0])
            for stage in stages:
                row=dict(code=code,body=b,group='new' if b not in NAMES[:3] else 'legacy',
                         mode=mode,stage=stage,**t,**cache[key][stage])
                rows.append({k:round(float(v),7) if isinstance(v,(float,np.floating)) else v for k,v in row.items()})
    print(code,b,len(rows),len(cache),len(ready),round(time.monotonic()-started,3),flush=True)
    save(dest/(code+'_'+b+'.csv'),rows)
    return rows


if __name__=='__main__':
    args=list(map(Path,sys.argv[1:]))
    dest=args[0]
    dest.mkdir()
    with (args[-1]/'direct.csv').open() as f:
        refs=list(csv.DictReader(f))
    todo=[(r['code'],r['body']) for r in refs if (r['code'],r['body'])!=('W49','B')]
    with ProcessPoolExecutor(max_workers=5) as pool:
        jobs=[pool.submit(run,k,b,*args) for k,b in todo]
        result=[row for job in jobs for row in job.result()]
    save(dest/'comparison.csv',result)
