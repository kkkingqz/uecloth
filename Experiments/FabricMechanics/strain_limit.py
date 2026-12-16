"""01.6. A common readout for the five principal-stretch laws."""
import argparse
import csv
import hashlib
import json
import tempfile
from pathlib import Path

import numpy as np

from bending import analytic, curvature, edge_depth, validate
from limit_inputs import MODELS, prepare
from measure import read
from samples import sample, strain
from solver_audit import vector_length as norm


def grip_status(length, separation, cap):
    # Necessary for any material path connecting the two fixed points.
    return 'incompatible' if separation > length*(1+cap) else 'not_excluded'


def target(law, e, cap, start, gain):
    if law=='stock' or e<=start:
        return e
    if law=='hard':
        return min(e,cap)
    z = (e-start)/(cap-start)
    if law=='barrier':
        # Independent reference by bisection of the derivative.
        lo,hi = 0.,1.
        for _ in range(48):
            q = .5*(lo+hi)
            if q+gain*q*q/(1-q)<z:
                lo = q
            else:
                hi = q
        return start+lo*(cap-start)
    soft = e-(e-start)*gain*z*z/(1+z*z)
    return min(soft,cap) if law=='combined' else soft


def check_law(cfg,live):
    lay = cfg['layout']
    assert live['StrainLaw']==MODELS.index(lay['law'])
    assert live['BiaxialSide']==(cfg['columns'] if lay['fixture']=='biax' else 0)
    cap = cfg['cap']
    for key,value in [('StrainOnset',lay['onset']),('StrainGain',lay['gain']),('StretchLimit',1+cap)]:
        np.testing.assert_allclose(live[key],value,atol=1e-7)
    if lay['law_id']>=2:
        for i in (4,7,10,15):
            expected = target(lay['law'],i/100,cap,lay['onset'],lay['gain'])
            np.testing.assert_allclose(live[f'Target{i}']-1,expected,atol=2e-7)


def fields(pos,x,tri,uv,n,kind,cap):
    # Area weights are uniform in these patterns, including rotated ones.
    area = abs(np.linalg.det(uv[:,1:]-uv[:,:1]))
    np.testing.assert_allclose(area,area.mean(),rtol=6e-6)
    edges = np.unique(np.sort(tri[:,[[0,1],[1,2],[2,0]]].reshape(-1,2),axis=1),axis=0)
    series = []
    for i in range(0,len(pos),12):
        xyz = pos[i:i+12].astype(float)
        principal = strain(xyz,tri,uv)[0]-1
        grid = xyz.reshape(len(xyz),xyz.shape[1],-1,n,3)*10
        k = curvature(grid).max(axis=(2,3))
        depth = np.zeros_like(k)
        if kind=='cylinder':
            yz = (xyz[...,1:]-x[0,1:])*10-[120,-40]
            assert norm(yz).min()>=39.9999
            depth = edge_depth(yz,edges)
        if kind=='plates':
            assert abs(xyz[...,1]-x[0,1]).max()<=2.50001
        series.append(np.stack((principal.max(axis=-1)*100,
                               (principal>cap).mean(axis=-1)*100,
                               np.maximum(principal-cap,0).mean(axis=-1)*100,k,depth)))
    return np.concatenate(series,axis=1)


