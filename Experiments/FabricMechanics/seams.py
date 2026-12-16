"""01.7. Separate welded seam geometry, the material gradient and transmission."""
import argparse
import csv
import hashlib
import json
import tempfile
from pathlib import Path

import numpy as np

from bending import validate
from measure import read
from samples import sample, strain
from seam_inputs import prepare
from solver_audit import numeric, vector_length as norm
from strain_limit import check_law


def cut_force(pos,pred,mass,n):
    # Vertical, upward-positive impulse equivalent of the entire solve
    # across a transverse cut. Nodes in the cut carry half their mass.
    sub = pos.shape[1]
    dt = 1/(60*sub)
    dz = pos[...,2].astype(float)-pred[...,2]
    change = (dz*mass*(10/dt**2)).reshape(360,sub,-1,n)
    mid = change.shape[2]//2
    lower = change[:,:,mid+1:].sum(axis=2)
    upper = lower+change[:,:,mid]
    net = (lower+upper)*.5
    return net.sum(axis=2),lower.sum(axis=2),upper.sum(axis=2)


def shape_error(x,y):
    # Best rigid alignment including translation, forbidding reflection.
    a = x.astype(float)-x.mean(axis=0,dtype=float)
    b = y.astype(float)-y.mean(axis=0,dtype=float)
    u,_,vh = np.linalg.svd(b.T@a)
    u[:,-1] *= np.linalg.det(u@vh)
    return norm(b@u@vh-a).max()*10


def analytic():
    points = np.array([[0.,0,0],[0,2,0],[1,0,0],[1,2,0]])
    rotated = points @ np.array([[1,0,0],[0,.6,.8],[0,-.8,.6]])+1
    assert shape_error(points,rotated)<1e-10
    assert shape_error(points,2*rotated)>10
    # Unit mass in kg, cm input. A 1 mN correction corresponds to a
    # vertical offset of dt^2/10 cm for 1 kg.
    x = np.zeros((360,4,9,3))
    x[:,:,4,2] = 2/(240**2*10)
    x[:,:,8,2] = 3/(240**2*10)
    total,lo,hi = cut_force(x,0*x,np.ones(9),3)
    np.testing.assert_allclose(total,4)
    np.testing.assert_allclose(lo,3)
    np.testing.assert_allclose(hi,5)


def inspect_seam(file,rep,layout,live,x,tri,uv,n):
    along = layout['join']=='along'
    coord = np.arange(len(x))%n if along else np.arange(len(x))//n
    mid = coord.max()//2
    idx = np.flatnonzero(coord==mid)
    side = coord[tri].mean(axis=1)>mid
    assert np.all(np.abs(coord[tri].max(axis=1)-coord[tri].min(axis=1))==1)
    # Each channel measures the same 3D line against its own pattern chart.
    sides = []
    for panel in (~side,side):
        xy = {int(j):q for face,pts in zip(tri[panel],uv[panel]) for j,q in zip(face,pts)}
        sides.append(np.array([xy[j] for j in idx]))
    lengths = norm(np.diff(sides,axis=1)).sum(axis=1)*10
    nominal = 240 if along else 60
    np.testing.assert_allclose(lengths,[nominal,nominal*layout['ratio_b']],atol=1e-4)
    assert bool(norm(sides[0]-sides[1]).min()>1)==(layout['join']!='plain')
    assert live['MixNodes']==(len(x) if layout['mapped'] else 0)
    if layout['mapped']:
        mix = np.fromfile(str(file)+'.mix','<f4')
        a,b = [float(s=='B') for s in layout['panels']]
        np.testing.assert_array_equal(mix,np.where(coord==mid,layout['shared'],np.where(coord>mid,b,a)))
    caps = np.array([live[f'FaceCap{j}'] for j in range(len(tri))])
    expect = [.02 if layout['separate'] and s=='B' else .10 for s in layout['panels']]
    np.testing.assert_allclose(caps,np.where(side,expect[1],expect[0]))
    springs = np.genfromtxt(f'{file}.{rep}.springs.csv',names=True,dtype=None,encoding='utf8',delimiter=',')
    edge = springs[(springs['kind']=='edge') & (springs['frame']==1)]
    on = (coord[edge['i']]==mid) & (coord[edge['j']]==mid)
    assert on.sum()==len(idx)-1
    rest = 10*edge['rest_cm'][on].sum()
    np.testing.assert_allclose(rest,lengths.mean(),atol=5e-5)
    near = (coord[tri]==mid).any(axis=1)
    return idx,side,near,lengths,rest,100*np.where(side,expect[1],expect[0]),edge['stiffness'][on].mean()


