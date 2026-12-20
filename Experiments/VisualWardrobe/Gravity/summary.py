"""Summaries preserve the distinction between calibrated directions and other poses."""
import csv
from pathlib import Path
import sys

import numpy as np
from measure import MODELS, read, save


def rows(path):
    with path.open() as stream:
        return list(csv.DictReader(stream))


def contacts(src, out, body):
    seg = read(src/body/'sequence.json')['segments']
    result = []
    for mode in ('gravity', 'zero'):
        data = rows(out/(body+'_'+mode+'.csv'))
        assert len(data) == 531
        for pose, (lo, first, end) in seg.items():
            for part, start, stop in [('moving',lo,first), ('held',first,end+1), ('last10',end-9,end+1)]:
                if start == stop:
                    continue
                entry = dict(body=body, mode=mode, pose=pose, part=part, frames=stop-start)
                for key in list(data[0])[1:]:
                    v = np.array([int(r[key]) for r in data[start:stop]])
                    entry[key+'_frames'] = np.count_nonzero(v)
                    entry[key+'_max'] = v.max()
                    entry[key+'_pairs'] = v.sum()
                result.append(entry)
    return result


def compare(table, poses, title, models):
    output = []
    for b in 'BST':
        for zone in dict.fromkeys(r['zone'] for r in table):
            chosen = [r for r in table if r['body']==b and r['zone']==zone and r['pose'] in poses]
            assert len(chosen)==len(poses)
            summary = dict(body=b, zone=zone, test=title, count=len(poses))
            for model in MODELS:
                # Equal weight per orientation, independent of the duration of the transition.
                key = model+'_mm'
                summary[key] = (np.sqrt(np.mean([float(r[key])**2 for r in chosen]))
                                if model in models else '')
            output.append(summary)
    return output


def main(root, dest):
    for stem in ('checks','poses','directions','transitions'):
        save(dest/(stem+'.csv'), [row for b in 'BST' for row in rows(dest/b/(stem+'.csv'))])
    save(dest/'contacts.csv', [row for b in 'BST' for row in contacts(root, dest/'contacts', b)])
    static = rows(dest/'poses.csv')
    motion = rows(dest/'transitions.csv')
    totals = compare(static, ('bend','quadruped'), 'articulated', MODELS)
    totals += compare(static, ('right','prone'), 'opposite', set(MODELS)-{'zone5'})
    totals += compare(motion, ('bend','quadruped','prone','left','supine','right'), 'moving', MODELS)
    save(dest/'comparison.csv', totals)


if __name__ == '__main__':
    main(*map(Path, sys.argv[1:]))
