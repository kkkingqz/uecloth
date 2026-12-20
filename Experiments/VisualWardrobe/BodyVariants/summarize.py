"""Measure projected silhouettes and isolate the import error in the skin weights."""
import csv
import ctypes as ct
import json
import sys
from pathlib import Path

import numpy as np
from compare import CLIPS, ORDER, METHODS, read_mesh, column, skin_matrix, table


def projector(run):
    fn = ct.CDLL(str((run/'silhouette.so').resolve())).silhouette
    fn.argtypes = [ct.c_void_p,ct.c_int,ct.c_void_p,ct.c_void_p,ct.c_int]
    fn.restype = ct.c_double

    def diff(faces,a,b,axis):
        f = np.ascontiguousarray(faces,dtype='i')
        a,b = (np.ascontiguousarray(x,dtype='d') for x in (a,b))
        assert f.ndim==2 and f.shape[1]==3 and a.shape==b.shape==(len(a),3)
        assert f.min()>=0 and f.max()<len(a) and axis in (0,1)
        value = fn(f.ctypes.data,len(f),a.ctypes.data,b.ctypes.data,axis)
        assert 0<=value<=100.000001
        return value

    square = np.array([[0,0,0],[1,0,0],[1,0,1],[0,0,1]])
    moved = square+[0.5,0,0]
    faces = [[0,1,2],[0,2,3]]
    assert diff(faces,square,square,0)==0
    for a,b in [(square,moved),(moved,square)]:
        np.testing.assert_allclose(diff(faces,a,b,0),200/3)
    return diff


def controls(src,run,b,project):
    dense = dict(np.load(src/b/'dense.npz'))
    labels = np.load(src/b/'bind_cm.npz')['labels']
    ue = read_mesh(run/f'mesh{ORDER.index(b)}.bin')[2]
    idx = np.argsort(-dense['weights'],axis=1,kind='stable')[:,:8]
    top = {k:np.take_along_axis(dense[k],idx,axis=1) for k in ('indices','weights')}
    def matrix(data):
        return skin_matrix(dict(vertices_cm=dense['vertices_cm'],labels=labels,
                                indices=data['indices'],weights=data['weights']))
    top8, imported = map(matrix,(top,ue))
    for clip in CLIPS:
        track = np.load(src/b/f'{clip}.npz')
        peak = int(track['peak'])
        motion = column(track['transform_cm'][peak])
        snap = dict(np.load(run/f'{b}_{clip}.npz'))
        def error(p):
            return np.linalg.norm(p-snap['ref'],axis=1).max()*10
        row = dict(body=b,clip=clip,peak=peak,top8_only_mm=error(top8@motion),
                   ue_weights_only_mm=error(imported@motion))
        for name in METHODS:
            base = 'ref' if name=='individual' else 'individual'
            for axis,view in enumerate(('front','side')):
                row[f'{name}_{view}_pct'] = project(dense['faces'],snap[base],snap[name],axis)
        yield row


def summarize(src,run):
    out = run/'summary'
    out.mkdir(exist_ok=True)
    project = projector(run)
    stats,peaks = [],[]
    def read(name,body):
        with (run/f'{name}_{body}.csv').open() as stream:
            return list(csv.DictReader(stream))
    for b in ORDER:
        frames = read('frames',b)
        for method in METHODS:
            rows = [r for r in frames if r['method']==method]
            assert len(rows)==1931 and {r['clip'] for r in rows}==set(CLIPS)
            worst = max(rows,key=lambda r:float(r['max_vertex_mm']))
            row = dict(body=b,method=method,frames=len(rows),worst_clip=worst['clip'],
                       worst_frame=worst['frame'],stance_feet=sum(int(r['stance_feet']) for r in rows),
                       rms_mm=np.sqrt(np.mean([float(r['rms_vertex_mm'])**2 for r in rows])))
            for key in ('max_vertex_mm','max_individual_delta_mm','max_joint_mm','min_gap_mm',
                        'max_gap_mm','max_sole_error_mm','max_xy_ankle_error_mm'):
                row[key] = (min if key=='min_gap_mm' else max)(float(r[key]) for r in rows if r[key])
            stats.append(row)
        peaks.extend(controls(src,run,b,project))
        print(b,len(peaks),flush=True)
    assert len(peaks)==33
    table(out/'peaks.csv',peaks)
    table(out/'motion.csv',stats)
    table(out/'costs.csv',json.loads((run/'costs.json').read_text()))
    for name in ('native','bind'):
        table(out/f'{name}.csv',[r for b in ORDER for r in read(name,b)])


if __name__=='__main__':
    summarize(*map(Path,sys.argv[1:]))
