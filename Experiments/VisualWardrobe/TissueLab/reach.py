"""Append a skeletal clip to a copy of a V02.4 pack, without re-exporting any surfaces."""
import sys
import struct
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'Reserve'))
from motion import read_body_mesh, compose, drive


def reach(labels,parents,binding):
    # Smooth attack, quick reversal and brake, 1 s hold, recovery, 0.8 s at rest.
    def ramp(start,end):
        t=np.clip((np.arange(181)-start)/(end-start),0,1)
        return t*t*(3-2*t)
    up=ramp(6,30)
    reverse=ramp(30,48)
    back=ramp(108,132)
    twist=34*up-58*reverse+24*back
    lift=up-.3*reverse-.7*back
    local={}
    for j in ('spine04','spine03','spine02','spine01'):
        local[j]=Rotation.from_euler('zx',np.c_[twist/4,4*lift],degrees=True).as_matrix()
    local['upperarm01.L']=Rotation.from_euler('x',-75*lift[:,None],degrees=True).as_matrix()
    local['lowerarm01.L']=Rotation.from_euler('x',-14*lift[:,None],degrees=True).as_matrix()
    assert local.keys() <= set(labels)
    m=np.zeros((len(up),len(labels),3,4))
    m[:,0,:,:3]=np.eye(3)
    for i,p in enumerate(parents[1:],1):
        m[:,i,:,:3]=m[:,p,:,:3]@local.get(labels[i],np.eye(3))
    result=drive(m,parents,binding)[0].astype('<f4')
    assert result.shape==(181,len(labels),3,4) and np.isfinite(result).all()
    assert (result[48:109]==result[48]).all() and (result[132:]==result[0]).all()
    return result


def append(src,dst,editor,motion):
    keys=(src/'clips.txt').read_text().splitlines()
    assert len(keys)==15 and 'reach' not in keys
    profiles=(src/'profiles.txt').read_text()
    dst.mkdir()
    for body in profiles.splitlines():
        with np.load(motion/body/'rig.npz') as rig:
            parents=rig['parents']
            binding=compose(read_body_mesh(editor,body)[1],parents)
            clip=reach(rig['labels'],parents,binding)
        name=body+'.bin'
        original=(src/name).read_bytes()
        assert struct.unpack_from('<i',original,16)==(len(keys),)
        with (dst/name).open('xb') as f:
            f.write(original[:16]+struct.pack('<i',len(keys)+1)+original[20:])
            f.write(struct.pack('<i',len(clip)))
            clip.tofile(f)
        print(body,len(clip),clip.nbytes+4,flush=True)
    (dst/'clips.txt').write_text('\n'.join(keys+['reach'])+'\n')
    (dst/'profiles.txt').write_text(profiles)


if __name__=='__main__':
    append(*map(Path,sys.argv[1:]))
