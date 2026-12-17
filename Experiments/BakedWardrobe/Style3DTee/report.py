"""Separate all-step contact counts from 60 Hz motion and sampled depths."""
import sys
from pathlib import Path
import numpy as np
from model import Model, norm, table
from common import Metric
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'VBDTee'))
from summary_vbd import count, peak, read


def report(p, a, out):
    prior = Path('Docs/Reports/BakedWardrobe/P1_4')
    dst = out/'summary'
    dst.mkdir(exist_ok=True)
    comparisons, runs, samples, frames, regions = [], [], [], [], []
    for k in 'BST':
        model = Model(p, a, k)
        for r in read(prior/'comparison.csv'):
            if r['body'] == k and (r['source'] == 'P1.2' or r['case'] == '480-local'):
                comparisons.append(r)
        modes = ['standard', 'shell', 'fineShell']
        if k == 'S':
            modes += ['firm', 'slide', 'warp', 'shear', 'fine']
        for mode in modes:
            case = '480-'+mode
            folder = out/case/k
            g = Metric(folder) if 'fine' in mode else model.g
            rows = read(folder/'frames.csv')
            steps = read(folder/'substeps.csv')
            checks = read(folder/'blender.csv')
            points = read(folder/'samples.csv')
            video = rows[30:]
            assert len(rows) == len(checks) == 211 and len(steps) == 1681
            assert [float(r['phase']) for r in video] == list(range(181))
            assert [int(r['frame']) for r in checks] == [int(float(r['phase'])) for r in rows]
            top = video[90]
            assert float(top['angle']) == 113
            assert len(points) == 10
            for r in points:
                idx = int(r['index'])
                # Probe.test uses cm float32. Check contact presence, not exact pair identity.
                for field in ('hits', 'folds'):
                    assert bool(int(r[field])) == bool(int(rows[idx][field])), (case, k, idx, field)
                frames.append(dict(body=k, case=case, **rows[idx]))
            samples.extend(points)
            contacts = np.load(folder/'contacts.npy')
            assert contacts.shape == (1680, 5)
            assert contacts[:, 2:].max() < 256 and contacts[:, 1].max() > 0
            cache = dict(np.load(folder/'blender_tee.npz'))
            np.testing.assert_array_equal(cache['tri'], g.tri)
            np.testing.assert_array_equal(cache['uv_cm'], g.uv)
            pts = cache['positions_cm'].astype(float)
            assert norm(pts-np.load(folder/'shirt_cm.npy')).max()*10 < .001
            assert pts.shape == (211, len(g.form), 3)
            drift = norm(pts[-1]-pts[30])*10
            comparisons.append(dict(body=k, case=case, source='Style3D', frames=181, complete=1,
                                    max_ratio=peak(video,'ratio'), over=count(video,'over'),
                                    max_faces=int(peak(video,'faces')), shear95=peak(video,'shear95'),
                                    hits=count(video,'hits'), folds=count(video,'folds'),
                                    cuff_mm=top['cuff_mm'], side_mm=top['side_mm'], hem_mm=top['hem_mm'],
                                    return95_mm=round(np.percentile(drift[:len(model.shirt)],95),3)))
            runs.append(dict(body=k, case=case, vertices=len(g.form), faces=len(g.tri), steps=len(steps)-1,
                             hit_steps=count(steps,'hits'), fold_steps=count(steps,'folds'),
                             target_steps=count(steps,'target_hits'), max_ratio=peak(steps,'ratio'),
                             body_mm=peak(steps,'body_error_mm'), contacts_max=int(contacts[:,0].max()),
                             speed_max=round(contacts[:,1].max(),5), vf_max=int(contacts[:,2].max()),
                             ee_max=int(contacts[:,3].max()), ef_max=int(contacts[:,4].max()),
                             blender_hits=count(checks,'hits'), blender_folds=count(checks,'folds'),
                             blender_mm=peak(checks,'coordinate_error_mm'),
                             unwrapped=sum(1-int(r['wrapped']) for r in checks),
                             hem_start_mm=video[0]['hem_mm'], hem_top_mm=top['hem_mm'],
                             hem_change_mm=round(float(top['hem_mm'])-float(video[0]['hem_mm']),3)))
            ratios = (g.stretch(pts[120])/g.scale).max(1)
            center = g.form[g.tri].mean(1)
            lateral = (abs(center[:,0]) >= 14) & (center[:,2] >= 35)
            high = ratios > 1
            regions.append(dict(body=k, case=case, frame=90, faces=len(g.tri), over=high.sum(),
                                lateral=(high & lateral).sum(), other=(high & ~lateral).sum(),
                                ratio95=round(np.percentile(ratios,95),6), ratio_max=round(ratios.max(),6)))
    assert len(comparisons) == 20 and len(runs) == 14
    for name, data in [('comparison',comparisons), ('runs',runs), ('samples',samples),
                       ('frames',frames), ('regions',regions)]:
        table(dst/(name+'.csv'),data)


if __name__ == '__main__':
    report(*map(Path, sys.argv[1:]))
