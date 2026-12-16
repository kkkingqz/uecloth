"""01.4. Distinguish rail displacement, shear in material space and buckling."""
import argparse
import csv
import hashlib
import json
import tempfile
from pathlib import Path

import numpy as np

from convergence import validate
from samples import sample, strain
from measure import read
from shear_inputs import prepare
from solver_audit import vector_length as norm


def directions(cfg, x, springs):
    # Compute directions from the unrotated spatial grid and requested angle,
    # independently of the pattern UVs used by the solver.
    a = np.radians(cfg['angle'])
    points = x[:, [0, 2]].astype(float)*[1, -1]
    points = points @ np.array([[np.cos(a), np.sin(a)], [-np.sin(a), np.cos(a)]])
    i, j, k, bary = (springs[key] for key in ('i','j','k','bary'))
    k = np.where(k < 0, j, k)
    u, v = abs(points[i]-points[k]-bary[:,None]*(points[j]-points[k])).T
    # The test covers only axes and 45-degree directions.
    expected = np.where(u < 1e-5, 0, np.where(v < 1e-5, 1, 2))
    diag = expected == 2
    np.testing.assert_allclose(u[diag], v[diag], atol=1e-5)
    mixes = np.column_stack([springs[key+'_mix'] for key in ('warp','weft','bias')])
    np.testing.assert_allclose(mixes, np.eye(3)[expected], atol=1e-5)
    return {kind+'_'+axis: int(np.count_nonzero((springs['kind']==kind) & (expected==q)))
            for kind in ('edge','axial') for q,axis in enumerate(('warp','weft','bias'))}


def check_geometry():
    xy = np.array([[0.,0.],[1.,0.],[0.,1.]])
    for sign in (-1,1):
        deformed = xy @ np.array([[1.,0.],[sign*.1,1.]])
        _, u, v, shear = strain(deformed, np.array([[0,1,2]]), xy[None])
        np.testing.assert_allclose([u[0],v[0],shear[0]], [1,np.hypot(1,.1),np.degrees(np.arctan(sign*.1))])


def check_grip(positions, x, n, planar):
    delta = positions[:, :, -n-1:].astype(float)-x[-n-1:]
    np.testing.assert_allclose(delta[..., 1:], 0, atol=1e-6)
    np.testing.assert_allclose(np.ptp(delta[..., 0], axis=-1), 0, atol=2e-6)
    if planar:
        np.testing.assert_allclose(positions[..., 1]-x[:, 1], 0, atol=1e-6)


