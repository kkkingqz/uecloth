"""Check all V01 P0 root paths plus a genuine half-turn around an off-origin root."""
from pathlib import Path
import sys

import numpy as np

from observations import norm, save

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'BodyVariants'))
from compare import CLIPS, compose, drive, read_mesh


def verify(root, out, original, variants):
    rows = []
    for src, editor in [(original, variants/'ControlTrial/Precision16/Editor'),
                        (variants, variants/'Precision16/Editor')]:
        for b in (editor/'profiles.txt').read_text().splitlines():
            parents = np.load(src/b/'bind_cm.npz')['parents']
            binding = compose(read_mesh(editor/b/'mesh.bin')[1][0], parents)
            h = binding[0][0, :3, 3]
            count = 0
            for clip in CLIPS:
                motion = np.load(src/b/(clip+'.npz'))['transform_cm']
                r = motion[:, 0, :, :3]
                np.testing.assert_array_equal(r, np.broadcast_to(np.eye(3), r.shape))
                previous = h + motion[:, 0, :, 3]
                np.testing.assert_array_equal(drive(motion, parents, binding)[1][:, 0], previous)
                count += len(motion)
            row = dict(body=b, p0_frames=count, p0_root_change_mm=0, sf7_frames=0,
                       legacy_root_error_mm='', fixed_root_error_mm='')
            if src == original:
                motion = np.load(root/b/'targets.npz')['m']
                t = motion[:, 0]
                expected = t @ np.r_[h, 1]
                previous = h + t[:, :, 3]
                corrected = drive(motion, parents, binding)[1][:, 0]
                np.testing.assert_allclose(corrected, expected, rtol=0, atol=1e-10)
                row.update(sf7_frames=len(t), legacy_root_error_mm=norm(previous-expected).max()*10,
                           fixed_root_error_mm=norm(corrected-expected).max()*10)
            rows.append(row)
    save(out/'root.csv', rows)


if __name__ == '__main__':
    verify(*map(Path, sys.argv[1:]))
