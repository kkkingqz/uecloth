"""01.5. Geometry at solver substeps, kinematic checks and material response."""
import argparse
import csv
import hashlib
import json
import tempfile
from pathlib import Path

import numpy as np

from bending_inputs import prepare
from measure import read
from rest_metric import distances, pattern_lengths
from samples import sample, strain
from shear import check_grip
from solver_audit import check_schedule, read_constraints, vector_length as norm


def curvature(grid):
    # Longitudinal turning per unit length. Exact on a regularly sampled circle.
    tangent = np.diff(grid, axis=-3)
    ds = norm(tangent)
    assert ds.min() > 1e-6
    unit = tangent/ds[...,None]
    return norm(np.diff(unit, axis=-3))*2/(ds[...,1:,:]+ds[...,:-1,:])


def edge_depth(yz, edges):
    # Minimum distance from an infinite cylinder axis to each complete edge.
    p = yz[..., edges[:,0], :]
    v = yz[..., edges[:,1], :]-p
    t = np.clip(-(p*v).sum(axis=-1)/np.maximum((v*v).sum(axis=-1),1e-16),0,1)
    return np.maximum(0,40-norm(p+t[...,None]*v).min(axis=-1))


def analytic():
    theta = np.arange(11)*.25
    arc = 25*np.column_stack([np.cos(theta), np.sin(theta), theta*0])
    np.testing.assert_allclose(curvature(arc[:,None,:]),1/25,atol=1e-13)
    np.testing.assert_allclose(curvature(np.arange(12.).reshape(4,1,3)),0)
    np.testing.assert_allclose(edge_depth(np.array([[-24.,32.],[24.,32.]]),np.array([[0,1]])),8)


