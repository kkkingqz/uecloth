"""01.8.0 transport checks. No solver launch or garment acceptance score."""
import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

import cloth_exchange as ex


def rejected(label, fn, *args):
    try:
        fn(*args)
    except ValueError as err:
        print('rejected',label,str(err))
        return
    raise AssertionError('accepted '+label)


def controls(root):
    index = json.loads((root/'index.json').read_text())
    for item in index:
        scene = ex.load(root/'scenes'/item['name'])
        ex.require(ex.digest(*scene)==item['sha256'],'wrong index entry')

    def get(prefix):
        path, = (root/'scenes').glob(prefix+'*')
        return ex.load(path)

    # A change to the state of creation must survive even with identical starts.
    m,a = get('stretch_2d')
    _,b = get('stretch_transfer')
    np.testing.assert_array_equal(a['start_m'],b['start_m'])
    np.testing.assert_allclose([np.ptp(q[:,2]) for q in (a['build_m'],b['build_m'],a['start_m'])],
                               [.2592,.24,.2592])
    np.testing.assert_allclose(a['mass_kg'].sum(),.002448)

    m,a = get('across_AA_00mN_15mm_s04_width54')
    uv = a['uv_m'][a['seam_pairs']]
    np.testing.assert_allclose(np.linalg.norm(np.diff(uv,axis=0),axis=2).sum(0),[.06,.054],atol=2e-8)
    rejected('units',ex.validate,dict(m,units='cm'),a)
    rejected('axes',ex.validate,dict(m,material_axes=['warp','weft']),a)
    rejected('version',ex.validate,dict(m,version='unknown'),a)
    rejected('winding',ex.validate,m,dict(a,uv_m=a['uv_m'][:,::-1]))
    rejected('indices',ex.validate,m,dict(a,tri=a['tri']-1))
    rejected('corners',ex.validate,m,dict(a,uv_tri=np.roll(a['uv_tri'],1,axis=0)))
    rejected('unwelded',ex.validate,m,dict(a,seam_pairs=a['seam_pairs'][1:]))
    rejected('mass',ex.validate,m,dict(a,mass_kg=a['mass_kg']*1000))
    rejected('nonfinite',ex.validate,m,dict(a,start_m=a['start_m']*np.nan))
    with TemporaryDirectory() as tmp:
        path = Path(tmp)/'data'
        ex.save(path,m,a)
        np.savez(path/'data.npz',**dict(a,cap=a['cap']*.5))
        rejected('tamper',ex.load,path)

    m,a = get('along_AB_16mN_15mm_s04_w50_two')
    np.testing.assert_array_equal(a['cap'],np.where(a['panel']==1,.02,.1))
    m,a = get('along_AB_16mN_15mm_s04_w50_right')
    seam = a['uv_node'][a['seam_pairs'][:,0]]
    np.testing.assert_array_equal(a['mix_b'][seam],.5)
    np.testing.assert_equal(np.intersect1d(seam,a['pins']).size,0)
    np.testing.assert_array_equal(a['load_weights'][seam],0.)
    f,_,_,_ = ex.step_inputs(a,70,0,4)
    np.testing.assert_allclose(f.sum(0),[0,0,-.016])
    rejected('direction',ex.validate,m,dict(a,force_N=-a['force_N']))
    rejected('missing force',ex.validate,m,dict(a,load_weights=a['load_weights']*0))
    _,a = get('crush')
    np.testing.assert_allclose((a['pin_target_m'][75]-a['pin_target_m'][0])[:,2].max(),.06)
    np.testing.assert_equal(a['force_N'].any(),False)

    # Transport a moving collider with a known midpoint and a static clamp.
    m,a = get('flat')
    body = np.repeat(a['build_m'][None,:3],361,axis=0)
    body[:,2] = a['build_m'][5]
    body[1:,:,1] += .01
    moved = dict(a,body_m=body,body_tri=np.array([[0,1,2]],'<i4'))
    with TemporaryDirectory() as tmp:
        path = Path(tmp)/'motion'
        ex.save(path,m,moved)
        target = ex.step_inputs(ex.load(path)[1],0,1,4)[3]
        np.testing.assert_allclose(target,body[0]+[0,.005,0])

    # Analytic shear independent of the forward model.
    for prefix,travel,expected in [('slide_+00_16',24.18,[10.581,2.010,.10075]),
                                   ('slide_-45',12.35,[5.278,5.272,.00265])]:
        m,a = get(prefix)
        x = a['build_m'].copy()
        x[:,0] += (x[0,2]-x[:,2])*travel/120
        p,u,v,s = ex.deformation(x,a['tri'],a['uv_m'][a['uv_tri']])
        np.testing.assert_allclose([100*p.max(),100*max(u.max(),v.max())],expected[:2],atol=.001)
        np.testing.assert_allclose(abs(s).max(),expected[2],atol=.00001)

    # Identical 60 Hz samples hide a single 20% excursion at 120 Hz.
    m,a = get('flat')
    scene = dict(m,abs_green_limits=[.105,.105,.05]),a
    ex.validate(*scene)
    info = ex.result(scene,'diagnostic','1','CPU',{})
    frames = np.repeat(a['start_m'][None],361,axis=0)
    ref = info,dict(time_s=a['time_s'],position_m=frames)
    x = np.repeat(a['start_m'][None],721,axis=0)
    x[1,:,2] *= 1.2
    track = dict(time_s=np.arange(721)/120,position_m=x,step_s=np.full(720,.001),
                 reaction_N=np.zeros((720,3)),penetration_m=np.zeros(720),self_pairs=np.zeros(720,'<i4'))
    track['self_pairs'][1] = 3
    ex.validate(info,track)
    data,curve,_ = ex.measure(scene,(info,track))
    np.testing.assert_allclose([data['peak_pct'],data['frame_peak_pct'],data['over_ms'],
                                curve['fiber_boundary_or_outside_pct'][1],data['self_pairs_ms']],
                               [20,0,1000/120,100,1000/120],atol=1e-8)
    np.testing.assert_equal(ex.compare(scene,(info,track),ref)['max_node_delta_mm'],0)
    rejected('wrong case',ex.check_run,(m,a),ref)
    rejected('clock',ex.validate,info,dict(track,time_s=track['time_s'][::-1]))
    truncated = dict(time_s=track['time_s'][:-1],position_m=x[:-1])
    rejected('incomplete',ex.check_run,scene,(info,truncated))
    x[1,0,0] += .001
    rejected('pin drift',ex.check_run,scene,(info,track))
    for reason in ex.OUTCOMES[1:]:
        failed = ex.result(scene,'diagnostic','1','CPU',{},reason,'synthetic')
        ex.validate(failed,{})
        rejected(reason,ex.check_run,scene,(failed,{}))
    print('verified scenes',len(index),'and analytical controls')


