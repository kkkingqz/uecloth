"""One sequence of skeletal inputs, with and without explicit resets at handoffs."""
from pathlib import Path
import sys
import numpy as np
from prepare_motion import root,stream,save,matrices,write_pack,WARM

def compose(a,b):
    # Apply the arm pose in the unbent frame, then bend the entire upper chain.
    t=a[...,:3]@b
    t[...,3]+=a[...,3]
    return t

def route(body='B'):
    reads=[]
    a=matrices(root/'2026-12-20_13-03-24Z_V02_5_Frame_Pacing_and_New_Motion/pack',
               ['arms_up','bend','yaw'],reads,body)
    b=matrices(stream/'parts',['slow_down','quick_down','quick_up'],reads,body)
    np.testing.assert_array_equal(b['slow_down'][-1],b['quick_down'][-1])
    lift=a['arms_up'][16:70]
    bent=compose(a['bend'][16:70],lift[-1])
    back=compose(a['bend'][68:14:-1],a['arms_up'][68:14:-1])
    turn=a['yaw'][1:31]
    seq=dict(stand=np.tile(np.eye(3,4,dtype='f'),(WARM,104,1,1)),
             lift=lift,bend=bent,return_up=back,down=b['slow_down'],rise=b['quick_up'],
             turn=turn,stop=np.repeat(turn[-1:],90,axis=0))
    return seq,reads

def prepare(cache,out):
    from package_io import Package
    seq,reads=route(Package(cache).body)
    save(out/'tracks.csv',reads)
    whole=np.concatenate(list(seq.values()))
    assert len(whole)<=500
    r=whole[:,:,:,:3]
    assert abs(r@r.swapaxes(-1,-2)-np.eye(3)).max()<2.e-5 and np.linalg.det(r).min()>.9999
    save(out/'segments.csv',[dict(key=k,first=sum(len(seq[q]) for q in list(seq)[:i]),frames=len(v))
                             for i,(k,v) in enumerate(seq.items())])
    write_pack(cache,out,{**seq,'whole':whole})
    for mode in ['joined','cold']:
        lines=[]
        for j,k in enumerate(seq):
            op='reset' if not j or mode=='cold' else 'continue'
            lines.append(f'{op} {k}\n')
        (out/'main/motion'/(mode+'.txt')).write_text(''.join(lines))
        np.save(out/(mode+'.npy'),whole)
    plan=[]
    for uid in ['W09_W44','W09_W21']:
        for mode in ['joined','cold','repeat']:
            clip='cold' if mode=='cold' else 'joined'
            plan.append(f'{uid}_{mode} {uid} {clip} full all base {len(whole)} 4 4 1 1 0 3 0 999\n')
    (out/'main/plan.txt').write_text(''.join(plan))

if __name__=='__main__':
    prepare(*map(Path,sys.argv[1:]))