def measure(file, rep):
    cfg, x, tri, uv, drive, _, free_g, times, states = read(file,rep)
    live, steps, masses, springs, extra = validate(file,rep,cfg,x,tri,uv,drive,states)
    n, sub = cfg['cells'], cfg['sub']
    slide, planar = cfg['probe'] in (6,7), cfg['probe']==7
    assert live['SlideX']==slide and live['KeepInPlane']==planar
    counts = directions(cfg,x,springs)
    dim = 120 if slide else 60
    height = 120 if slide else 240
    np.testing.assert_allclose(steps['force_Ns'].sum(), cfg['force']*2.5, atol=1e-7)
    np.testing.assert_array_equal(drive[:180], drive[180:])
    positions = np.fromfile(f'{file}.{rep}.stages','<f4').reshape(360,sub,len(x),3)
    assert np.isfinite(positions).all()
    np.testing.assert_array_equal(positions[:,-1],states[:,1])
    if slide:
        check_grip(positions,x,n,planar)
    peak, y, area_min = [], [], []
    for start in range(0,360,12):
        chunk = positions[start:start+12].astype(float)
        peak.append((strain(chunk,tri,uv)[0].max(axis=(1,2))-1)*100)
        y.append(abs(chunk[...,1]-x[:,1]).max(axis=(1,2))*10)
        e = chunk[:,:,tri[:,1:]]-chunk[:,:,tri[:,:1]]
        signed = np.cross(e[...,0,:],e[...,1,:])[...,1]/(dim/n/10)**2
        area_min.append(signed.min(axis=(1,2)))
    peak, y, area_min = map(np.concatenate, (peak,y,area_min))
    path = states[:,1].astype(float)
    principal, weft, warp, shear = strain(path,tri,uv)
    area = weft*warp*np.cos(np.deg2rad(shear))
    end = (path[:,-n-1:]-x[-n-1:]).mean(axis=1)*10
    stroke = end[:,0] if slide else -end[:,2]
    velocity = norm(states[:,2]).max(axis=1)*10
    hold = slice(63,75)
    second = slice(243,255)
    np.testing.assert_allclose(drive[hold,0], cfg['force'])
    mean = stroke[hold].mean()
    mn = cfg['force']*1000
    center = x[tri].mean(axis=1)-x[0]
    inner = (center[:,0] >= dim/40) & (center[:,0] <= 3*dim/40) & (-center[:,2] >= height/40) & (-center[:,2] <= 3*height/40)
    contacts = np.flatnonzero(steps['dynamic_max'])
    frame_ms = times.sum(axis=1)
    row = dict(case=file.stem, rep=rep, fixture='plane' if planar else 'slide' if slide else 'pull',
               profile=cfg['layout']['profile'], degrees=cfg['angle'], diagonal=cfg['layout']['diagonal'],
               reverse=cfg['layout'].get('reverse',False), pitch_mm=dim/n, sub=sub, force_mN=mn,
               mass_g=masses['mass_kg'].sum()*1000, free_g=free_g, impulse_Ns=steps['force_Ns'].sum(),
               extra_Ns=abs(extra).max(), hold_mm=mean, range_mm=np.ptp(stroke[hold]),
               hold2_mm=stroke[second].mean(), cycle_max_mm=abs(stroke[:180]-stroke[180:]).max(),
               peak_mm=abs(stroke).max(), x_mm=end[hold,0].mean(), down_mm=-end[hold,2].mean(),
               compliance_mm_mN=mean/mn if mn else '', grip_deg=np.degrees(np.arctan(mean/height)) if slide else '',
               shear_deg=shear[hold].mean(), inner_deg=shear[hold][:,inner].mean(),
               abs_shear_deg=abs(shear[hold]).mean(), max_shear_deg=abs(shear).max(),
               warp_pct=(warp[hold].mean()-1)*100, weft_pct=(weft[hold].mean()-1)*100,
               max_warp_pct=(warp.max()-1)*100, max_weft_pct=(weft.max()-1)*100,
               area_change_pct=(area[hold].mean()-1)*100, min_projected_ratio=area_min.min(),
               hold_out_mm=y[hold].mean(), max_out_mm=y.max(), local_peak_pct=peak.max(),
               residual_mm=stroke[-1], final_max_mm=norm(path[-1]-x).max()*10,
               last_speed_mm_s=velocity[-1], first_contact=int(contacts[0]+1) if len(contacts) else 0,
               contact_frames=len(contacts), median_ms=np.median(frame_ms), p95_ms=np.percentile(frame_ms,95),
               **counts, sha256=hashlib.sha256(positions.tobytes()).hexdigest())
    curve = np.column_stack((np.arange(1,361)/60,drive[:,0]*1000,stroke,end[:,0],-end[:,2],
                             shear.mean(axis=1),abs(shear).mean(axis=1),peak,y,area_min,velocity))
    np.savetxt(f'{file}.{rep}.curve.csv',curve,delimiter=',',fmt='%.9g',comments='',
               header='s,mN,stroke_mm,x_mm,down_mm,shear_deg,abs_shear_deg,peak_pct,out_mm,min_projected_ratio,speed_mm_s')
    np.savez_compressed(f'{file}.{rep}.map.npz',centers_mm=center[:,[0,2]]*[10,-10],
                        shear_deg=shear[hold].mean(axis=0),warp_pct=(warp[hold].mean(axis=0)-1)*100,
                        weft_pct=(weft[hold].mean(axis=0)-1)*100,peak_pct=(principal.max(axis=0)-1)*100)
    return live,row


def summarize(root):
    check_geometry()
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        expected = Path(tmp)
        prepare(expected,sample)
        assert {p.name for p in expected.glob('*.sample')} == {p.name for p in root.glob('*.sample')}
        for path in expected.iterdir():
            assert path.read_bytes()==(root/path.name).read_bytes(), path.name
    manifest = dict(engine=json.loads((root/'engine.json').read_text()),
                    project_head=(root/'head').read_text().strip(), samples={})
    rows = []
    for file in sorted(root.glob('*.sample')):
        cfg = json.loads(file.with_suffix('.json').read_text())
        trials = [measure(file,i) for i in range(cfg['clock']['repeats'])]
        assert all(live == trials[0][0] for live,row in trials)
        rows.extend(row for live,row in trials)
        manifest['samples'][file.stem] = dict(request=cfg,live=trials[0][0],
            trajectories=len({row['sha256'] for live,row in trials}))
    assert len(rows)==197 and len(manifest['samples'])==193
    with (root/'shear.csv').open('w') as stream:
        writer = csv.DictWriter(stream,rows[0],lineterminator='\n')
        writer.writeheader()
        for row in rows:
            assert all(np.isfinite(v) for v in row.values() if isinstance(v,(np.floating,float)))
            writer.writerow({k:f'{v:.9g}' if isinstance(v,(np.floating,float)) else v for k,v in row.items()})
    (root/'manifest.json').write_text(json.dumps(manifest,indent=2,allow_nan=False)+'\n')
    print('Cases, runs, frames, substeps:',len(manifest['samples']),len(rows),360*len(rows),360*sum(r['sub'] for r in rows))
    print('Contacts:',[r['case'] for r in rows if r['contact_frames']])
    print('Distinct repeats:',[k for k,v in manifest['samples'].items() if v['trajectories']>1])
    print('Min signed projected area ratio:',min(r['min_projected_ratio'] for r in rows))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('root',type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error('run with Python assertions enabled')
    summarize(args.root)
