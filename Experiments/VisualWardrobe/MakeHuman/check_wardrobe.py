"""Check 2403 motion, transfer identity and explicit rejection of the other 104-joint rig."""
import sys
from pathlib import Path
import numpy as np
from package_io import Package, SETS, CODES, sha
from prepare_motion import sources, root
from TissueLab.layout import layout
from costs import save, read


def verify(out, archive, resources):
    rows = []
    keys = set()
    for profile in 'BST':
        before = Package(archive/profile/'fit/package')
        package = Package(out/profile/'fit/package')
        if before.body != profile or package.body != profile:
            raise ValueError('Unexpected profile')
        rig = package.get('body')
        assert layout(rig['labels']) == (2403, 12)
        assert not any(k in ('transform_cm', 'lookup') or k.startswith('core_') for k in rig)
        assert layout(before.get('body')['labels']) == (2401, 8)
        try:
            sources(before, resources)
        except ValueError as e:
            if 'Incompatible motion' not in str(e):
                raise
        else:
            raise AssertionError('2403 motion accepted with legacy 2401 skeleton')
        if profile == 'B':
            assert package.files == Package(resources/'package').files
        for name in CODES:
            assert package.files['item_'+name] == before.files['item_'+name]
            assert package.files['fit_'+name] != before.files['fit_'+name]
        check = out/profile/'check'
        path = check/'main/motion'/(profile+'.bin')
        assert np.fromfile(path, '<i4', 1)[0] == 2403
        frames = np.load(check/'joined.npy')
        assert frames.shape == (390, 104, 3, 4)
        tracks = read(check/'tracks.csv')
        assert len(tracks) == 6
        for row in tracks:
            source = (root/row['path']).resolve()
            assert source.is_relative_to(resources.resolve())
            assert source.name == profile+'.bin'
        for uid in SETS:
            package.open(uid)
            assert package.files['set_'+uid] == before.files['set_'+uid]
            key = package.index['keys'][uid]
            assert key != before.index['keys'][uid] and key not in keys
            keys.add(key)
        rows.append(dict(body=profile, version=2403, slots=12, items=len(CODES), sets=len(SETS),
                         tracks=len(tracks), frames=len(frames), motion_sha256=sha(path),
                         index_sha256=sha(package.path/'index.json')))
    save(out/'wardrobe.csv', rows)


if __name__ == '__main__':
    verify(*map(Path, sys.argv[1:]))
