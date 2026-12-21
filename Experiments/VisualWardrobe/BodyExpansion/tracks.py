"""Package only skeletal channels. No garment or rig from B/S/T is used as the target."""
from pathlib import Path
import sys
import tempfile

import numpy as np
from package_io import Package
from prepare_motion import matrices, write_pack
from MotionStream.stream import guided, slices


def build(root, key):
    folder = root/key
    bundle = folder/'fit/package'
    package = Package(bundle)
    assert package.body == key
    rig = package.get('body')
    path = root/'body'/key
    clips = {k:np.load(path/(k+'.npz'))['transform_cm'] for k in ('arms_up','bend')}
    # V02.1 turn in place is a rigid rotation around the pelvic pivot.
    # Keep the exact angular samples from the known 2403 sequence.
    reads = []
    yaw = matrices(Path('Artifacts/makehuman104/pack'),['yaw'],reads,'B')['yaw'].copy()
    np.testing.assert_allclose(yaw[:,:,:,:3]-yaw[:,:1,:,:3],0.,atol=1.e-6)
    pivot = rig['bone_heads_cm'][list(rig['labels']).index('pelvis.L')]
    yaw[:,:,:,3] = pivot-yaw[:,:,:,:3]@pivot
    clips['yaw'] = yaw
    gait = folder/'gait'
    segments = list(slices(gait))
    m = guided(gait,key,segments[-1][1].stop)
    parts = {name:m[span] for name,span,_ in segments if name in ('quick_down','quick_up','slow_down')}
    np.testing.assert_array_equal(parts['slow_down'][-1],parts['quick_down'][-1])
    for target, tracks in [('pack',clips),('gait/parts',parts)]:
        dst = root/target
        dst.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            work = Path(tmp)
            (work/'main').mkdir()
            write_pack(bundle,work,tracks,2403)
            src = work/'main/motion'
            index = dst/'clips.txt'
            if index.exists():
                assert index.read_bytes()==(src/'clips.txt').read_bytes()
            else:
                (src/'clips.txt').rename(index)
            (src/(key+'.bin')).rename(dst/(key+'.bin'))
            for k, v in matrices(dst,tracks,[],key).items():
                np.testing.assert_array_equal(v,tracks[k].astype('f'))
    np.savez(dst/(key+'.rig.npz'),labels=rig['labels'],parents=rig['parents'],heads_cm=rig['bone_heads_cm'])


if __name__ == '__main__':
    build(Path(sys.argv[1]), sys.argv[2])
