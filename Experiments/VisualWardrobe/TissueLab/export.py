"""Pack rest data and bone transforms. No surface trajectories or UE driver tracks."""
from pathlib import Path
import sys
import numpy as np

lab=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(lab))
sys.path.insert(0,str(lab/'Reserve'))
from SecondaryMotion.prepare import anchors
from TissueLab.layout import layout
from motion import read_body_mesh, compose, drive, knee_weights, elbow_weights

ZONES='chest abdomen flank back glute thigh upperarm forearm calf'.split()
CLIPS=['stand','arms_up','bend','bend_arms','elbow','squat','fast','turn','yaw','walk',
       'wide_step','sit','leg_out','roll','motion']


def export(dst,pose,editor,motion,roll,basis,body):
    rig=dict(np.load(motion/body/'rig.npz'))
    cache=dict(np.load(basis/body/'basis.npz'))
    ids=cache['ids']
    p,bind,skin,_=read_body_mesh(editor,body)
    np.testing.assert_allclose(p,rig['vertices_cm'],atol=.00001)
    joints=len(rig['labels'])
    version, slots=layout(rig['labels'])
    assert skin['weights'].shape==(68558,slots) and len(ids)==26767
    np.testing.assert_array_equal(rig['labels'][cache['reps']],cache['bones'])
    assert np.max(np.count_nonzero(cache['weights'],axis=1))<=16
    labels=cache['zones']
    np.testing.assert_array_equal(labels,rig['zones'][1:])
    group=[ZONES.index(k.split('.')[0]) for k in labels]
    coeff=anchors(rig,cache)
    wt=cache['weights']
    corrections=[]
    for terms,strength in ((knee_weights,1.),(elbow_weights,.94)):
        for ix,a,b,t,w in terms(p.astype(float)*10,rig):
            corrections.extend((i,a,b,x,y*strength) for i,x,y in zip(ix,t,w,strict=True))
    binding=compose(bind,rig['parents'])
    clips={c:np.load(pose/body/(c+'.npz'))['transform_cm'] for c in CLIPS if (pose/body/(c+'.npz')).exists()}
    clips['motion']=np.load(motion/body/'targets.npz')['m']
    clips['roll']=np.load(roll/body/'targets.npz')['m']
    # V02.1 matched windows. Include the approach and held frames for playback.
    clips['fast']=clips['motion'][120:262] if body=='S' else clips['motion'][156:218]
    clips['yaw']=clips['motion'][261:] if body=='S' else clips['motion'][217:]
    with (dst/(body+'.bin')).open('xb') as f:
        def put(data,dtype='<f4'):
            a=np.asarray(data,dtype=dtype)
            assert np.isfinite(a).all()
            a.tofile(f)
        put([version,len(p),len(ids),len(corrections),len(CLIPS)],'<i4')
        put(p)
        put(rig['faces'],'<i4')
        put(skin['indices'],'u1')
        put(skin['weights'])
        put(corrections)
        put(ids,'<i4')
        put(group,'<i4')
        put(cache['reps'],'<i4')
        put(coeff,'<f8')
        put(wt)
        put(np.stack([cache['left'],cache['supine'],-cache['stand']],axis=1)*.1)
        for key in CLIPS:
            m=drive(clips[key],rig['parents'],binding)[0]
            put([len(m)],'<i4')
            put(m)
    print(body,len(corrections),[(c,len(clips[c])) for c in CLIPS],flush=True)


if __name__=='__main__':
    dst,pose,editor,motion,roll,basis=map(Path,sys.argv[1:7])
    dst.mkdir()
    for b in 'SBT':
        export(dst,pose,editor,motion,roll,basis,b)
    (dst/'profiles.txt').write_text('S\nB\nT\n')
    (dst/'clips.txt').write_text('\n'.join(CLIPS)+'\n')
