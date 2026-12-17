"""Analyze PPF accepted steps separately from its interpolated video frames."""
import csv
import ctypes as ct
import json
from pathlib import Path
import sys

import numpy as np

import cloth_exchange as ex
from ppf_cases import table
from ppf_run import CONTROL


def clearance(lib,x,tri,polygon):
    # All triangles lie within the cylinder height and project into a half-plane
    # away from the axis. Hence it suffices to test every projected cloth edge.
    edges = np.unique(np.sort(np.vstack((tri[:,[0,1]],tri[:,[1,2]],tri[:,[2,0]])),axis=1),axis=0)
    edges = np.ascontiguousarray(edges,np.int32)
    f = ct.CDLL(str(lib.resolve())).gap
    real = np.ctypeslib.ndpointer(dtype=np.float64,flags='C_CONTIGUOUS')
    f.argtypes = [ct.c_int]*4+[real,np.ctypeslib.ndpointer(np.int32,flags='C_CONTIGUOUS'),real,real]
    f.restype = None
    result = np.empty(len(x))
    f(len(x),x.shape[1],len(edges),len(polygon),np.ascontiguousarray(x),edges,
      np.ascontiguousarray(polygon),result)
    return result*1000


def tests(out):
    poly = np.array([[-1.,-1,0],[1.,-1,0],[1.,1,0],[-1.,1,0]])
    x = np.array([[[-2.,2,0],[2.,2,0],[2.,3,0]],
                  [[-2.,0,0],[2.,0,0],[2.,3,0]],
                  [[2.,2,0],[3.,2,0],[2.,3,0]]])
    np.testing.assert_allclose(clearance(out/'gap.so',x,np.array([[0,1,2]]),poly),
                               [1000.,0.,1000*np.sqrt(2)])


def audit(folder,a,cfg):
    data = folder/'session/bin'
    def mesh(prefix,x,tri):
        v = np.fromfile(data/(prefix+'vert.bin'),'<f8').reshape(-1,3)
        t = np.fromfile(data/(prefix+'tri.bin'),'<u8').reshape(-1,3)
        order = np.linalg.norm(v[:,None]-x,axis=2).argmin(axis=1)
        np.testing.assert_array_equal(np.sort(order),np.arange(len(x)))
        np.testing.assert_allclose(v,x[order],atol=1e-8,rtol=0)
        np.testing.assert_array_equal(order[t],tri)
        return order
    order = mesh('',a['start'],a['tri'])
    if len(a['body']):
        mesh('static_',a['body'],a['faces'])
    if cfg['static_rest']:
        np.testing.assert_array_equal(np.fromfile(data/'rest_vert_mask.bin','u1'),np.ones(len(order)))
        np.testing.assert_allclose(np.fromfile(data/'rest_vert.bin','<f8').reshape(-1,3),
                                   a['rest'][order],atol=1e-9,rtol=0)
    else:
        ex.require(not (data/'rest_vert.bin').exists(),'unexpected rest')
    for key,value in cfg['cloth'].items():
        t = np.fromfile(data/'param'/('tri-'+key+'.bin'),'<f4')
        ex.require(len(t)==len(a['tri']),'material count')
        np.testing.assert_allclose(t,value,rtol=1e-6)
        if len(a['body']) and key in ('contact-offset','contact-gap','friction'):
            np.testing.assert_allclose(np.fromfile(data/'param'/('static-'+key+'.bin'),'<f4'),value)
    return np.argsort(order)


def video(run,order):
    t = np.loadtxt(run/'data/frame_to_time.out',ndmin=2)[:,1]
    x = np.stack([np.fromfile(run/f'vert_{i}.bin','<f4').reshape(-1,3)[order]
                  for i in range(len(t))]).astype(float)
    return t,x


