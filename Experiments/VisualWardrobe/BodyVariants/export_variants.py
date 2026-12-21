"""Export one shared dense topology and three bind poses from V01.1."""
from pathlib import Path
import json
import sys
import time

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'BakedWardrobe'))
from motions import CLIPS
ORDER = 'SBT'
AXES = [1,0,2]
BASIS = np.eye(4)[AXES+[3]]


def prepare(src, out):
    shapes = []
    rigs = []
    origin = np.load(src/'S/dense.npz')
    for body in ORDER:
        rig = np.load(src/body/'bind_cm.npz')
        mesh = np.load(src/body/'dense.npz')
        for key in ('faces','uv_faces','uv','indices','weights'):
            np.testing.assert_array_equal(mesh[key],origin[key])
        if rigs:
            for key in ('parents','labels'):
                np.testing.assert_array_equal(rigs[0][key],rig[key])
        with (out/f'mesh{len(rigs)}.bin.poses').open('wb') as stream:
            for key in CLIPS:
                clip=np.load(src/body/f'{key}.npz')
                m=np.broadcast_to(np.eye(4),(len(rig['labels']),4,4)).copy()
                m[:,:3,:]=clip['transform_cm'][int(clip['peak'])]
                (BASIS@m@BASIS).transpose(0,2,1).astype('<f4').tofile(stream)
        rigs.append(rig)
        shapes.append(mesh['vertices_cm'][:,AXES].astype('<f4'))
    labels = rigs[0]['labels'].tolist()
    slots = {(104,False):11, (163,True):14, (104,True):13}[len(labels),'breast.L' in labels]
    assert origin['weights'].shape == (68558,slots)
    assert origin['faces'].shape==(137100,3)
    (out/'bones.txt').write_text(''.join(name+'\n' for name in labels))
    with (out/'input.bin').open('wb') as stream:
        rigs[0]['parents'].astype('<i4').tofile(stream)
        origin['faces'].astype('<i4').tofile(stream)
        origin['uv'][origin['uv_faces']].astype('<f4').tofile(stream)
        origin['indices'].astype('u1').tofile(stream)
        origin['weights'].astype('<f4').tofile(stream)
        for v,rig in zip(shapes,rigs):
            v.tofile(stream)
            (BASIS@rig['local']@BASIS).transpose(0,2,1).astype('<f8').tofile(stream)
    # Compare equal-precision payloads, including a baseline that shares topology.
    payload = out/'payload'
    payload.mkdir(exist_ok=True)
    meta = dict(faces=origin['faces'].astype('i4'),uv=origin['uv'],uv_faces=origin['uv_faces'].astype('i4'),
                indices=origin['indices'].astype('u1'),weights=origin['weights'],
                labels=rigs[0]['labels'],parents=rigs[0]['parents'].astype('i4'))
    rows = []
    def measure(key,make):
        dst=payload/f'{key}.npz'
        timings=[]
        for _ in range(5):
            t=time.perf_counter()
            data=make()
            np.savez_compressed(dst,**data)
            timings.append((time.perf_counter()-t)*1000)
        rows.append(dict(resource=key,raw_bytes=sum(a.nbytes for a in data.values()),
                         compressed_bytes=dst.stat().st_size,pack_ms=round(float(np.median(timings)),3)))
    measure('topology',lambda:meta)
    for name,v,r in zip(ORDER,shapes,rigs):
        local = r['local'].astype('f4')
        measure(name+'_individual',lambda:dict(**meta,points=v,bind=local))
        measure(name+'_pose',lambda:dict(points=v,bind=local))
        if name!='S':
            measure(name+'_morph',lambda:dict(delta=v-shapes[0]))
            measure(name+'_corrected',lambda:dict(delta=v-shapes[0],bind=local))
    (out/'costs.json').write_text(json.dumps(rows,indent=2)+'\n')


if __name__=='__main__':
    prepare(*map(Path,sys.argv[1:]))
