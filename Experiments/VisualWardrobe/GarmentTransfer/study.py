"""Leave one body out. Only evaluation sees its paired Houdini recording."""
import csv
import hashlib
import json
from pathlib import Path
import sys
import time
from concurrent.futures import ProcessPoolExecutor
import numpy as np

from transfer import Binding, Geometry, norm, project_weight
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'PatternResource'))
from fit_inputs import limits, strain, refine_contact

CODES = ('W09','W21','W30','W44','W49')
BODIES = 'SBT'


def save(path,rows):
    with path.open('w') as file:
        table = csv.DictWriter(file,fieldnames=list(rows[0]),lineterminator='\n')
        table.writeheader()
        table.writerows(rows)


def load(code, patterns, matrix, rigs, basis):
    folder = patterns/code
    info = json.loads((folder/'pattern.json').read_text())
    with np.load(folder/'pattern.npz') as src:
        g = dict(src)
    assert info['size']=='L'
    free, dressed, actual = {},{},{}
    with (patterns/'stand.csv').open() as fh:
        checks = {r['body']:r for r in csv.DictReader(fh) if r['code']==code}
    for body in BODIES:
        with np.load(rigs/body/'rig.npz') as r, np.load(basis/body/'basis.npz') as b:
            x = r['vertices_cm'].astype(float)*10
            x[b['ids']] += b['stand']
            free[body] = np.ascontiguousarray(x)
            if body=='S':
                faces = np.ascontiguousarray(r['faces'],'i')
            np.testing.assert_array_equal(r['faces'],faces)
            with np.load(matrix/body/'rig.npz') as archive:
                for name in ('faces','vertices_cm'):
                    np.testing.assert_array_equal(r[name],archive[name])
        for part,field,store in [('body','skin',dressed),('cloth','xyz',actual)]:
            old = checks[body]
            raw = np.load(matrix/body/'block0'/code/(part+'.npy'),mmap_mode='r')[int(old['stand_frame'])]
            assert hashlib.sha256(raw.tobytes()).hexdigest()==old['stand_'+field+'_sha256']
            store[body] = np.ascontiguousarray(raw,float)*1000.
        assert free[body].shape==dressed[body].shape==(68558,3)
        assert actual[body].shape==(len(g['mass']),3)
    return info,g,faces,free,dressed,actual


def predict(geo, bindings, free, target, material):
    # The failed B/W49 is never present in bindings. No target fit here.
    assert target not in bindings
    x = free[target]
    donors = list(bindings)
    states = {}
    def add(label,source,p,profile='none'):
        states[(label,source,profile)] = p
    transfers = []
    for name, bind in bindings.items():
        data = bind.apply(x)
        transfers.append(data)
        for method,p in data.items():
            add(method,name,p)
    raw = None
    if len(donors)==2:
        a,b = donors
        raw = project_weight(free[a],free[b],x,list(bindings.values()))
        weight = np.clip(raw,0.,1.)
        def mix(first,second):
            return first*(1-weight)+second*weight
        add('raw_mix',a+b,mix(bindings[a].cloth,bindings[b].cloth))
        add('bary_half',a+b,.5*(transfers[0]['bary']+transfers[1]['bary']))
        initial = {m:mix(transfers[0][m],transfers[1][m]) for m in transfers[0]}
    else:
        initial = transfers[0]
    for method,p in initial.items():
        add(method+'_mix',''.join(donors),p)
    for method in ('bary','cage','idw'):
        for profile,ratio in material.items():
            q = geo.correct(x,initial[method],ratio)
            add(method+'_adjust',''.join(donors),q,profile)
    return states,raw


def material_cases(g,info,rib):
    example = {name:dict(warp=1.02,weft=1.02,bias=1.02) for name in info['materials']}
    fixed = limits(g,dict(info,hard_max_ratio=example))
    row = 1+np.array([rib[k] for k in ('warp','weft','bias','bias')])/100.
    return dict(clearance=None,catalog=limits(g,info,working=True),
                rib=np.broadcast_to(row,fixed.shape),test2=fixed)


def classes(g,rule,gap):
    fixed,w = refine_contact(g,rule,np.abs(gap))
    return np.where(fixed,0,np.where(w<1,1,2)).astype('u1')


