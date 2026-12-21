"""Write shared topology once, then one neutral body per profile for the editor."""
from pathlib import Path
import sys
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'BodyVariants'))
from export_variants import AXES, BASIS, CLIPS


def write(src,out,bodies,poses=True):
    out.mkdir(exist_ok=True)
    ref=np.load(src/bodies[0]/'dense.npz')
    rig=np.load(src/bodies[0]/'bind_cm.npz')
    (out/'profiles.txt').write_text(''.join(b+'\n' for b in bodies))
    (out/'bones.txt').write_text(''.join(name+'\n' for name in rig['labels']))
    with (out/'input.bin').open('wb') as stream:
        rig['parents'].astype('<i4').tofile(stream)
        ref['faces'].astype('<i4').tofile(stream)
        ref['uv'][ref['uv_faces']].astype('<f4').tofile(stream)
        ref['indices'].astype('u1').tofile(stream)
        ref['weights'].astype('<f4').tofile(stream)
    for b in bodies:
        folder=out/b
        folder.mkdir()
        shape=np.load(src/b/'dense.npz')
        binding=np.load(src/b/'bind_cm.npz')
        for key in ('parents','labels'):
            np.testing.assert_array_equal(rig[key],binding[key])
        for key in ('faces','uv','uv_faces','indices','weights'):
            np.testing.assert_array_equal(ref[key],shape[key])
        with (folder/'body.bin').open('wb') as stream:
            shape['vertices_cm'][:,AXES].astype('<f4').tofile(stream)
            (BASIS@binding['local']@BASIS).transpose(0,2,1).astype('<f8').tofile(stream)
        if poses:
            with (folder/'mesh.bin.poses').open('wb') as stream:
                for name in CLIPS:
                    track=np.load(src/b/(name+'.npz'))
                    m=np.broadcast_to(np.eye(4),(len(binding['labels']),4,4)).copy()
                    m[:,:3,:]=track['transform_cm'][int(track['peak'])]
                    (BASIS@m@BASIS).transpose(0,2,1).astype('<f4').tofile(stream)


if __name__=='__main__':
    write(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3:])
