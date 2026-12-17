"""01.8.5. Transfer a static cuff pose after Chaos builds the rest constraints."""
import json
from pathlib import Path
import sys

import numpy as np

from measure import read
from ppf_analysis import audit
from samples import grid, sample


def source(folder, held):
    src = folder/'cases'/('held' if held else 'free_300')
    cfg = json.loads((src/'case.json').read_text())
    data = dict(np.load(src/'input.npz', allow_pickle=False))
    order = audit(src, data, cfg)
    assert cfg['static_rest'] and not cfg['lift'] and cfg['cloth']['strain-limit'] == .1
    assert cfg['solver']['gravity'][2] == (-9.81 if held else 0.)
    start, tri, uv = grid(32, 6, 30, 6, 32.6)
    body, faces, _ = grid(32, 30, 30, 30, 30, 12)
    rest = grid(32, 6, 30, 6, 30)[0]
    for key, values in [('start', start), ('body', body), ('rest', rest), ('uv', uv)]:
        np.testing.assert_allclose(data[key]*100, values, atol=1.e-10, rtol=0)
    for key, values in [('tri', tri), ('faces', faces), ('pins', np.arange(32 if held else 0))]:
        np.testing.assert_array_equal(data[key], values)
    raw = np.fromfile(src/'driver/accepted.bin', dtype=[('t','<f8'), ('x','<f4',(len(order),3))])
    assert (src/'driver/finished.txt').exists() and raw['t'][-2] < 2 <= raw['t'][-1]
    return start.astype('f4'), raw['x'][-1][order]*100


def prepare(folder, out, phase):
    dst = out/phase
    dst.mkdir()
    metric = dict(build='cuff', start='cuff', rest3d=False, flatten=False, corner=False)
    for held in (False, True):
        start, ppf = source(folder, held)
        for mode, probe in [('stock', 1), ('reverse', 3)]:
            base = ('held' if held else 'free')+'_'+mode
            if phase == 'first':
                poses = [('uniform', start), ('ppf', ppf)]
            else:
                initial, tag = {'control': ('uniform', 'chaos'), 'settled': ('ppf', 'settled')}[phase]
                states = read(out/'first'/(base+'_'+initial+'.sample'), 0)[-1]
                poses = [(tag, states[119, 1])]
            for tag, pose in poses:
                name = base+'_'+tag
                sample(dst, name, ring=30, allowance=2.6, cap=.1, probe=probe,
                       grip=held, gravity=held, metric=metric)
                x = pose.copy()
                if held:
                    np.testing.assert_allclose(x[:32], start[:32], atol=1.e-5, rtol=0)
                    x[:32] = start[:32]
                print(name, 'pin rounding mm', np.abs(x-pose).max()*10)
                with (dst/(name+'.sample.fold')).open('ab') as f:
                    x.astype('<f4').tofile(f)


if __name__ == '__main__':
    prepare(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3])
