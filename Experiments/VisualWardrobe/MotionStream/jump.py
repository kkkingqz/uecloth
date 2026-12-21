"""Identical 20 cm horizontal relocation after a standing pose, with and without reset."""
from pathlib import Path
import sys
import numpy as np
from stream import unpack


def build(out):
    folder=out/'jump'
    folder.mkdir()
    source=out/'parts'
    profiles=(source/'profiles.txt').read_text()
    (folder/'profiles.txt').write_text(profiles)
    (folder/'clips.txt').write_text('start\nend\n')
    (folder/'route.txt').write_text('reset start\nreset end\nreset start\ncontinue end\n')
    for b in profiles.splitlines():
        header,_,clips=unpack(source,b)
        pose=np.repeat(clips['rest'][:1],61,axis=0)
        with (folder/(b+'.bin')).open('xb') as f:
            f.write(header[:16]+(2).to_bytes(4,'little')+header[20:])
            for _ in range(2):
                f.write(len(pose).to_bytes(4,'little'))
                pose.tofile(f)
                pose[:,:,0,3]+=20


if __name__=='__main__':
    build(Path(sys.argv[1]))
