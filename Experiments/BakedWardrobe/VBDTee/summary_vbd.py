"""Aggregate complete clips and retain separate settling and substep diagnostics."""
import csv
from pathlib import Path
import sys
import numpy as np
from model import Model, norm, table

prior = Path('Docs/Reports/BakedWardrobe/P1_3')


def read(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def count(rows, field):
    return sum(int(r[field]) > 0 for r in rows)


def peak(rows, field):
    return max(float(r[field]) for r in rows)


def report(p, a, out):
    dst = out/'summary'
    dst.mkdir(exist_ok=True)
    comparisons, runs, checkpoints, regions = [], [], [], []
    for k in 'BST':
        model = Model(p, a, k)
        g = model.g
        for row in read(prior/'comparison.csv'):
            if row['body'] == k and row['case'] == 'open':
                comparisons.append(row)
        cases = ["240", "480", "240-local", "480-local"]
        if k == "S":
            cases.append("480-local-slide")
        for case in cases:
            folder = out/case/k
            frames = read(folder/'frames.csv')
            video = frames[30:]
            steps = read(folder/'substeps.csv')
            blender = read(folder/'blender.csv')
            assert len(frames) == len(blender) == 211
            assert [float(r['phase']) for r in video] == list(range(181))
            assert float(video[90]['angle']) == 113
            assert [int(r['frame']) for r in blender] == [int(float(r['phase'])) for r in frames]
            data = dict(np.load(folder/'blender_tee.npz'))
            np.testing.assert_array_equal(data['tri'], g.tri)
            np.testing.assert_array_equal(data['uv_cm'], g.uv)
            pts = data['positions_cm'].astype(float)
            assert norm(pts-np.load(folder/'shirt_cm.npy')).max()*10 < .001
            contacts = np.load(folder/'contacts.npy')
            assert len(contacts) == len(steps)-1 == 210*(int(case.split('-')[0])//60)
            at = video[90]
            drift = np.percentile(norm(pts[-1]-pts[30])*10, 95)
            comparisons.append(dict(body=k, case=case, source='VBD', frames=len(video), complete=1,
                                    max_ratio=peak(video,'ratio'), over=count(video,'over'),
                                    max_faces=int(peak(video,'faces')), shear95=peak(video,'shear95'),
                                    hits=count(video,'hits'), folds=count(video,'folds'),
                                    cuff_mm=at['cuff_mm'], side_mm=at['side_mm'], hem_mm=at['hem_mm'],
                                    return95_mm=round(drift, 3)))
            depths = read(folder/'depth.csv')
            assert len(depths) == count(steps, 'hits')
            sampled = max(depths, key=lambda r: float(r['depth_mm']), default={})
            runs.append(dict(body=k, case=case, steps=len(steps)-1,
                             depth_mm=sampled.get('depth_mm', 0), depth_step=sampled.get('step', ''),
                             depth_face=sampled.get('worst_face', ''),
                             video_depth_mm=max((float(r['depth_mm']) for r in depths if int(r['video'])), default=0),
                             hit_steps=count(steps,'hits'), fold_steps=count(steps,'folds'),
                             target_steps=count(steps,'target_hits'), max_ratio=peak(steps,'ratio'),
                             first_hit=next((s['step'] for s in steps if int(s['hits'])), ''),
                             first_fold=next((s['step'] for s in steps if int(s['folds'])), ''),
                             body_mm=peak(steps,'body_error_mm'), contacts_max=contacts[:,0].max(),
                             vt_max=contacts[:,1].max(), ee_max=contacts[:,2].max(),
                             settle_hits=count(frames[:30],'hits'), settle_folds=count(frames[:30],'folds'),
                             blender_hits=count(blender,'hits'), blender_folds=count(blender,'folds'),
                             blender_mm=peak(blender,'coordinate_error_mm'),
                             unwrapped=sum(1-int(r['wrapped']) for r in blender),
                             hem_start_mm=video[0]['hem_mm'], hem_top_mm=at['hem_mm'],
                             hem_change_mm=round(float(at['hem_mm'])-float(video[0]['hem_mm']), 3)))
            for i in (0, 30, 45, 72, 90, 120, 210):
                checkpoints.append(dict(body=k, case=case, **frames[i]))
            ratios = (g.stretch(pts[120])/g.scale).max(1)
            center = g.form[g.tri].mean(1)
            lateral = (abs(center[:,0]) >= 14) & (center[:,2] >= 35)
            high = ratios > 1
            regions.append(dict(body=k, case=case, frame=90, over=high.sum(),
                                lateral=(high & lateral).sum(), other=(high & ~lateral).sum(),
                                ratio95=round(np.percentile(ratios, 95), 6),
                                ratio_max=round(ratios.max(), 6), worst_face=ratios.argmax()))
    assert len(comparisons) == 19
    for name, rows in [('comparison', comparisons), ('runs', runs), ('frames', checkpoints), ('regions', regions)]:
        table(dst/(name+'.csv'), rows)


if __name__ == '__main__':
    report(*map(Path, sys.argv[1:]))
