"""Select one immutable control per garment. No placement on B, S or T."""
import csv
import hashlib
import json
from pathlib import Path
import shutil
import sys

import numpy as np

here = Path(__file__).resolve().parent
root = here.parents[1]
sys.path.insert(0, str(here.parent/'FittedBasics'))
sys.path.append(str(here.parent/'SkirtMotion'))
from export import reference
from pattern import draft, pattern
from motions import table


def sha(data):
    return hashlib.sha256(data).hexdigest()


def openings(tri, uv):
    edges = np.stack([tri, np.roll(tri, -1, axis=1)], axis=2).reshape(-1, 2)
    length = np.linalg.norm(uv-np.roll(uv, -1, axis=1), axis=2).ravel()
    _, first, count = np.unique(np.sort(edges, axis=1), axis=0, return_index=True, return_counts=True)
    assert count.max() == 2
    rim = first[count == 1]
    links = {edges[i, 0]: i for i in rim}
    assert len(links) == len(rim)
    loops = []
    while links:
        start = v = next(iter(links))
        loop = []
        while True:
            i = links.pop(v)
            loop.append(length[i])
            v = edges[i, 1]
            if v == start:
                break
        loops.append(round(float(sum(loop)), 4))
    return sorted(loops)


def new_drafts():
    # Net cut edges, no seam allowances. Each side of a join has the same rest length.
    top = dict(unit='cm', size='84-74-132', copies=2,
               bodice=[[-20, 0], [20, 0], [21, 8], [18.5, 16], [-18.5, 16], [-21, 8]],
               skirt=[[-18.5, 0], [18.5, 0], [33, 32], [-33, 32]],
               strap=[2, 32], strap_center_from_midline=9)
    assert np.ptp(np.array(top['bodice'])[-3:-1, 0]) == np.ptp(np.array(top['skirt'])[:2, 0])
    seam = [[round(-1.8*np.sin(np.pi*i/16), 6), 14*i/16] for i in range(17)]
    bra = dict(unit='cm', size='72-Cup14x14-D1.8', band=[72, 4], strap=[1.6, 47],
               half_cup=seam+[[.8, 14], [7, 0]], mirrored_pairs=2,
               half_cup_join=list(range(17)), cup_center_from_front=8.5, strap_center_from_back=9)
    assert bra['half_cup'][-1][0]*2 < bra['cup_center_from_front']*2
    assert bra['half_cup'][-2][0]*2 == bra['strap'][0]
    return {'G3': top, 'G7': bra}


def prepare(out):
    path = out/'patterns'
    path.mkdir()
    ref = json.loads((here/'reference.json').read_text())
    fabrics = json.loads((here.parent/'FittedShirt/fabrics.json').read_text())
    with (root/'Tasks/BakedWardrobe.csv').open() as f:
        journal = list(csv.DictReader(f))
    assert len(journal) == 21 and len({r['id'] for r in journal}) == 21
    form = np.load(out/'export/A.npz')['vertices_cm'].astype('f').astype(float)
    faces = np.load(out/'export/topology.npz')['faces'].astype('i')
    drafts = new_drafts()
    basics = {'G1': 'tee', 'G5': 'shorts', 'G6': 'briefs'}
    rows = []
    for i in range(1, 8):
        g = f'G{i}'
        items = [r for r in journal if r['garment']==g]
        assert sorted(r['body'] for r in items) == list('BST')
        (size, fabric), = {(r['pattern_size'], r['material']) for r in items}
        profile = fabrics[fabric]
        loops = []
        if g in basics:
            key = basics[g]
            assert size == key.title()+'-A01'
            tri, uv, support, _, cut = reference(form, faces, key)
            v = cut(form).astype('<f4')
            tri, uv = tri.astype('<i4'), uv.astype('<f4')
            data = v.tobytes()+tri[:, [0, 2, 1]].tobytes()+uv[:, [0, 2, 1]].tobytes()
            assert sha(data) == ref[key]
            dest = path/(g+'.npz')
            np.savez(dest, form_cm=v, faces=tri, rest_uv_cm=uv, support=support)
            loops = openings(tri, uv.astype(float))
            assert len(loops) == (4 if g=='G1' else 3)
            kind = 'surface_metric'
        elif g == 'G2':
            src = root/'Artifacts/GarmentFitting/2026-12-15_17-28-32-660187248Z_Stage1_Anny_A_Teagan_Simon/drafts/simon34.json'
            assert sha(src.read_bytes()) == ref['simon34']
            assert str(json.loads(src.read_text())['size']) == size
            dest = path/'G2.json'
            shutil.copyfile(src, dest)
            kind = 'simon_mm'
        elif g == 'G4':
            data = pattern(draft('flare', int(size)), profile)
            dest = path/'G4.npz'
            np.savez(dest, **data)
            assert sha(dest.read_bytes()) == ref['flare76']
            loops = openings(data['tri'], data['uv'][data['panels']])
            assert loops == [76, 164]
            kind = 'eight_gores'
        else:
            dest = path/(g+'.json')
            assert size == drafts[g]['size']
            dest.write_text(json.dumps(drafts[g], indent=2)+'\n')
            kind = 'flat_draft_cm'
        rows.append(dict(garment=g, size=size, material=fabric, **profile, source=kind,
                         openings_cm=' '.join(map(str, loops)), file=dest.name, sha256=sha(dest.read_bytes())))
    table(path/'inventory.csv', rows)


if __name__=='__main__':
    prepare(Path(sys.argv[1]))