def check(geo,g,info,body,skin,loaded,truth,states,raw,materials,out):
    code = info['code']
    negative = body=='B' and code=='W49'
    ref = ('direct',body,'none')
    candidates = {ref:truth,**states}
    p = np.stack(list(candidates.values()))
    same = geo.pairs(skin,p)
    original = geo.pairs(loaded,[truth])[0]
    gap = geo.closest(skin,p)[0].reshape(len(p),-1)
    signed = geo.closest(loaded,truth)[0]
    distance = abs(geo.closest(truth,p,geo.t)[0].reshape(len(p),-1))
    zone0 = classes(g,info['contact_candidate'],signed)
    support = np.flatnonzero(g['support_distance_mm']==0)
    area = g['area_mm2']
    rim = np.unique(g['labels'][np.concatenate([v for k,v in info['contours'].items()
                                              if k.endswith('.hem') or k=='underband.bottom'])])
    rows, matrices, masks = [],[],[]
    # Two independent rest metrics at each sewn edge.
    pairs = g['seam_pairs']
    a,b = pairs[:,1:3],pairs[:,3:5]
    rest = np.column_stack([norm(g['uv'][t[:,0]]-g['uv'][t[:,1]]) for t in (a,b)])
    seam = g['labels'][a]
    for i,(method,source,profile) in enumerate(candidates):
        y = p[i]
        disp = norm(y-truth)
        dist = gap[i]
        s = strain(g,y)
        matrices.append(s)
        zone = classes(g,info['contact_candidate'],dist)
        masks.append(zone)
        stretch = norm(y[seam[:,0]]-y[seam[:,1]])[:,None]/rest
        reverse = abs(geo.closest(y,truth,geo.t)[0])
        symmetric = .5*(reverse.mean()+distance[i].mean())
        row = dict(code=code,body=body,negative=int(negative),method=method,source=source,profile=profile,
                   raw_weight=raw if raw is not None else '',weight=np.clip(raw,0,1) if raw is not None else '',
                   symmetric_mm=symmetric,surface_mean_mm=distance[i].mean(),surface_p95_mm=np.percentile(distance[i],95),
                   point_mean_mm=disp.mean(),point_p95_mm=np.percentile(disp,95),
                   rim_mm=disp[rim].mean(),rim_z_mm=np.median(y[rim,2]-truth[rim,2]),
                   support_mm=disp[support].mean(),support_z_mm=np.median(y[support,2]-truth[support,2]),
                   support_gap_mm=np.median(abs(dist[support])),
                   contact=same[i,0],self=same[i,1],added_contact=same[i,2],added_self=same[i,3],
                   contact_dressed=original[0],self_dressed=original[1],
                   near5=(abs(dist)<=5).sum(),inside_nodes=(dist<0).sum(),deep_mm=max(0.,-dist.min()),
                   zone_changes=(zone!=zone0).sum(),zone_vs_free=(zone!=masks[0]).sum(),
                   seam_a_peak=stretch[:,0].max(),seam_b_peak=stretch[:,1].max(),
                   over_work_pct=100*area[(s>g['work_ratio']).any(1)].sum()/area.sum(),
                   over_2pct_area=100*area[(s>1.02).any(1)].sum()/area.sum(),
                   over_rib_pct=100*area[(s>materials['rib']).any(1)].sum()/area.sum(),
                   peak_ratio=s.max(),peak_work_factor=(s/g['work_ratio']).max())
        for k,name in enumerate(('warp','weft','bias_pos','bias_neg')):
            row[name+'_p95']=np.percentile(s[:,k],95)
        rows.append({k:round(float(v),7) if isinstance(v,(float,np.floating)) else v for k,v in row.items()})
    np.savez(out/(code+'_'+body+'.npz'),keys=np.array(list(candidates)),xyz_mm=p.astype('f'),
             gap_mm=gap.astype('f'),zone=np.stack(masks),ratios=np.stack(matrices).astype('f'),
             ref_gap_mm=signed.astype('f'),ref_zone=zone0)
    return rows


def run(code,body,folder,lib,patterns,matrix,rigs,basis,materials):
    info,g,f,free,dressed,actual = load(code,patterns,matrix,rigs,basis)
    geo = Geometry(lib,f,g)
    fabric = json.loads(materials.read_text())['fabrics']['rib']['stretch_pct']
    cases = material_cases(g,info,fabric)
    valid = [b for b in BODIES if b!=body and (code,b)!=('W49','B')]
    start = time.monotonic()
    donors = {b:Binding(geo,dressed[b],actual[b]) for b in valid}
    bind = time.monotonic()-start
    start = time.monotonic()
    states,raw = predict(geo,donors,free,body,cases)
    mid = time.monotonic()
    result = check(geo,g,info,body,free[body],dressed[body],actual[body],states,raw,cases,folder)
    print(code,body,len(result),'bind',round(bind,3),'transfer',round(mid-start,3),'check',round(time.monotonic()-mid,3),flush=True)
    save(folder/(code+'_'+body+'.csv'),result)
    return result


if __name__=='__main__':
    args = list(map(Path,sys.argv[1:]))
    with ProcessPoolExecutor(max_workers=15) as pool:
        jobs=[pool.submit(run,c,b,*args) for c in CODES for b in BODIES]
        rows=[r for j in jobs for r in j.result()]
    save(args[0]/'cases.csv',rows)
