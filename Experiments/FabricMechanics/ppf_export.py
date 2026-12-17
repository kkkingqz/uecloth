"""Run with the packaged Linux Python. Only write under the distribution."""
import json
from pathlib import Path
import sys
import traceback
import numpy as np

from frontend import App, get_backend


def export(folder, tag):
    cfg = json.loads((folder/'case.json').read_text())
    with np.load(folder/'input.npz',allow_pickle=False) as data:
        a = dict(data)
    x,tri,rest = a['start'],a['tri'],a['rest']
    app = App.create(tag+'_'+folder.name)
    app.asset.add.tri('cloth',x,tri)
    scene = app.scene.create()
    obj = scene.add('cloth')
    for key,value in cfg['cloth'].items():
        obj.param.set(key,value)
    if len(a['pins']):
        pin = obj.pin(a['pins'].tolist())
        if cfg['lift']:
            pin.move_by([0.,0.,.05],t_start=.25,t_end=1.)
    if len(a['body']):
        app.asset.add.tri('cylinder',a['body'],a['faces'])
        rigid = scene.add('cylinder')
        for key in ('friction','contact-gap','contact-offset'):
            rigid.param.set(key,cfg['cloth'][key])
        rigid.pin()
    built = scene.build()
    # The frontend renumbers vertices by first use. Match exact coordinates,
    # not the position of a vertex in the asset file.
    packed = built._vert[1]
    order = np.linalg.norm(packed[:,None]-x,axis=2).argmin(axis=1)
    np.testing.assert_array_equal(np.sort(order),np.arange(len(x)))
    np.testing.assert_allclose(packed,x[order],atol=1e-8,rtol=0)
    if cfg['static_rest']:
        built._concat_rest_vert = rest[order].copy()
        built._rest_vert_mask = np.ones(len(x),np.uint8)
    session = app.session.create(built)
    for k,v in cfg['solver'].items():
        session.param.set(k,v)
    fixed = session.build()
    print('TRP_EXPORT',folder.name,fixed.info.path,flush=True)


if __name__=='__main__':
    if get_backend()!='cuda':
        raise RuntimeError('CUDA required')
    for path in sorted(Path(sys.argv[1]).iterdir()):
        try:
            export(path,sys.argv[2])
        except Exception:
            traceback.print_exc()
            print('TRP_FAILED',path.name,flush=True)