def measure(file,rep):
    cfg,x,tri,uv,drive,_,_,times,states = read(file,rep)
    sub,n,lay = cfg['sub'],cfg['columns'],cfg['layout']
    pos,pred = [np.fromfile(f'{file}.{rep}.'+s,'<f4').reshape(360,sub,len(x),3) for s in ('stages','predicted')]
    assert np.isfinite(pos).all() and np.isfinite(pred).all()
    np.testing.assert_array_equal(pos[:,-1],states[:,1])
    live,steps,extra = validate(file,rep,cfg,x,tri,uv,drive,pos)
    check_law(cfg,live)
    idx,side,near,lengths,rest,caps,seam_k = inspect_seam(file,rep,lay,live,x,tri,uv,n)
    mass = numeric(f'{file}.{rep}.mass.csv')['mass_kg']
    force,lo,hi = cut_force(pos,pred,mass,n)
    traction = force.mean(axis=1)
    load = lay.get('load')
    # For disjoint grips only, sum the solver reaction over *all* nodes
    # of the loaded half except the seam. None of them is kinematic.
    cross = np.zeros(360)
    if load:
        col = np.arange(len(x))%n
        flag = col<n//2 if load=='left' else col>n//2
        assert not np.any(numeric(f'{file}.{rep}.mass.csv')['inv_mass'][flag]==0)
        dz = pos[...,2].astype(float)-pred[...,2]
        cross = ((dz[...,flag]*mass[flag]).sum(axis=-1)*10*(60*sub)**2).mean(axis=1)
        assert not steps['dynamic_max'].any()
    weights = np.fromfile(file,'<f4',len(x),offset=60+4*(4*len(x)+9*len(tri)))
    np.testing.assert_allclose(weights.sum(),1,atol=1e-7)
    if load:
        np.testing.assert_array_equal(weights>0,flag & (np.arange(len(x))>=len(x)-n))
    imposed = drive[:,0].astype(float)*1000
    np.testing.assert_allclose(imposed.sum()/60,1000*cfg['force']*(1.25 if lay['recover'] else 2.5))
    # All substeps. Keep the peaks on either side and in the first row of
    # incident triangles separate, even if a contact lasts less than a frame.
    peak = []
    worst_value = -np.inf
    seam = []
    for j in range(0,len(pos),12):
        chunk = pos[j:j+12].astype(float)
        e = (strain(chunk,tri,uv)[0]-1)*100
        if e.max()>worst_value:
            worst_value = e.max()
            frame,step,face = np.unravel_index(e.argmax(),e.shape)
            worst_frame,worst_sub = j+frame+1,step+1
            q = (x[tri[face]].astype(float).mean(axis=0)-x[0])*10
        peak.append(np.stack([e[...,mask].max(axis=-1) for mask in (~side,side,near,~near)]+
                             [(e-caps).max(axis=-1)]))
        seam.append(norm(np.diff(chunk[:,:,idx],axis=2)).sum(axis=2)*10)
    a,b,close,far,excess = np.concatenate(peak,axis=1)
    length = np.concatenate(seam)
    rest_pct = (strain(x.astype(float),tri,uv)[0].max()-1)*100
    motion = (pos[:,-1].astype(float)-x)*10
    grid = (pos[:,-1].astype(float)*10).reshape(360,-1,n,3)
    end = -motion[:,-n:,2].mean(axis=1)
    drift = motion[:,-n:,0].mean(axis=1)
    mid = grid.shape[1]//2
    segments = norm(np.diff(grid,axis=1))
    if lay['join']=='along':
        lines = segments.sum(axis=1)
        # Trapezoidal quadrature on the two halves including the seam.
        w = np.ones(n//2+1)
        w[[0,-1]] = .5
        spans = [np.average(strip,axis=1,weights=w) for strip in (lines[:,:n//2+1],lines[:,n//2:])]
        ref = 240
    else:
        spans = [strip.sum(axis=1).mean(axis=1) for strip in (segments[:,:mid],segments[:,mid:])]
        ref = 120
    e1,e2 = [(line/ref-1)*100 for line in spans]
    speed = norm(states[:,2].astype(float)).max(axis=1)*10
    hold,again = slice(63,75),slice(243,255)
    half = imposed.max()/2
    def lag(series):
        reached = np.flatnonzero(series[:90]>=half)
        if half and reached.size:
            return (reached[0]-np.flatnonzero(imposed>=half)[0])*1000/60
        return ''
    elapsed = lag(traction)
    hold_length = length[hold,-1].mean()
    repeat = not lay['recover']
    row = dict(case=file.stem,rep=rep,join=lay['join'],panels=lay['panels'],rotate=int(lay['rotate']),
               mapped=int(lay['mapped']),shared=lay['shared'],limit2=int(lay['separate']),law=lay['law'],
               pitch_mm=60/(n-1),sub=sub,force_mN=imposed.max(),ramp=cfg['ramp'],cycles=1+int(repeat),
               load=load or 'full',diagonal=lay['diagonal'],cross_mN=cross[hold].mean() if load else '',
               cross_max_mN=cross.max() if load else '',cross_lag_ms=lag(cross) if load else '',
               cross_mNs=cross.sum()/60 if load else '',measured_mNs=steps['force_Ns'].sum()*1000,
               mass_g=mass.sum()*1000,extra_Ns=extra,first_mm=lengths[0],second_mm=lengths[1],rest_mm=rest,
               seam_k=seam_k,initial_peak_pct=rest_pct,hold_mm=hold_length,
               hold_first_pct=(hold_length/lengths[0]-1)*100,hold_second_pct=(hold_length/lengths[1]-1)*100,
               min_mm=length.min(),max_mm=length.max(),hold2_mm=length[again,-1].mean() if repeat else '',
               final_mm=length[-1,-1],end_mm=end[hold].mean(),drift_mm=drift[hold].mean(),
               left_mm=-motion[hold,-n,2].mean(),right_mm=-motion[hold,-1,2].mean(),
               first_span_pct=e1[hold].mean(),second_span_pct=e2[hold].mean(),
               first_peak_pct=a.max(),second_peak_pct=b.max(),near_pct=close.max(),far_pct=far.max(),
               worst_frame=worst_frame,worst_sub=worst_sub,worst_x_mm=q[0],worst_down_mm=-q[2],
               over_pp=max(0.,excess.max()),over_steps=(excess>0).sum(),hold_mN=traction[hold].mean(),
               low_mN=lo[hold].mean(),high_mN=hi[hold].mean(),frame_max_mN=traction.max(),
               sub_max_mN=force.max(),lag_ms=elapsed,impulse_mNs=traction.sum()/60,
               contact_frames=(steps['dynamic_max']>0).sum(),out_mm=abs(motion[:,:,1]).max(),
               shape_mm=shape_error(x,pos[-1,-1]),return_mm=norm(motion[-1]).max(),tail_speed_mm_s=speed[-30:].max(),
               median_ms=np.median(times.sum(axis=1)),sha256=hashlib.sha256(pos.tobytes()).hexdigest())
    curve = np.column_stack([np.arange(1,361)/60,imposed,traction,lo.mean(axis=1),hi.mean(axis=1),
                             length[:,-1],end,drift,e1,e2,close.max(axis=1),far.max(axis=1),speed,cross])
    np.savetxt(f'{file}.{rep}.curve.csv',curve,delimiter=',',fmt='%.9g',comments='',
               header='s,drive_mN,cut_mN,below_mN,above_mN,seam_mm,end_mm,drift_mm,first_pct,second_pct,near_pct,far_pct,speed_mm_s,cross_mN')
    return row


def analyze(root):
    analytic()
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        expected = Path(tmp)
        prepare(expected,sample)
        for ext in ('sample','fixture','mix','caps','law'):
            assert {p.name for p in expected.glob('*.'+ext)}=={p.name for p in root.glob('*.'+ext)}
        for path in expected.iterdir():
            assert path.read_bytes()==(root/path.name).read_bytes(),path.name
    rows = []
    for file in sorted(root.glob('*.sample')):
        cfg = json.loads(file.with_suffix('.json').read_text())
        for i in range(cfg['clock']['repeats']):
            rows.append(measure(file,i))
    assert len(rows)==180 and len({r['case'] for r in rows})==168
    index = {(r['case'],r['rep']):r['sha256'] for r in rows}
    for row in rows:
        if row['rep']:
            assert index[row['case'],0]==row['sha256']
    for law in ('stock','hard','barrier'):
        for panels,w in (('AA',0),('BB',100)):
            tag = f'{panels}_16mN_15mm_s04'
            assert index[f'across_{tag}_w{w}_{law}',0]==index[f'plain_{tag}_{law}',0]
        for fast in ('','_fast'):
            tag = f'AA_16mN_15mm_s04{fast}_{law}'
            for join in ('across','along'):
                assert index[join+'_'+tag,0]==index['plain_'+tag,0]
    with (root/'seams.csv').open('w') as stream:
        writer = csv.DictWriter(stream,rows[0],lineterminator='\n')
        writer.writeheader()
        for row in rows:
            assert all(np.isfinite(v) for v in row.values() if isinstance(v,(np.floating,float)))
            writer.writerow({k:f'{v:.10g}' if isinstance(v,(np.floating,float)) else v for k,v in row.items()})
    print('Runs, frames, substeps:',len(rows),360*len(rows),360*sum(r['sub'] for r in rows))


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('root',type=Path)
    if not __debug__:
        parser.error('run with Python assertions enabled')
    analyze(parser.parse_args().root)
