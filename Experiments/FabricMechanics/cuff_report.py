"""01.9. The geometry certificate, trajectory defects and missed starts are separate."""
import ctypes as ct
import json
import tomllib
from pathlib import Path
import sys

import numpy as np

from cuff_cases import fixtures, case, M
from ppf_analysis import audit, video, clearance
from ppf_cases import table
from samples import strain
from solver_audit import numeric, rows


def geometry(lib,x,a):
    run = ct.CDLL(str(lib.resolve())).check
    f64 = np.ctypeslib.ndpointer(np.float64,flags='C_CONTIGUOUS')
    i32 = np.ctypeslib.ndpointer(np.int32,flags='C_CONTIGUOUS')
    run.argtypes = [ct.c_int]*4+[f64,i32,f64,i32,f64]
    run.restype = None
    result = np.empty((len(x),2))
    run(len(x),x.shape[1],len(a['tri']),len(a['faces']),np.ascontiguousarray(x,'d'),
        np.ascontiguousarray(a['tri'],'i4'), np.ascontiguousarray(a['body']*1000,'d'),
        np.ascontiguousarray(a['faces'],'i4'),result)
    assert np.isfinite(result).all()
    return result.T


def metrics(out,row,a,solver,rep,status,t,x,load=None,radius=None):
    n = row['n']
    assert np.isfinite(x).all() and len(x)==len(t) and (np.diff(t)>0).all()
    np.testing.assert_allclose(x[0],a['start']*1000,atol=2.e-5,rtol=0)
    if row['pins']:
        np.testing.assert_allclose(x[:,:n]-x[0,:n],0,atol=2.e-5)
    principal = (strain(x,a['tri'],a['uv']*1000)[0].max(axis=1)-1)*100
    scaled = x
    if radius is None:
        radius = np.full(len(x),row['radius_mm'])
    else:
        # The cylinder has a constant cross-section throughout the cloth height.
        # Scale both meshes in XY to reuse one BVH. Undo the scale on distances.
        assert not row['slope'] and x[:,:,2].min()>-210 and x[:,:,2].max()<90
        scaled = x.copy()
        scaled[:,:,:2] *= (row['radius_mm']/radius)[:,None,None]
    gap,self_hits = geometry(out/'distance.so',scaled,a)
    gap *= radius/row['radius_mm']
    # With these orientations every edge runs past a support vertex
    # at its midpoint for n=30. For 20, a vertex lies under a cloth
    # vertex and midpoint normals fall halfway between support vertices.
    if not row['slope'] and n==30:
        analytic = row['start_mm']/(2*n*np.tan(np.pi/n))-row['radius_mm']
        np.testing.assert_allclose(gap[0],analytic,atol=3.e-5,rtol=0)
    rings = x.reshape(len(x),7,n,3)
    following = np.roll(rings,-1,axis=2)
    perim = np.linalg.norm(rings-following,axis=-1).sum(2)
    z = rings[:,:, :,2].mean(axis=2)
    a1,b1 = rings[:,:,:,:2],following[:,:,:,:2]
    angles = np.arctan2(a1[...,0]*b1[...,1]-a1[...,1]*b1[...,0],(a1*b1).sum(3))
    wrap = np.rint(angles.sum(2)/(2*np.pi))
    inside = (x[:,:,2].min(1)>-210) & (x[:,:,2].max(1)<90) & (wrap==1).all(1)
    # Do not count relief after an open end, even if the hoop still winds around Z.
    lost = np.flatnonzero(~inside)
    end = int(lost[0]) if len(lost) else len(t)
    assert end>1
    good = (principal<=10) & (gap>=row['gap_mm']) & inside & (self_hits==0)
    active = slice(1,end)
    tail = slice(max(1,np.searchsorted(t,t[end-1]-.25)),end)
    first = np.flatnonzero(~good[active])+1
    changes = np.linalg.norm(x[1:]-x[:-1],axis=2)
    record = dict(case=row['case'], solver=solver, rep=rep, status=status,
                  steps=len(t)-1, seconds=t[-1], start_pct=principal[0], start_gap_mm=gap[0],
                  first_exit_s=t[end] if len(lost) else '', valid_steps=end-1,
                  first_defect_s=t[first[0]] if len(first) else '',
                  over10_steps=int((principal[active]>10).sum()), short_gap_steps=int((gap[active]<row['gap_mm']).sum()),
                  contact_hits=int((gap[active]==0).sum()), self_hits=int((self_hits[active]>0).sum()),
                  joint_ok_steps=int(good[active].sum()), peak_pct=principal[active].max(),
                  min_gap_mm=gap[active].min(), end_pct=principal[end-1], end_gap_mm=gap[end-1],
                  end_ok=int(good[-1]) if status=='complete' and not len(lost) else '',
                  end_top_mm=z[end-1,0], top_travel_mm=z[0,0]-z[end-1,0],
                  end_bottom_mm=z[end-1,-1], end_largest_ring_mm=perim[end-1].max(),
                  end_smallest_ring_mm=perim[end-1].min(), peak_move_mm=changes[:end-1].max(),
                  tail_radial_N='', tail_axial_N='', peak_radial_N='', video_peak_pct='', video_min_gap_mm='')
    depth = row['radius_mm']-radius
    record.update(end_compression_mm=depth[end-1],peak_compression_mm=depth[:end].max(),
                  min_vertex_gap_mm='',end_vertex_gap_mm='',travel_2s_mm='')
    if t[end-1] >= 2.-1e-7:
        record['travel_2s_mm'] = z[0,0]-np.interp(2.,t,z[:,0])
    if not row['slope']:
        # Nearest point on the closest sector of the regular M-gon.
        u,v = x[:end,:,:2].transpose(2,0,1)
        rho = np.hypot(u,v)
        phi = np.arctan2(v,u)%(2*np.pi/M)-np.pi/M
        normal = rho*np.cos(phi)-radius[:end,None]*np.cos(np.pi/M)
        tangent = rho*abs(np.sin(phi))-radius[:end,None]*np.sin(np.pi/M)
        assert normal.min()>0
        vertex = np.hypot(normal,np.maximum(0,tangent)).min(1)
        assert np.all(vertex+1e-7>=gap[:end])
        record.update(min_vertex_gap_mm=vertex[active].min(),end_vertex_gap_mm=vertex[-1])
        # Independent 2-D segment/polygon distance at start, minimum and end.
        ids = [0,1+int(np.argmin(gap[active])),end-1]
        check = clearance(out/'gap.so',scaled[ids]*.001,a['tri'],a['body'][:M])
        np.testing.assert_allclose(check*radius[ids]/row['radius_mm'],gap[ids],atol=1e-7,rtol=0)
    record.update(end_over_pp=max(0,principal[end-1]-10),
                  end_gap_deficit_mm=max(0,row['gap_mm']-gap[end-1]))
    if load is not None:
        assert len(load)==len(t)-1 and np.isfinite(load).all()
        mean = load[tail.start-1:end-1].mean(0)
        record.update(tail_radial_N=mean[0],tail_axial_N=mean[1],peak_radial_N=load[:end-1,0].max())
    return record


