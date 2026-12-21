from concurrent.futures import ProcessPoolExecutor
from measure import frame_data
from pathlib import Path
import json, sys
import numpy as np
from setup_case import matrix, extras


def control(args):
    root,dest,b,code,block=args
    source=matrix/b
    folder=root/f'Archive_{b}_{code}_{block}'
    base=source/f'block{block}'
    if not folder.exists():
        m=extras(dict(np.load(source/(code+'.npz'))),'plain',0)
        (folder/'motion').mkdir(parents=True)
        np.savez(folder/'meta.npz',**m)
        (folder/(code+'.npz')).symlink_to(source/(code+'.npz'))
        for name in ['targets.npz',code]:
            (folder/'motion'/name).symlink_to(base/name)
        clips=json.loads((base/'clips.json').read_text())
        selected={'settle':[0,121]}
        for key in (['stand','walk'] if block==0 else ['squat']):
            selected[key]=clips[key]
        (folder/'motion/clips.json').write_text(json.dumps(selected))
        (folder/'case.json').write_text(json.dumps(dict(code=code,body=b,mode='archive',block=block)))
    frame_data(folder,root/'contact.so',dest)


if __name__=='__main__':
    out=Path(sys.argv[1])
    dest=out/sys.argv[2]
    dest.mkdir(exist_ok=True)
    with ProcessPoolExecutor(3) as pool:
        list(pool.map(control,[(out,dest,b,c,i) for b in 'BST' for c in ('W44','W49') for i in range(2)]))
