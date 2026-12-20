"""Separate skeleton representations before attributing motion to the pressure shell."""
from pathlib import Path
import sys

import numpy as np
from scipy.sparse import csr_matrix

from observations import masks, norm, phase_at, rms, save

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'Reserve'))
from motion import column, compose, correction, drive, read_body_mesh, skin_matrix


def errors(body, recording, src, editor):
    tr = np.load(recording/'targets.npz')
    rig = dict(np.load(src/body/'topology.npz'), **dict(np.load(src/body/'neutral.npz')))
    m, p, index = tr['m'], tr['p'], tr['index'].reshape(-1)
    raw = skin_matrix(rig)
    sf7 = correction(rig['vertices_cm']*10, rig)
    s = np.load(src/'stencil.npz')
    refine = csr_matrix((s['weight'], s['ids'], s['start']), shape=(68558, raw.shape[0]))
    points, ref, weights, _ = read_body_mesh(editor, body)
    skin = skin_matrix(dict(vertices_cm=points, labels=rig['labels'], **weights))
    ue = correction(points.astype(float)*10, rig, arm=True)
    transforms = drive(m, rig['parents'], compose(ref, rig['parents']))[0]
    ids = np.load(recording/'reference/trajectory.npz')['ids']
    groups = masks(np.load(recording/'rig.npz'), ids)
    seen = {}
    for i, key in enumerate(index):
        if key not in seen:
            source = p[key].astype(float)*1000
            generated = refine @ sf7((raw@column(m[i]))*10, m[i])
            actual = ue((skin@column(transforms[i]))*10, transforms[i])
            err = actual-source
            diff = norm(generated-source)
            row = dict(sf7_peak_mm=diff.max(), ue_peak_mm=norm(err).max(),
                       ue_shell_rms_mm=rms(err[ids]), ue_shell_peak_mm=norm(err[ids]).max())
            for name, mask in groups.items():
                row[name+'_rms_mm'] = rms(err[ids[mask]])
            seen[key] = row
        yield dict(body=body, frame=i, phase=phase_at(body, i), **seen[key])


def main(root, out, src, editor):
    rows = []
    for body in 'BST':
        rows.extend(errors(body, root/body, src, editor))
    save(out/'basis_frames.csv', rows)
    summary = []
    for b, phase in dict.fromkeys((r['body'], r['phase']) for r in rows):
        phase_rows = [r for r in rows if r['body'] == b and r['phase'] == phase]
        summary.append(dict(body=b, phase=phase, frames=len(phase_rows),
                            **{key: max(r[key] for r in phase_rows) for key in rows[0] if key.endswith('_mm')}))
    save(out/'basis.csv', summary)


if __name__ == '__main__':
    main(*map(Path, sys.argv[1:]))
