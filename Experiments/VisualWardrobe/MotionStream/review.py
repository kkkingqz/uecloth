"""Audit the shared input, sampled velocities, capture order and transition controls."""
import sys
import zlib
from pathlib import Path
import numpy as np
from feed import motion,Layers
from stream import slices,rows
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'TissueMotion'))
from observations import save,norm,rms


def check(out,dest):
    parts=list(slices(out))
    stats=[]
    summary=[]
    for body in 'SBT':
        def read(mode):
            return np.genfromtxt(out/(mode+'-run')/(body+'.csv'),delimiter=',',names=True,dtype=None)
        ref=read('parts')
        alt=read('control')
        for run in ('whole','alias'):
            np.testing.assert_array_equal(ref,read(run))
        for k in ('frame','matrix_crc','skin_crc','gravity_crc'):
            np.testing.assert_array_equal(ref[k],alt[k])
        n=len(ref)
        feed=Layers(out/'parts',body,out/'parts-run')
        assert len(feed.data)==n
        differences=[]
        speed=[]
        omega=[]
        accel=[]
        stance=np.load(out/'stance.npy')
        for pose in motion(out/'parts',body):
            step=pose.step
            assert np.array_equal(stance[step],pose.support_lr)
            shot=feed.data[step]
            rec=ref[step]
            assert pose.reset==rec['reset'] and step==rec['frame']
            for field,x in zip(('matrix','skin','gravity','spring','strong'),
                               (pose.matrix_cm,shot['base'],*shot['layers']),strict=True):
                assert zlib.crc32(x)==rec[field+'_crc']
            target,dynamic,strong=feed.at(pose)
            active=feed.ids
            a,b,c=shot['layers'].astype(float)*10
            assert np.isfinite(target).all() and np.isfinite(strong).all()
            for residual,total in [(dynamic,b),(strong,c)]:
                differences.append(np.max(abs(target[active]+residual[active]
                                           -shot['base'][active].astype(float)*10-total)))
            assert abs(rms(dynamic[active])-rec['rms_mm'])<.0001
            speed.append(norm(pose.velocity_mm_s).max())
            omega.append(norm(pose.omega_rad_s).max())
            accel.append(norm(pose.acceleration_mm_s2).max())
            if pose.reset:
                assert speed[-1]==omega[-1]==accel[-1]==rec['rms_mm']==0
        assert len(speed)==n
        for key,span,reset in parts:
            a=ref[span]
            b=alt[span]
            assert bool(a['reset'][0])==reset and not a['reset'][1:].any()
            stats.append(dict(body=body,key=key,start=span.start,frames=len(a),reset=int(reset),
                max_rms_mm=max(a['rms_mm']),peak_mm=max(a['peak_mm']),first_rms_mm=a['rms_mm'][0],
                last_rms_mm=a['rms_mm'][-1],first_step_mm=a['delta_step_mm'][0],
                control_first_step_mm=b['delta_step_mm'][0],control_first_rms_mm=b['rms_mm'][0],
                control_diff_frames=int((a['spring_crc']!=b['spring_crc']).sum()),
                joint_speed_mm_s=max(speed[span]),joint_omega_rad_s=max(omega[span]),
                joint_accel_mm_s2=max(accel[span])))
        j=read('jump')
        assert len(j)==244
        clean,dirty=j[61:122],j[183:]
        for k in ('matrix_crc','skin_crc','gravity_crc'):
            np.testing.assert_array_equal(clean[k],dirty[k])
        assert not clean['rms_mm'].any() and dirty['rms_mm'].max()>0
        summary.append(dict(body=body,steps=n,corrected_layers_max_mm=max(differences),
            peak_mm=max(ref['peak_mm']),peak_at=int(ref['peak_mm'].argmax()),
            capped_frames=int((ref['capped']>0).sum()),
            control_diff_frames=int((ref['spring_crc']!=alt['spring_crc']).sum()),
            jump_reset_mm=max(clean['rms_mm']),jump_unsafe_mm=max(dirty['rms_mm']),
            jump_capped=max(dirty['capped']),jump_tail_mm=dirty['rms_mm'][-1]))
        print(summary[-1],flush=True)
    save(dest/'transitions.csv',stats)
    save(dest/'shared.csv',summary)


if __name__=='__main__':
    check(*map(Path,sys.argv[1:]))
