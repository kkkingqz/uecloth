"""Pass shoulder joint metadata separately, keeping unmodified 2403 animation samples."""
from pathlib import Path
import shutil
import struct
import sys
import numpy as np

from TissueLab.layout import layout
from package_io import Package
from prepare_motion import write_pack
from sequence import route


def sidecar(folder, body, labels, parents, heads):
    if layout(labels) != (2403,12) or np.shape(heads)!=(104,3):
        raise ValueError('Expected MakeHuman 104 rig with shoulder pivots')
    with (folder/(body+'.bin')).open('rb') as f:
        if struct.unpack('<i',f.read(4))[0]!=2403:
            raise ValueError('Wrong animation format')
    names = list(labels)
    spine = names.index('spine02')
    data = struct.pack('<ii',2403,spine)
    for side in 'LR':
        arm = names.index('upperarm01.'+side)
        breast = names.index('breast.'+side)
        if parents[breast]!=spine or not np.isfinite(heads[arm]).all():
            raise ValueError('Invalid shoulder rig')
        data += struct.pack('<ii3d',arm,breast,*heads[arm])
    (folder/(body+'.shoulder')).write_bytes(data)


def studio(resources,dst):
    pack = resources/'pack'
    dst.mkdir()
    for filename in ('profiles.txt','clips.txt'):
        shutil.copyfile(pack/filename,dst/filename)
    for body in (pack/'profiles.txt').read_text().splitlines():
        shutil.copyfile(pack/(body+'.bin'),dst/(body+'.bin'))
        with np.load(resources/'gait/parts'/(body+'.rig.npz')) as rig:
            sidecar(dst,body,rig['labels'],rig['parents'],rig['heads_cm'])


def dressed(cache,dst,uid,check):
    p = Package(cache)
    rig = p.get('body')
    p.open(uid)
    seq,_,version = route(p)
    clips = {k:seq[k] for k in ('stand','lift')}
    if not check:
        clips['hold'] = np.repeat(seq['lift'][-1:],60,axis=0)
        clips['lower'] = seq['lift'][::-1].copy()
    frames = np.concatenate(list(clips.values()))
    write_pack(cache,dst,{**clips,'whole':frames},version)
    sidecar(dst/'main/motion',p.body,rig['labels'],rig['parents'],rig['bone_heads_cm'])
    np.save(dst/'joined.npy',frames)
    (dst/'main/motion/joined.txt').write_text('reset stand\n'+''.join(
        'continue '+name+'\n' for name in list(clips)[1:]))
    mode = 'bound' if uid=='W09' else 'base'
    (dst/'main/plan.txt').write_text(''.join(
        f'{uid}_fast{i} {uid} joined full all {mode} {len(frames)} 4 4 1 1 0 3 0 999\n'
        for i in range(3 if check else 1)))


if __name__=='__main__':
    if sys.argv[1]=='studio':
        studio(Path(sys.argv[2]),Path(sys.argv[3]))
    else:
        dressed(Path(sys.argv[2]),Path(sys.argv[3]),sys.argv[4],sys.argv[1]=='check')
