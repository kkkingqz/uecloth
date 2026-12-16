"""Fixed construction/start pairs for 01.1. All dimensions in cm."""
import struct

import numpy as np


def shape(x, kind):
    y = x.copy()
    if kind == 'stretch':
        y[:, 2] *= 1.08
    elif kind == 'local':
        y[:, 2] -= .16*np.maximum(-x[:, 2]-12, 0)
    elif kind == 'scale':
        y *= 1.08
    elif kind == 'shear':
        y[:, 0] -= .24*x[:, 2]
    elif kind in ('arc', 'fold'):
        degrees = np.arange(16)*8 if kind == 'arc' else np.repeat([0, 90], 8)
        angles = np.radians(degrees)
        rows = y.reshape(17, 5, 3)
        rows[1:, :, 1] = 1.5*np.sin(angles).cumsum()[:, None]
        rows[1:, :, 2] = -1.5*np.cos(angles).cumsum()[:, None]
    elif kind not in ('flat', 'cuff'):
        raise ValueError(kind)
    return y


def place(folder, name, x, limits, metric):
    build, start = metric['build'], metric['start']
    if metric['corner']:
        limits[1:5] = 150
    init, run = shape(x, build), shape(x, start)
    np.testing.assert_array_equal(init[limits == 0], run[limits == 0])
    (folder/(name+'.sample.metric')).write_bytes(struct.pack('<ii', metric['rest3d'], metric['flatten']))
    with (folder/(name+'.sample.fold')).open('xb') as stream:
        stream.write(struct.pack('<i', 0))  # record all rules, skip none
        if build != start:
            run.astype('<f4').tofile(stream)
    return init


def prepare(folder, sample):
    def add(name, build='flat', start=None, *, rest3d=False, flatten=False, load=False,
            limit=False, corner=False, **options):
        cfg = dict(build=build, start=start or build, rest3d=rest3d, flatten=flatten, corner=corner)
        kwargs = dict(sub=4, force=.004 if load else 0., cap=.05 if limit else .10,
                      probe=5 if limit else 1, metric=cfg)
        sample(folder, name, **{**kwargs, **options})

    add('flat')
    add('flat_3d', rest3d=True)
    add('flat_corner', corner=True)
    for kind in ('stretch', 'arc', 'fold', 'scale', 'local', 'shear'):
        corner = kind == 'scale'
        add(kind+'_2d', kind, corner=corner)
        add(kind+'_3d', kind, rest3d=True, corner=corner)
        add(kind+'_transfer', start=kind, corner=corner)
    for kind in ('arc', 'fold'):
        add(kind+'_flatten', kind, flatten=True)
        add(kind+'_reverse', kind, 'flat')
    for kind in ('flat', 'stretch', 'local', 'shear'):
        add(kind+'_load', kind, 'flat', load=True, cap=.02)
    add('stretch_2d_load', 'stretch', load=True, cap=.02)
    add('stretch_3d_load', 'stretch', load=True, rest3d=True, cap=.02)
    add('stretch_transfer3d', start='stretch', rest3d=True)
    add('stretch_limit2d', 'stretch', limit=True)
    add('stretch_limit3d', 'stretch', limit=True, rest3d=True)
    add('cuff', 'cuff', ring=30, allowance=2.6, probe=5, load=True)