def check_arm(source):
    # Exercise the body channel alone. B03 has no author-provided flat chart.
    info = json.loads((source/'manifest.json').read_text())['B03_A_sport']
    path = source/info['file']
    ex.require(hashlib.sha256(path.read_bytes()).hexdigest()==info['sha256'],'B03 input')
    with np.load(path,allow_pickle=False) as archive:
        body = archive['body_m'].astype(float)*[1,-1,1]
    recorded = np.memmap(source/'B03_A_sport.raw',mode='r',dtype='<f4').reshape(2401,-1,3)
    np.testing.assert_equal(body.shape,(601,696,3))
    arrays = dict(body_m=body,pin_target_m=np.empty((601,0,3)),load_weights=np.empty(0),
                  gravity_m_s2=np.zeros((600,3)),force_N=np.zeros((600,3)))
    err = 0.
    for step in range(2401):
        frame,k = divmod(step-1,4)
        target = body[0] if step==0 else ex.step_inputs(arrays,frame,k,4)[3]
        actual = recorded[step,:696]*[.01,-.01,.01]
        err = max(err,np.linalg.norm(target-actual,axis=1).max())
    ex.require(err<1.e-6,'pose mismatch')
    print('B03 2401 poses, maximum node error in mm',err*1000)


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('root',type=Path)
    parser.add_argument('--arm',type=Path)
    opts = parser.parse_args()
    controls(opts.root)
    if opts.arm:
        check_arm(opts.arm)