def validate(file, rep, cfg, x, tri, uv, drive, pos):
    lay, n = cfg['layout'], cfg['columns']
    kind = lay['fixture']
    panel = kind in ('slide','plane')
    live, steps, mass, springs, bends = read_constraints(file,rep)
    check_schedule(steps,cfg)
    assert live['Fixture'] == {'twist':1,'plates':2,'cylinder':3}.get(kind,0)
    assert live['SlideX']==panel and live['KeepInPlane']==(kind=='plane')
    assert live['p.ChaosCloth.Solver.DisableTimeDependentNumIterations']==1
    assert live['NumIterations']==live['MaxNumIterations']==4 and live['NumSubsteps']==cfg['sub']
    np.testing.assert_allclose(live['BendingElementStiffness'],cfg['bend'],atol=1e-7)
    np.testing.assert_allclose(live['BucklingRatio'],lay['ratio'],atol=1e-7)
    np.testing.assert_allclose(bends['rest_rad'],0)
    unequal = lay.get('ratio_b',1)!=1
    lengths = pattern_lengths(tri,uv,springs,average_shared=unequal)
    np.testing.assert_allclose(lengths,springs['rest_cm'],atol=3e-6)
    if not unequal:
        np.testing.assert_allclose(distances(x.astype(float),springs),springs['rest_cm'],atol=3e-6)
    if lay.get('recover'):
        np.testing.assert_array_equal(drive[119:],0)
    else:
        np.testing.assert_array_equal(drive[:180],drive[180:])
    np.testing.assert_array_equal(steps['delta_Ns'],0)
    if not lay['ratio']:
        assert not steps['buckled'].any()
    row = np.arange(len(x))//n
    pins = row==0
    target = np.broadcast_to(x,(360,*x.shape)).astype(float)
    if panel:
        check_grip(pos,x,n-1,kind=='plane')
    elif kind == 'pull':
        if lay.get('load'):
            col = np.arange(len(x))%n
            pins &= (col>n//2 if lay['load']=='left' else col<n//2)
    elif kind == 'biax':
        pins = np.arange(len(x))==len(x)//2
    elif kind == 'sag':
        pins = row<=row.max()//8
    elif kind == 'cylinder':
        pins = row==row.max()//2
    else:
        pins |= row==row.max()
        if kind == 'twist':
            a = drive[:,1:2].astype(float)
            dx = x[-n:,0]-x[0,0]-3
            target[:,-n:,0] = x[0,0]+3+np.cos(a)*dx
            target[:,-n:,1] += np.sin(a)*dx
        else:
            target[:,-n:,2] += drive[:,1:2]
    np.testing.assert_array_equal(pins,mass['inv_mass']==0)
    np.testing.assert_allclose(pos[:,-1,pins],target[:,pins],atol=3e-6)
    force = drive[:,0].astype(float)
    if kind == 'biax':
        # The opposing edge forces sum to zero. Check each positive-axis
        # pair through the impulses actually applied at the loaded sides.
        for key in ('ImpulseX','ImpulseZ'):
            np.testing.assert_allclose(live[key],force.sum()/60,rtol=1e-6)
        force[:] = 0
    if cfg['gravity']:
        force += 9.81*mass['mass_kg'][~pins].sum()
    # Frame impulses include other native accelerations once the cloth moves.
    np.testing.assert_allclose(live['FirstForceN'],force[0],atol=1e-8)
    return live, steps, np.max(abs(steps['force_Ns']-force/60))


def geometry(pos,x,tri,uv,n,kind):
    pairs = tri[:,[[0,1],[1,2],[2,0]]].reshape(-1,2)
    edges = np.unique(np.sort(pairs,axis=1),axis=0)
    result = []
    for a in range(0,360,12):
        batch = pos[a:a+12].astype(float)
        principal = (strain(batch,tri,uv)[0]-1)*100
        grid = batch.reshape(len(batch),batch.shape[1],-1,n,3)*10
        k = curvature(grid)
        maximum = k.max(axis=(1,2,3))
        f = np.arange(len(batch))
        sub,row,col = np.unravel_index(k.reshape(len(batch),-1).argmax(axis=1), k.shape[1:])
        node = (row+1)*n+col
        near = (tri[None]==node[:,None,None]).any(axis=-1)
        local = np.where(near,principal[f,sub],-np.inf).max(axis=-1)
        offset = (batch-x)*10
        out = abs(offset[...,1]).max(axis=(1,2))
        depth = np.zeros(len(batch))
        if kind=='plates':
            assert out.max() <= 25.0001
        if kind=='cylinder':
            yz = (batch[...,1:]-x[0,1:])*10-[120,-40]
            assert norm(yz).min() >= 39.9999
            depth = edge_depth(yz,edges).max(axis=1)
        result.append(np.column_stack([out, maximum, local, principal.max(axis=(1,2)),depth]))
    return np.concatenate(result).T


def measure(file,rep):
    cfg,x,tri,uv,drive,_,free_g,times,states = read(file,rep)
    lay, sub, n = cfg['layout'],cfg['sub'],cfg['columns']
    kind = lay['fixture']
    pos = np.fromfile(f'{file}.{rep}.stages','<f4').reshape(360,sub,len(x),3)
    assert np.isfinite(pos).all()
    np.testing.assert_array_equal(pos[:,-1],states[:,1])
    live,steps,extra = validate(file,rep,cfg,x,tri,uv,drive,pos)
    out,k,near,peak,depth = geometry(pos,x,tri,uv,n,kind)
    grid = pos[:,-1].astype(float).reshape(360,-1,n,3)*10
    delta = grid-x.astype(float).reshape(-1,n,3)*10
    panel = kind in ('slide','plane')
    gravity = cfg['gravity']
    hold = slice(348,360) if gravity else slice(63,75)
    second = slice(243,255)
    speed = norm(states[:,2].astype(float)).max(axis=1)*10
    tip = delta[:,-1].mean(axis=1)
    middle = grid[:,grid.shape[1]//2]
    axis = middle[:,-1]-middle[:,0]
    twist = np.degrees(np.arctan2(axis[:,1],axis[:,0]))
    height = abs(delta[...,1]).max(axis=(1,2))
    response = -tip[:,2] if gravity else tip[:,0] if panel else twist if kind=='twist' else height
    contact = steps['dynamic_max']>0
    # Extrema on the centre column at the end of the first hold. A turn
    # spanning both sides of a plateau is counted once.
    turns = []
    if kind in ('crush','plates'):
        dy = np.diff(delta[74,:,n//2,1])
        ids = np.flatnonzero(abs(dy)>1e-5)
        turns = ids[1:][dy[ids[:-1]]*dy[ids[1:]]<0]
    pitch = (120 if panel else 60)/(n-1)
    crossing = np.flatnonzero(out>1)
    ms = times.sum(axis=1)
    def radius(value):
        return 1/value if value>1e-7 else ''
    row = dict(case=file.stem,rep=rep,fixture=kind,profile=lay['profile'],pitch_mm=pitch,sub=sub,
               diagonal=lay['diagonal'],seed_mm=lay['seed_mm'],free_g=free_g,extra_Ns=extra,
               response_unit='deg' if kind=='twist' else 'mm',hold=response[hold].mean(),
               hold_range=np.ptp(response[hold]),hold2='' if gravity or lay.get('recover') else response[second].mean(),
               hold_tip_x_mm=tip[hold,0].mean(),hold_tip_y_mm=tip[hold,1].mean(),
               first_over_1mm=int(crossing[0]+1) if not gravity and crossing.size else 0,
               hold_min_radius_mm=radius(k[hold].max()),min_radius_mm=radius(k.max()),
               hold_near_pct=near[hold][k[hold].argmax()],hold_peak_pct=peak[hold].max(),
               peak_pct=peak.max(),edge_depth_mm=depth.max(),hold_depth_mm=depth[hold].max(),
               turns=len(turns),half_wave_mm=np.diff(turns).mean()*pitch if len(turns)>1 else '',
               max_buckled=int(steps['buckled'].max()),buckled_frames=int((steps['buckled']>0).sum()),
               contact_frames=int(contact.sum()),max_contacts=int(steps['dynamic_max'].max()),
               return_mm='' if gravity else norm(delta[-1]).max(),speed_mm_s=speed[-1],
               tail_box_mm=norm(np.ptp(grid[-30:],axis=0)).max(),
               tail_speed_mm_s=speed[-30:].max(),median_ms=np.median(ms),p95_ms=np.percentile(ms,95),
               sha256=hashlib.sha256(pos.tobytes()).hexdigest())
    curve = np.column_stack([np.arange(1,361)/60,response,k,near,peak,depth,speed,
                             steps['buckled'],steps['dynamic_max'],tip,norm(delta).max(axis=(1,2))])
    np.savetxt(f'{file}.{rep}.curve.csv',curve,delimiter=',',fmt='%.9g',comments='',
               header='s,response,curvature_per_mm,near_pct,peak_pct,depth_mm,speed_mm_s,buckled,contacts,x_mm,y_mm,z_mm,max_motion_mm')
    return live,row


def summarize(root):
    analytic()
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        expected = Path(tmp)
        prepare(expected,sample)
        for ext in ('sample','fixture','fold'):
            assert {p.name for p in expected.glob('*.'+ext)} == {p.name for p in root.glob('*.'+ext)}
        for path in expected.iterdir():
            assert path.read_bytes()==(root/path.name).read_bytes(),path.name
    manifest = dict(project_head=(root/'head').read_text().strip(),samples={})
    rows = []
    for file in sorted(root.glob('*.sample')):
        cfg = json.loads(file.with_suffix('.json').read_text())
        trials = [measure(file,i) for i in range(cfg['clock']['repeats'])]
        assert all(live==trials[0][0] for live,row in trials)
        rows.extend(row for live,row in trials)
        manifest['samples'][file.stem] = dict(request=cfg,live=trials[0][0],
            trajectories=len({row['sha256'] for live,row in trials}))
    with (root/'bending.csv').open('w') as stream:
        writer = csv.DictWriter(stream,rows[0],lineterminator='\n')
        writer.writeheader()
        for row in rows:
            assert all(np.isfinite(v) for v in row.values() if isinstance(v,(np.floating,float)))
            writer.writerow({k:f'{v:.9g}' if isinstance(v,(np.floating,float)) else v for k,v in row.items()})
    (root/'manifest.json').write_text(json.dumps(manifest,indent=2,allow_nan=False)+'\n')
    print('Cases, runs, frames, substeps:',len(manifest['samples']),len(rows),360*len(rows),360*sum(r['sub'] for r in rows))
    print('Distinct repeats:',[k for k,v in manifest['samples'].items() if v['trajectories']>1])


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('root',type=Path)
    if not __debug__:
        parser.error('run with Python assertions enabled')
    summarize(parser.parse_args().root)