def chaos(out,row,a,mode,rep):
    file = out/'chaos'/(row['case']+'_'+mode+'.sample')
    prefix = str(file)+f'.{rep}'
    n = len(a['start'])
    cfg = {r['key']:float(r['value']) for r in rows(Path(prefix+'.config.csv'))}
    assert cfg['rest3d']==0 and cfg['NumSubsteps']==2
    np.testing.assert_allclose([cfg['body_cm'],cfg['self_cm'],cfg['body_friction']],
                               [row['gap_mm']/20]*2+[row['mu']],atol=1e-7)
    steps = numeric(prefix+'.steps.csv')
    for key, value in [('iterations',8),('substeps',2),('inside_passes',12 if mode=='reverse' else 0)]:
        np.testing.assert_equal(steps[key],value)
    masses = numeric(prefix+'.mass.csv')
    np.testing.assert_allclose(masses['mass_kg'].sum()*1000,3.06,rtol=1e-5)
    np.testing.assert_array_equal(np.flatnonzero(masses['inv_mass']==0),a['pins'])
    stages = np.fromfile(prefix+'.stages','<f4').reshape(720,3,n,3)
    raw = np.fromfile(prefix+'.raw','<f4')[n+1:].reshape(360,2+9*n)
    np.testing.assert_array_equal(stages[1::2,2],raw[:,2:].reshape(360,3,n,3)[:,1])
    x = np.concatenate([(a['start']*1000)[None],stages[:,2].astype(float)*10])
    data = np.fromfile(prefix+'.cuff','<f8')
    radius = None
    if row['stop_mm']:
        buf = data.reshape(360,6)
        data = buf[:,:4]
        radius = np.r_[row['radius_mm'],buf[:,4:].reshape(-1)]
        depth = row['radius_mm']-radius
        goal = np.clip(buf[:,[0,2]].mean(1)*1000/30,0,row['stop_mm'])
        expected = depth[2:-2:2]+(goal[:-1]-depth[2:-2:2])*(1-np.exp(-1/60/.08))
        np.testing.assert_allclose(depth[4::2],expected,atol=1e-5)
        np.testing.assert_allclose(depth[1::2],(depth[::2][1:]+depth[::2][:-1])/2,atol=1e-5)
        assert depth.min()>-1e-5 and depth.max()<row['stop_mm']+1e-5
    return metrics(out,row,a,mode,rep,'complete',np.arange(721)/120,x,data.reshape(720,2),radius)


