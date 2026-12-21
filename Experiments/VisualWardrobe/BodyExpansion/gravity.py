"""Rebuild the V02.2 bare gravity fields once per new Anny 2403 body."""
import json
from pathlib import Path
import shutil
import sys

import numpy as np

lab = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(lab), str(lab/'Gravity')]
from MakeHuman.physics import targets
from SecondaryMotion.prepare import anchors as coefficients
from Gravity.measure import Recording, anchors, fields


def prepare(root, key, path):
    coarse = {**dict(np.load(path/'topology.npz')), **dict(np.load(path/'neutral.npz'))}
    dense = dict(np.load(path/'dense.npz'))
    core = dict(np.load(path/'Reserve.npz'))
    controls = np.load(path/'controls.npz')
    w = controls['region_weights'][:, 1:]
    fraction = w.sum(1)
    mass = np.divide(w @ controls['scale'][1:], fraction, out=np.ones(len(w)), where=fraction>0)
    rig = dict({**coarse, **dense}, body_id=key, fps=60, mass_scale=mass.astype('f'),
               zones=controls['zones'], region_weights=controls['region_weights'],
               mobility=controls['mobility'], target_mm=controls['depth_mm'],
               clearance_mm=controls['gap_mm'])
    np.testing.assert_array_equal(rig['labels'], core['labels'])
    s = dict(np.load(path.parent/'stencil.npz'))
    np.savez_compressed(path/'rig.npz', **rig)
    np.savez_compressed(path/'surface.npz', **s, **{k:dense[k] for k in ('vertices_cm','faces','uv','uv_faces')})
    # Only the rotations and phase schedule of the standard calibration are reused.
    src = root/'2026-12-20_11-41-00Z_V02_2_B_S_T_Local_Gravity/B'
    targets(src, path, rig, coarse, core, (s['start'], s['ids'], s['weight']))
    shutil.copyfile(src/'sequence.json', path/'sequence.json')


def collect(path):
    rig = dict(np.load(path/'rig.npz'))
    rec = Recording(path, 'gravity')
    reference = np.load(path/'zero/trajectory.npz')
    for key in ('ids','mass','stiffness','mobility','faces'):
        np.testing.assert_array_equal(rec.data[key], reference[key])
    zero = rec.positions(reference)
    np.testing.assert_array_equal(rec.x[0], zero[0])
    for mode, g in [('zero', 0.), ('gravity', -9.81)]:
        audit = json.loads((path/mode/'audit.json').read_text())
        assert not audit['warnings'] and audit['steps']+1 == len(rec.m)
        assert audit['counts']['pressure']==1 and audit['settings']['solve']['gravityy']==g
        assert not np.load(path/mode/'acceleration.npy').any()
        assert not np.load(path/mode/'drive.npz')['acc'].any()
        assert json.loads((path/mode/'exit.json').read_text())['exit']==0
    active = np.flatnonzero(rec.data['mobility'][:len(rec.ids)]>0)
    ids = rec.ids[active]
    assert len(ids) == 26767
    labels, region, _, reps = anchors(rig, ids)
    delta = (rec.x[:,active].astype(float)-zero[:,active])*1000
    segments = json.loads((path/'sequence.json').read_text())['segments']
    vectors = fields(rec, segments, delta)
    cache = dict(ids=ids, zones=labels, bones=rig['labels'][reps], reps=reps,
                 weights=region.astype('f'), **{k:v.astype('f') for k,v in vectors.items()})
    for key, value in vectors.items():
        print(key, 'peak_mm', np.linalg.norm(value,axis=1).max())
    np.savez(path/'basis.npz', **cache)
    np.save(path/'coeff.npy', coefficients(rig,cache))


if __name__ == '__main__':
    folder = Path.cwd()
    if sys.argv[1] == 'prepare':
        prepare(Path(sys.argv[2]), folder.name, folder)
    else:
        collect(folder)
