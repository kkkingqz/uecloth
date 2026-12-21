"""Compact diagnostics for the V11.1 report. Use the existing V09.6.7 evaluator."""
from pathlib import Path
import json
import sys
import numpy as np

from profiles import read, write


def summarize(root, names):
    pressure, physics, attempts = [], [], []
    for name in names:
        folder = root/name
        p = root/'body'/name
        stage = folder/'fit'/(folder/'fit/placement.txt').read_text().strip()
        for code in ('W09','W21','W44'):
            cases = read(stage/(code+'.csv'))
            attempts.extend(cases)
            current = read(stage/f'{code}_{name}_press.csv')
            row = current[-1]
            pressure.append({k:row[k] for k in ('body','code','coverage','request_mm','accepted_mm',
                                                'indent_mm','return_mm','dv_ml','initial_hits','peak_cap',
                                                'new_skin','reserve')})
        vectors = np.load(p/'basis.npz')
        times = {}
        for mode in ('gravity','zero'):
            meta = json.loads((p/mode/'exit.json').read_text())
            assert meta['exit']==0
            times[mode+'_s'] = round(meta['elapsed_s'],3)
        physics.append(dict(body=name,points=len(vectors['ids']),**times,
                            **{k+'_peak_mm':float(np.linalg.norm(vectors[k],axis=1).max())
                               for k in ('left','supine','stand','right','prone')}))
    write(root/'pressure.csv',pressure)
    write(root/'capacity.csv',attempts)
    write(root/'fields.csv',physics)
    small = []
    quality = read(root/'quality.csv')
    for name in names:
        for uid in ('W09','W21','W09_W21','W44','W09_W44'):
            rows = [r for r in quality if r['body']==name and r['uid']==uid]
            assert sorted(r['stage'] for r in rows)==['display','guide','mix','solver']
            rec = {r['stage']:r for r in rows}
            for r in rows:
                assert int(r['n'])==354
            small.append(dict(body=name,uid=uid,**{k:int(r['all_clear']) for k,r in rec.items()},
                              **{k:rec['display'][k] for k in ('body_frames','self_frames','layer_frames',
                                  'over','held_over','peak','inherited','added','core','reversed','display_mm')}))
    write(root/'overview.csv',small)


if __name__ == '__main__':
    summarize(Path(sys.argv[1]),sys.argv[2:])