def ppf(out,row,a):
    folder = out/'cases'/row['case']
    cfg = json.loads((folder/'case.json').read_text())
    order = audit(folder,a,cfg)
    params = tomllib.loads((folder/'session/param.toml').read_text())['param']
    np.testing.assert_allclose(params['gravity'],[0,0,-9.81*row['gravity']])
    np.testing.assert_allclose([cfg['cloth']['friction'],cfg['cloth']['contact-offset']*2000,
                                cfg['cloth']['strain-limit']],[row['mu'],row['gap_mm'],.10])
    original = json.loads((folder/'driver.json').read_text())
    backend = out/'extended'/row['case'] if original['code']=='timeout' else folder
    assert 'cuda: device 0 is NVIDIA' in (backend/'driver.log').read_text()
    driver = backend/'driver'
    code = json.loads((backend/'driver.json').read_text())['code']
    status = 'complete' if code==0 else 'timeout' if code=='timeout' else 'solver_error'
    dt = np.dtype([('time','<f8'),('v','<f4',(len(order),3))])
    accepted = np.fromfile(driver/'accepted.bin',dtype=dt)
    t = np.r_[0.,accepted['time']]
    x = np.concatenate([a['start'][None],accepted['v'][:,order]])*1000
    result = metrics(out,row,a,'PPF',0,status,t,x)
    result.update(first_attempt=original['code'])
    if status=='complete':
        tv,v = video(driver,order)
        assert (driver/'finished.txt').exists() and len(tv)==241 and t[-2]<tv[-1]<=t[-1]
        result['video_peak_pct'] = 100*(strain(v,a['tri'],a['uv'])[0].max()-1)
        result['video_min_gap_mm'] = geometry(out/'distance.so',v*1000,a)[0].min()
    return result


def report(out,kind):
    # Crossing faces, parallel planes, and an interior edge-edge minimum.
    tri = np.array([[0,1,2]])
    base = np.array([[-2.,0,0],[2.,0,0],[0,2.,0]])
    test = np.array([[[0,1,-1],[0,1,1],[1,1,1]],base+[0,0,2],
                     [[0,-1,3],[0,1,3],[0,0,5]]])
    np.testing.assert_allclose(geometry(out/'distance.so',test,
        dict(tri=tri,faces=tri,body=base*.001))[0],[0,2,3])
    records = []
    for name,c,kw in fixtures():
        row,a = case(name,c,**kw)
        if row['grip_conflict']:
            continue
        if kind=='chaos':
            for mode in ('stock','reverse'):
                for rep in range(3):
                    records.append(chaos(out,row,a,mode,rep))
        elif kind=='ppf' and row['ppf_ready']:
            records.append(ppf(out,row,a))
        else:
            continue
        r = records[-1]
        print(name,r['status'],r['steps'],*(round(r[k],5) for k in
              ('peak_pct','min_gap_mm','top_travel_mm')),r['first_exit_s'],flush=True)
    target = out/'results'
    target.mkdir(exist_ok=True)
    if kind=='chaos':
        table(target/'cuff-geometry.csv',[case(n,c,**kw)[0] for n,c,kw in fixtures()])
    table(target/('cuff-'+kind+'.csv'),records)


if __name__ == '__main__':
    assert sys.argv[2] in ('chaos','ppf')
    report(Path(sys.argv[1]),sys.argv[2])