def analyze(out,folder,suite):
    cfg = json.loads((folder/'case.json').read_text())
    a = dict(np.load(folder/'input.npz',allow_pickle=False))
    name = folder.name
    order = audit(folder,a,cfg)
    cap = cfg['cloth']['strain-limit']
    r = folder/'driver'
    code = json.loads((folder/'driver.json').read_text())['code']
    log = (folder/'driver.log').read_text()
    ex.require('cuda: device 0 is NVIDIA' in log,'no NVIDIA backend')
    status = 'timeout' if code=='timeout' else ('solver_error' if code else 'complete')
    row = dict(case=name,status=status,body_mm=cfg['body_mm'],start_mm=cfg['start_mm'],
               offset_mm=2000*cfg['cloth']['contact-offset'],cap=cap,hz=cfg['solver']['fps'],
               initial_pct=100*ex.deformation(a['start'],a['tri'],a['uv'])[0].max(),
               mass_g=np.loadtxt(r/'data/total_mass.out',ndmin=2)[0,1]*1000)
    keys = ('steps seconds peak_pct peak_s peak_face over10_steps first_sigma max_sigma '
            'max_sigma_error video_peak_pct video_frames min_gap_mm gap_at_end_mm offset_shortfall_mm '
            'loss_of_wrap end_margin_mm end_length_mm edge_z_mm edge_final_mm '
            'top_z_mm tail_speed_mm_s max_video_delta_mm official_peak_pct '
            'official_length_mm official_gap_mm official_edge_mm')
    row.update(dict.fromkeys(keys.split(),''))
    if code:
        if name in CONTROL:
            ex.require(json.loads((folder/'official.json').read_text())['code']==code,'release disagrees on failure')
        row['steps'] = (r/'accepted.bin').stat().st_size//(8+12*len(order))
        return row
    ex.require((r/'finished.txt').exists(),'missing finish')
    rec = np.fromfile(r/'accepted.bin',dtype=[('time','<f8'),('v','<f4',(len(order),3))])
    t = np.r_[0.,rec['time']]
    tv,v = video(r,order)
    x = np.concatenate((v[:1],rec['v'][:,order]))
    np.testing.assert_allclose(x[0],a['start'],rtol=0,atol=1e-7)
    dt = np.loadtxt(r/'data/advance.final_dt.out',ndmin=2)
    sig = np.loadtxt(r/'data/advance.max_sigma.out',ndmin=2)[:,1]
    ex.require(len(rec)==len(dt) and len(tv)==cfg['solver']['frames']+1 and
               np.isfinite(x).all() and (np.diff(t)>0).all() and t[-2]<tv[-1]<=t[-1],
               'step recording')
    np.testing.assert_allclose(np.diff(t),dt[:,1],atol=1e-8)
    def peak(x):
        return ex.deformation(x,a['tri'],a['uv'])[0]*100
    principal = peak(x)
    # PPF logs the largest singular value at the start of every advance.
    # Without a separate rest pose, PPF adopts the stretched input itself.
    expected = principal[:-1].max(1)*.01+1
    if not cfg['static_rest']:
        expected = ex.deformation(x[:-1],a['tri'],a['start'][a['tri']][:,:,[0,2]])[0].max(1)+1
    np.testing.assert_allclose(sig,expected,rtol=0,atol=3e-6)
    row['max_sigma_error'] = np.max(abs(sig-expected))
    worst = np.unravel_index(principal[1:].argmax(),principal[1:].shape)
    k = worst[0]+1
    ring = bool(cfg['body_mm'])
    n = 32 if ring else 5
    def lengths(x):
        z=x.reshape(len(x),-1,n,3)
        if ring:
            return np.linalg.norm(z-np.roll(z,1,axis=2),axis=3).sum(2).mean(1)*1000
        return np.linalg.norm(np.diff(z,axis=1),axis=3).sum(1).mean(1)*1000

    def edge(x):
        return (x[:,-n:,2]-x[0,-n:,2]).mean(1)*1000

    gaps = np.full(len(x),np.nan)
    if ring:
        body = a['body']
        margin = min(x[:,:,2].min()-body[:,2].min(),body[:,2].max()-x[:,:,2].max())
        ex.require(margin>0,'outside side wall')
        for chunk in np.array_split(x,max(1,len(x)//80)):
            faces = chunk[:,a['tri'],:2]
            ex.require((np.sum(faces*faces.mean(axis=2,keepdims=True),axis=3)>0).all(),
                       'face spans the axis')
        xy = x.reshape(len(x),-1,n,3)[:,:,:,:2]
        other = np.roll(xy,-1,axis=2)
        theta = np.arctan2(xy[...,0]*other[...,1]-xy[...,1]*other[...,0],
                           np.sum(xy*other,axis=-1))
        wrap = np.rint(theta.sum(2)/(2*np.pi))
        gaps = clearance(out/'gap.so',x,a['tri'],body[:n])
        row.update(min_gap_mm=gaps.min(),gap_at_end_mm=gaps[-1],
                   offset_shortfall_mm=max(0.,row['offset_mm']-gaps.min()),
                   loss_of_wrap=int((wrap!=1).any(axis=1).sum()),end_margin_mm=margin*1000)
    if name in CONTROL:
        off = folder/'official'
        ex.require((off/'finished.txt').exists(),'incomplete official replay')
        to,y = video(off,order)
        np.testing.assert_array_equal(to,tv)
        row.update(max_video_delta_mm=1000*np.linalg.norm(y-v,axis=2).max(),
                   official_peak_pct=peak(y[1:]).max(),official_length_mm=lengths(y)[-1],
                   official_edge_mm=edge(y)[-1])
        if ring:
            row['official_gap_mm']=clearance(out/'gap.so',y,a['tri'],a['body'][:n]).min()
    tail = tv[1:]>tv[-1]-.5
    speed = np.linalg.norm(np.diff(v,axis=0)[tail],axis=2)*1000*cfg['solver']['fps']
    row.update(steps=len(rec),seconds=t[-1],peak_pct=principal[k].max(),peak_s=t[k],
               peak_face=worst[1],over10_steps=int((principal[1:].max(1)>.10*100).sum()),
               first_sigma=sig[0],max_sigma=sig.max(),video_peak_pct=peak(v[1:]).max(),
               video_frames=len(tv)-1,end_length_mm=lengths(v)[-1],edge_z_mm=edge(v).max(),
               edge_final_mm=edge(v)[-1],top_z_mm=(v[-1,:n,2]-v[0,:n,2]).mean()*1000,
               tail_speed_mm_s=speed.max())
    np.savez_compressed(folder/'metrics.npz',t=t,peak_pct=principal.max(1),gap_mm=gaps,
                        length_mm=lengths(x),edge_mm=edge(x),tv=tv,video_edge_mm=edge(v))
    if name in ('flat','as_built','stretch_2d','stretch_transfer'):
        scene = ex.load(suite/'scenes'/cfg['source'])
        # Preserve all accepted steps inside [0,6] and add the exact common
        # timestamps from the native frame stream. Retain the overshoot raw.
        clock = scene[1]['time_s']
        z = ex.sample_indices(clock,tv)
        keep = (t<clock[-1]) & (np.abs(t-np.round(t*60)/60)>1e-10)
        times = np.r_[t[keep],clock]
        ids = np.argsort(times)
        states = np.concatenate((x[keep],v[z]))
        data = dict(time_s=times[ids],position_m=states[ids])
        meta = ex.result(scene,'ZOZO PPF with TRP step log','2026-12-16-19-06','CUDA',
                         dict(cfg,common_60hz='PPF frame output',other_times='accepted'))
        ex.check_run(scene,(meta,data))
        ex.save(out/'exchange'/name,meta,data)
    return row


def main(out,suite):
    tests(out)
    rows = [analyze(out,f,suite) for f in sorted((out/'cases').iterdir())]
    with (out/'bvh.csv').open() as stream:
        bvh = {r['case']:r for r in csv.DictReader(stream)}
    for r in rows:
        if r['status']=='complete':
            ex.require(int(bvh[r['case']]['accepted'])==r['steps'],'BVH step count')
    table(out/'ppf.csv',rows)
    print(len(rows),'cases',sum(r['steps'] for r in rows),'accepted steps')


if __name__=='__main__':
    main(*map(Path,sys.argv[1:]))
