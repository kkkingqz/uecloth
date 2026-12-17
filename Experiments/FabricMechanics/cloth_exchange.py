"""01.8.0, local experiment only. NumPy interchange independent of UE and Newton."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

import numpy as np


VERSION = 'trp.fabric.01.8.v1'
SPACE = 'RH:X,-Y,Z'
UNITS = 'm,kg,s,N'
OUTCOMES = ('complete', 'unsupported', 'timeout', 'solver_error', 'invalid_start')
FIELDS = {
    'build_m', 'start_m', 'velocity_m_s', 'mass_kg', 'tri', 'uv_m', 'uv_tri',
    'uv_node', 'panel', 'seam_pairs', 'cap', 'mix_b', 'time_s', 'force_N',
    'load_weights', 'pins', 'pin_target_m', 'rail', 'probe', 'gravity_m_s2',
    'body_tri', 'body_m',
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def canonical(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False,
                      separators=(',', ':')).encode()


def digest(meta, arrays):
    # Independent of npz timestamps, compression and dictionary order.
    h = hashlib.sha256(canonical(meta))
    for key, value in sorted(arrays.items()):
        h.update(canonical([key, value.dtype.str, value.shape]))
        h.update(value.tobytes(order='C'))
    return h.hexdigest()


def save(folder, meta, arrays):
    validate(meta, arrays)
    fingerprint = digest(meta, arrays)
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=False)
    np.savez_compressed(folder/'data.npz', **arrays)
    (folder/'manifest.json').write_text(json.dumps(dict(meta, sha256=fingerprint),
                                                   ensure_ascii=False, indent=2, allow_nan=False)+'\n')
    return fingerprint


def load(folder):
    folder = Path(folder)
    meta = json.loads((folder/'manifest.json').read_text())
    expected = meta.pop('sha256')
    with np.load(folder/'data.npz', allow_pickle=False) as data:
        arrays = dict(data)
    require(digest(meta, arrays)==expected, 'changed manifest or arrays')
    validate(meta, arrays)
    return meta, arrays


def validate(meta, a):
    require(meta['version']==VERSION and meta['space']==SPACE and meta['units']==UNITS,
            'unknown schema, coordinates or units')
    for k,v in a.items():
        require(v.dtype.str in ('<f8','<i4') and np.isfinite(v).all(), f'invalid array {k}')
    if meta['kind']=='result':
        require(isinstance(meta['settings'],dict), 'missing solver settings')
        require(meta['status'] in OUTCOMES and all(meta[k] for k in
                ('solver','revision','device','scene_sha256')), 'invalid result header')
        if meta['status']!='complete':
            require(not a and meta['reason'], 'failed result needs a reason and no trajectory')
            return
        require({'time_s','position_m'} <= a.keys() <= {
            'time_s','position_m','step_s','reaction_N','penetration_m','self_pairs'},
            'missing or unknown output')
        times = a['time_s']
        require(times.ndim==1 and len(times)>1 and times[0]==0 and np.all(np.diff(times)>0),
                'result must start at zero and advance')
        require(a['position_m'].ndim==3 and a['position_m'].shape[::2]==(len(times),3),
                'position shape')
        for k in a.keys()-{'time_s','position_m'}:
            shape = (len(times)-1,3) if k=='reaction_N' else (len(times)-1,)
            require(a[k].shape==shape and (k=='reaction_N' or np.all(a[k]>=0)), k)
        for k,v in a.items():
            require(v.dtype.str==('<i4' if k=='self_pairs' else '<f8'), k)
        return
    require(meta['kind']=='scene' and set(a)==FIELDS, 'invalid scene fields')
    require(meta['fixture'] in ('pull','slide','crush','rest') and
            meta['material_axes']==['weft','warp'], 'fixture or material axes')
    require(meta['density_kg_m2']>0 and all(v>=0 for v in meta['contact'].values()) and
            set(meta['panels'])<=meta['chaos']['spring_weft_warp_bias'].keys(), 'material')
    bounds = meta['abs_green_limits']
    if bounds is not None:
        require(len(bounds)==3 and all(v>0 for v in bounds), 'material limits')
    n,t,p = len(a['start_m']),len(a['tri']),len(a['uv_m'])
    frames = len(a['time_s'])-1
    require(min(n,t,p,frames)>0 and meta['substeps']>0 and meta['hz']>0, 'empty scene')
    def check(key, shape, upper=None):
        value = a[key]
        require(value.shape==shape, key+' shape')
        if upper is not None:
            require(value.dtype.str=='<i4' and np.all((value>=0)&(value<upper)), key+' index')
        else:
            require(value.dtype.str=='<f8', key+' type')
    for k in ('build_m','start_m','velocity_m_s'):
        check(k,(n,3))
    check('tri',(t,3),n)
    check('uv_m',(p,2))
    check('uv_tri',(t,3),p)
    check('uv_node',(p,),n)
    check('panel',(t,),len(meta['panels']))
    check('seam_pairs',(len(a['seam_pairs']),2),p)
    check('cap',(t,))
    for k in ('load_weights','mix_b','mass_kg'):
        check(k,(n,))
    require((a['mass_kg']>0).all() and ((a['mix_b']>=0)&(a['mix_b']<=1)).all()
            and (a['cap']>0).all(), 'mass, mixture or cap')
    require(len(np.unique(a['tri']))==n and len(np.unique(a['uv_tri']))==p and
            np.array_equal(a['uv_node'][a['uv_tri']],a['tri']), 'corner mismatch')
    uv = a['uv_m'][a['uv_tri']]
    require(np.all(np.linalg.det(uv[:,1:]-uv[:,:1])>0), 'panel winding or area')
    expected_mass = meta['density_kg_m2']*np.linalg.det(uv[:,1:]-uv[:,:1]).sum()/2
    require(np.isclose(a['mass_kg'].sum(),expected_mass,atol=0,rtol=5e-6), 'pattern mass')
    for k in ('build_m','start_m'):
        q = a[k][a['tri']]
        require(np.all(np.linalg.norm(np.cross(q[:,1]-q[:,0],q[:,2]-q[:,0]),axis=1)>0),
                k+' degenerate')
    pairs = a['seam_pairs']
    shared = np.flatnonzero(np.bincount(a['uv_node'])>1)
    require(len(pairs)==len(shared) and p==n+len(shared), 'incomplete welded seam')
    if len(pairs):
        left,right = a['uv_node'][pairs].T
        require(np.array_equal(left,right) and np.array_equal(np.sort(left),shared)
                and len(np.unique(pairs))==2*len(shared), 'seam correspondence')
        for panel,chain in enumerate(pairs.T):
            faces = a['uv_tri'][a['panel']==panel]
            edges = {tuple(sorted((i,j))) for f in faces for i,j in zip(f,np.roll(f,1))}
            require(all(tuple(sorted(e)) in edges for e in zip(chain,chain[1:])), 'seam order')
    check('time_s',(frames+1,))
    require(np.allclose(a['time_s'],np.arange(frames+1)/meta['hz'],atol=1e-12,rtol=0),
            'drive clock')
    for k in ('pins','rail','probe'):
        check(k,(len(a[k]),),n)
        require(len(np.unique(a[k]))==len(a[k]), 'duplicate '+k)
    check('pin_target_m',(frames+1,len(a['pins']),3))
    require(np.array_equal(a['start_m'][a['pins']],a['pin_target_m'][0]), 'initial pins')
    check('force_N',(frames,3))
    check('gravity_m_s2',(frames,3))
    w = a['load_weights']
    require((w>=0).all() and not w[a['pins']].any() and
            (abs(w.sum()-1)<1e-6 if a['force_N'].any() else not w.any()), 'force weights')
    require(len(a['probe'])>0 and (len(a['rail'])>0)==(meta['fixture']=='slide'),
            'missing probe or rail')
    if meta['fixture']!='crush':
        require(np.all(a['pin_target_m']==a['pin_target_m'][0]), 'stationary support')
    if meta['fixture'] in ('crush','rest'):
        require(not a['force_N'].any(), 'unexpected imposed force')
    if meta['fixture']=='pull':
        require(not a['force_N'][:,:2].any() and (a['force_N'][:,2]<=0).all(), 'pull direction')
    if len(a['rail']):
        require(np.array_equal(a['rail'],np.flatnonzero(w)) and
                not a['force_N'][:,1:].any(), 'rail load')
    check('body_m',(frames+1,a['body_m'].shape[1],3))
    check('body_tri',(len(a['body_tri']),3),a['body_m'].shape[1])
    require(bool(len(a['body_tri']))==bool(a['body_m'].shape[1]), 'missing collider geometry')


def step_inputs(a, frame, substep, count):
    """Zero-based. Hold forces over the interval, sample targets at its end."""
    require(0<=frame<len(a['force_N']) and 0<=substep<count, 'step index')
    def target(key):
        lo,hi = a[key][frame:frame+2]
        return lo+(hi-lo)*((substep+1)/count)
    forces = a['load_weights'][:,None]*a['force_N'][frame]
    return forces, a['gravity_m_s2'][frame], target('pin_target_m'), target('body_m')


def result(scene, solver, revision, device, settings, status='complete', reason=''):
    return dict(version=VERSION, space=SPACE, units=UNITS, kind='result', status=status,
                reason=reason, scene_sha256=digest(*scene), solver=solver, revision=revision,
                device=device, settings=settings)


def sample_indices(clock, times):
    idx = np.searchsorted(times,clock-1e-10)
    require(idx[-1]<len(times) and abs(times[-1]-clock[-1])<1e-10 and
            np.allclose(times[idx],clock,rtol=0,atol=1e-10), 'missing common time')
    return idx


def check_run(scene, run):
    validate(*scene)
    validate(*run)
    m,a = scene
    info,b = run
    require(m['kind']=='scene' and info['kind']=='result' and
            info['scene_sha256']==digest(m,a), 'wrong input for result')
    require(info['status']=='complete', 'no complete trajectory: '+info['status'])
    times,x = b['time_s'],b['position_m']
    idx = sample_indices(a['time_s'],times)
    require(x.shape[1:]==a['start_m'].shape and
            np.allclose(x[0],a['start_m'],rtol=0,atol=1e-7), 'wrong start')
    i = np.clip(np.searchsorted(a['time_s'],times)-1,0,len(idx)-2)
    u = ((times-a['time_s'][i])*m['hz'])[:,None,None]
    pins = a['pin_target_m']
    target = pins[i]+u*(pins[i+1]-pins[i])
    require(np.allclose(x[:,a['pins']],target,rtol=0,atol=1e-6), 'pin drift')
    if len(a['rail']):
        delta = x[:,a['rail']]-a['start_m'][a['rail']]
        require(np.max(abs(delta-delta[:,:1]*[1,0,0]))<1e-6, 'rail drift')
    return idx


def deformation(points, tri, uv):
    edges = points[...,tri[:,1:],:]-points[...,tri[:,:1],:]
    gradient = np.linalg.inv(uv[:,1:]-uv[:,:1]) @ edges
    gram = gradient @ gradient.swapaxes(-1,-2)
    u,v,c = gram[...,0,0],gram[...,1,1],gram[...,0,1]
    principal = np.sqrt((u+v+np.hypot(u-v,2*c))/2)-1
    return principal, np.sqrt(u)-1, np.sqrt(v)-1, c/2


def measure(scene, run):
    m,a = scene
    _,b = run
    common = check_run(scene,run)
    x,ts = b['position_m'],b['time_s']
    uv = a['uv_m'][a['uv_tri']]
    area = np.linalg.det(uv[:,1:]-uv[:,:1])
    area /= area.sum()
    curve = []
    bounds = m['abs_green_limits']
    fiber_areas = []
    for start in range(0,len(x),64):
        peak,u,v,s = deformation(x[start:start+64],a['tri'],uv)
        if bounds is not None:
            green = np.stack((u+u*u/2,v+v*v/2,s),axis=-1)
            outside = (abs(green)>=bounds).any(axis=-1)
            fiber_areas.extend((outside*area).sum(1)*100)
        curve.append(np.column_stack((peak.max(1)*100,peak.argmax(1),u.max(1)*100,u.min(1)*100,
                                      v.max(1)*100,v.min(1)*100,abs(s).max(1),
                                      ((peak>a['cap'])*area).sum(1)*100)))
    p = np.concatenate(curve)
    axis = [1,0,0] if m['fixture']=='slide' else [0,0,-1]
    delta = x[:,a['probe']]-x[0,a['probe']]
    response = (delta.mean(axis=1) @ axis)*1000
    if m['fixture']=='crush':
        response = abs(x[:,:,1]-a['build_m'][:,1]).max(axis=1)*1000
    series = dict(time_s=ts,peak_pct=p[:,0],face=p[:,1],weft_max_pct=p[:,2],
                  weft_min_pct=p[:,3],warp_max_pct=p[:,4],warp_min_pct=p[:,5],
                  abs_E12=p[:,6],over_area_pct=p[:,7],response_mm=response)
    if bounds is not None:
        series['fiber_boundary_or_outside_pct'] = np.array(fiber_areas)
    pairs = a['seam_pairs']
    if len(pairs):
        path = x[:,a['uv_node'][pairs[:,0]]]
        series['seam_mm'] = np.linalg.norm(np.diff(path,axis=1),axis=2).sum(1)*1000
    worst = 1+np.argmax(p[1:,0])
    data = dict(peak_pct=p[worst,0],peak_s=ts[worst],peak_face=int(p[worst,1]),
                initial_pct=p[0,0],frame_peak_pct=p[common[1:],0].max(),
                max_area_pct=p[1:,7].max(),over_ms=np.diff(ts)[p[1:,7]>0].sum()*1000,
                max_abs_E12=p[1:,6].max(),
                return_mm=np.linalg.norm(x[-1]-x[0],axis=1).max()*1000)
    data.update(weft_peak_pct=p[1:,2].max(),warp_peak_pct=p[1:,4].max())
    if 'step_s' in b:
        data.update(step_median_ms=np.median(b['step_s'])*1000,
                    step_p95_ms=np.percentile(b['step_s'],95)*1000)
    for k in ('penetration_m','self_pairs'):
        if k in b:
            data['max_'+k] = float(b[k].max())
            data[k+'_ms'] = np.diff(ts)[b[k]>0].sum()*1000
    if 'reaction_N' in b:
        data['max_reaction_N'] = np.linalg.norm(b['reaction_N'],axis=1).max()
    return data,series,common


def compare(scene, run, reference):
    # Comparison at exact frame ends. Internal peaks remain separate even
    # when the two solvers use different (possibly adaptive) substeps.
    left,a,i = measure(scene,run)
    right,b,j = measure(scene,reference)
    diff = run[1]['position_m'][i]-reference[1]['position_m'][j]
    return dict(input_sha256=digest(*scene),common_states=len(i),candidate=left,reference=right,
                max_node_delta_mm=np.linalg.norm(diff,axis=2).max()*1000,
                max_response_delta_mm=abs(a['response_mm'][i]-b['response_mm'][j]).max(),
                max_peak_delta_pp=abs(a['peak_pct'][i]-b['peak_pct'][j]).max())


def write_curve(path,series):
    with Path(path).open('x') as stream:
        writer = csv.writer(stream,lineterminator='\n')
        writer.writerow(series)
        writer.writerows(zip(*series.values(),strict=True))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description='Read a v1 trajectory. Never assigns a fit verdict.')
    parser.add_argument('scene',type=Path)
    parser.add_argument('run',type=Path)
    parser.add_argument('curve',type=Path)
    parser.add_argument('--reference',type=Path)
    args = parser.parse_args()
    scene,run = load(args.scene),load(args.run)
    summary,series,_ = measure(scene,run)
    if args.reference:
        summary = compare(scene,run,load(args.reference))
    write_curve(args.curve,series)
    print(json.dumps(summary,indent=2))
