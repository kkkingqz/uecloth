"""Preflight of geometry, reused channels and independently generated reserves."""
import csv
import hashlib
import json
from pathlib import Path
import sys

import numpy as np


def read(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def write(path, rows):
    with path.open('w') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def inspect(root, keys):
    known = Path('Artifacts/makehuman104/body')
    directory = Path('Artifacts/VisualWardrobe')
    profiles = directory/'2026-12-20_10-29-11Z_V01_4_Anny_Profile_Transfer_Bounds'
    prior = [known/k for k in 'BST'] + [profiles/k for k in json.loads((profiles/'profiles.json').read_text())]
    prior += list(directory.glob('*_Anny_CharacterGenerator/body/Demo168'))
    prior += list((directory/'Anny_BST_035/body').glob('*'))
    shared = np.load(known/'S/dense.npz')
    names = np.load(known/'S/topology.npz')['labels']
    rows = []
    initial = []
    for key in keys:
        p = root/'body'/key
        dense = np.load(p/'dense.npz')
        coords = dense['vertices_cm']
        for field in ('faces','uv','uv_faces'):
            np.testing.assert_array_equal(shared[field],dense[field])
        np.testing.assert_array_equal(np.load(p/'topology.npz')['labels'], names)
        np.testing.assert_array_equal(np.load(p/'Reserve.npz')['labels'], names)
        assert coords.shape==(68558,3) and len(names)==104
        diff = {}
        for folder in prior:
            if not (folder/'dense.npz').exists():
                continue
            other = np.load(folder/'dense.npz')['vertices_cm']
            diff[folder.name] = np.max(np.linalg.norm(other-coords,axis=1))*10
        assert min(diff.values())>0
        prior.append(p)
        poses = read(p/'reserve_motions.csv')
        sections = read(p/'summary/sections.csv')
        assert len(poses)==11 and len(sections)==30 and all(int(s['points']) for s in sections)
        measure = read(p/'dimensions.csv')[-1]
        assert measure['body']==key
        rows.append(dict(body=key,xyz_sha256=hashlib.sha256(coords.tobytes()).hexdigest(),
                         **{k+'_mm':round(float(measure[k]),3) for k in ('height','bust','waist','hips')},
                         checked_names=len(diff),nearest_by_max=min(diff,key=diff.get),
                         min_max_mm=round(min(diff.values()),3),frames=sum(int(v['frames']) for v in poses),
                         **{k:sum(int(v[k]) for v in poses) for k in poses[0] if k.endswith('_pairs')}))
        initial.extend(read(p/'initial.csv'))
    write(root/'dimensions.csv',rows)
    write(root/'donors.csv',initial)


if __name__ == '__main__':
    inspect(Path(sys.argv[1]), sys.argv[2:])
