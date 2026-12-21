"""One variable in the skeleton stream. Never touch the archived motion or outfit."""
import sys
from pathlib import Path
import numpy as np
from costs import save
from package_io import Package
from prepare_motion import write_pack
from sequence import route


def follow(matrices, rig, gain):
    out = matrices.copy()
    names = list(rig['labels'])
    spine = names.index('spine02')
    trunk = matrices[:,spine].astype(float)
    up = trunk[:,:,2]
    up /= np.linalg.norm(up,axis=1)[:,None]
    for side in 'LR':
        breast = names.index('breast.'+side)
        shoulder = names.index('upperarm01.'+side)
        assert rig['parents'][breast] == spine
        # Skin matrices map rest points to the current pose in cm.
        # Remove motion of the trunk at the same point, including tilt.
        point = np.r_[rig['bone_heads_cm'][shoulder],1.]
        motion = (matrices[:,shoulder] - matrices[:,spine]).astype(float) @ point
        height = (motion * up).sum(1)
        height[height < .001] = 0.
        out[:,breast,:,3] += gain*height[:,None]*up
    return out


def create(cache, dst, gain, repeats):
    p = Package(cache)
    rig = p.get('body')
    seq, reads, version = route(p)
    assert version == 2403 and gain in (0.,.25,.5)
    save(dst/'tracks.csv', reads)
    clips = {key:follow(t,rig,gain) for key,t in seq.items()}
    whole = np.concatenate(list(clips.values()))
    ref = np.concatenate(list(seq.values()))
    assert len(whole)==390
    np.testing.assert_array_equal(whole[:36],ref[:36])
    np.testing.assert_array_equal(whole[:,:,:,:3],ref[:,:,:,:3])
    if gain:
        assert np.max(np.abs(whole-ref)) > 1
    else:
        np.testing.assert_array_equal(whole,ref)
    write_pack(cache,dst,{**clips,'whole':whole},version)
    np.save(dst/'joined.npy',whole)
    (dst/'main/motion/joined.txt').write_text('reset stand\n'+''.join(
        'continue '+key+'\n' for key in list(clips)[1:]))
    (dst/'main/plan.txt').write_text(''.join(
        f'W09_W21_fast{i} W09_W21 joined full all base 390 4 4 1 1 0 3 0 999\n'
        for i in range(repeats)))


if __name__ == '__main__':
    create(Path(sys.argv[1]),Path(sys.argv[2]),float(sys.argv[3]),int(sys.argv[4]))