def measure(file,rep):
    cfg,x,tri,uv,drive,_,free_g,times,states = read(file,rep)
    sub,n,lay = cfg['sub'],cfg['columns'],cfg['layout']
    kind = lay['fixture']
    cap = cfg['cap']
    pos = np.fromfile(f'{file}.{rep}.stages','<f4').reshape(360,sub,len(x),3)
    assert np.isfinite(pos).all()
    np.testing.assert_array_equal(pos[:,-1],states[:,1])
    live,steps,extra = validate(file,rep,cfg,x,tri,uv,drive,pos)
    check_law(cfg,live)
    impulse = 2.5*cfg['force']
    np.testing.assert_allclose(drive[:,0].astype(float).sum()/60,impulse,atol=1e-8)
    peak,area,excess,k,depth = fields(pos,x,tri,uv,n,kind,cap)
    path = states[:,1].astype(float)
    grid = path.reshape(360,-1,n,3)
    delta = (path-x)*10
    speed = norm(states[:,2]).max(axis=1)*10
    span = norm(np.diff(grid,axis=1)).sum(axis=1).mean(axis=1)
    width = norm(np.diff(grid,axis=2)).sum(axis=2).mean(axis=1)
    length_pct = (span/np.ptp(x,axis=0).max()-1)*100
    width_pct = (width/np.ptp(x[:,0])-1)*100
    _,u,v,shear = strain(path,tri,uv)
    out = abs(delta[...,1]).max(axis=1)
    tip = delta[:,-n:].mean(axis=1)
    response = tip[:,0] if kind in ('slide','plane') else -tip[:,2]
    if kind in ('crush','plates'):
        response = out
    if kind=='biax':
        response = (grid[:,-1,:,2]*-1+grid[:,0,:,2]).mean(axis=1)*10-120
    gravity = cfg['gravity']
    hold = slice(348,360) if gravity else slice(63,75)
    repeat = slice(243,255)
    over = np.flatnonzero(area)
    first = int(over[0]) if len(over) else -1
    ms = times.sum(axis=1)
    max_k = k[hold].max()
    row = dict(case=file.stem,rep=rep,fixture=kind,axis=cfg['angle'],force_mN=1000*cfg['force'],
               pitch_mm=round(10*np.ptp(x[:,0])/(n-1)),sub=sub,ramp=cfg['ramp'],bend=lay['profile'],
               seed_mm=lay['seed_mm'],law=lay['law'],cap_pct=100*cap,free_g=free_g,extra_Ns=extra,
               peak_pct=peak.max(),frame_peak_pct=peak[:,-1].max(),hold_peak_pct=peak[hold].max(),
               peak2_pct='' if gravity else peak[180:].max(),over_steps=len(over),
               over_ms=len(over)*1000/(60*sub),max_area_pct=area.max(),mean_excess_pp=excess.mean(),
               first_frame=first//sub+1,first_substep=first%sub+1 if first>=0 else 0,
               hold_mm=response[hold].mean(),hold2_mm='' if gravity else response[repeat].mean(),
               hold_length_pct=length_pct[hold].mean(),hold_width_pct=width_pct[hold].mean(),
               hold_warp_pct=(v[hold].mean()-1)*100,hold_weft_pct=(u[hold].mean()-1)*100,
               shear_deg=shear[hold].mean(),hold_radius_mm=1/max_k if max_k>1e-7 else '',
               edge_depth_mm=depth.max(),contact_frames=int((steps['dynamic_max']>0).sum()),
               buckled_frames=int((steps['buckled']>0).sum()),
               return_mm='' if gravity else norm(delta[-1]).max(),tail_speed_mm_s=speed[-30:].max(),
               tail_box_mm=norm(np.ptp(delta[-30:],axis=0)).max(),median_ms=np.median(ms),
               p95_ms=np.percentile(ms,95),sha256=hashlib.sha256(pos.tobytes()).hexdigest())
    curve = np.column_stack([np.arange(1,361)/60,1000*drive[:,0],response,length_pct,width_pct,
                             peak.max(axis=1),peak[:,-1],area.max(axis=1),excess.mean(axis=1),
                             speed,k.max(axis=1),depth.max(axis=1),out,steps['dynamic_max']])
    np.savetxt(f'{file}.{rep}.curve.csv',curve,delimiter=',',fmt='%.9g',comments='',
               header='s,mN,response_mm,length_pct,width_pct,peak_pct,frame_pct,area_pct,excess_pp,speed_mm_s,curvature_per_mm,depth_mm,out_mm,contacts')
    return live,row


def summarize(root):
    analytic()
    assert grip_status(240,264,.1)=='not_excluded'
    assert grip_status(240,276,.1)=='incompatible'
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        expected = Path(tmp)
        prepare(expected,sample)
        for ext in ('sample','law','fixture','fold'):
            assert {p.name for p in expected.glob('*.'+ext)}=={p.name for p in root.glob('*.'+ext)}
        for path in expected.iterdir():
            assert path.read_bytes()==(root/path.name).read_bytes(),path.name
    manifest = dict(project_head=(root/'head').read_text().strip(),samples={})
    rows = []
    for file in sorted(root.glob('*.sample')):
        cfg = json.loads(file.with_suffix('.json').read_text())
        trials = [measure(file,i) for i in range(cfg['clock']['repeats'])]
        rows.extend(row for live,row in trials)
        manifest['samples'][file.stem] = dict(request=cfg,live=[live for live,row in trials],
            trajectories=len({row['sha256'] for live,row in trials}))
    assert len(rows)==190 and len(manifest['samples'])==170
    with (root/'limit.csv').open('w') as stream:
        writer = csv.DictWriter(stream,rows[0],lineterminator='\n')
        writer.writeheader()
        for row in rows:
            assert all(np.isfinite(v) for v in row.values() if isinstance(v,(np.floating,float)))
            writer.writerow({k:f'{v:.10g}' if isinstance(v,(np.floating,float)) else v for k,v in row.items()})
    (root/'manifest.json').write_text(json.dumps(manifest,indent=2,allow_nan=False)+'\n')
    print('Cases, runs, frames, substeps:',len(manifest['samples']),len(rows),360*len(rows),360*sum(r['sub'] for r in rows))
    print('Distinct repeats:',[k for k,v in manifest['samples'].items() if v['trajectories']>1])


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('root',type=Path)
    if not __debug__:
        parser.error('run with Python assertions enabled')
    summarize(parser.parse_args().root)
