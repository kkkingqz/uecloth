"""Prepare unmodified P0 clips, with buffers for SF7 inertia and damping."""

import json
import sys
from pathlib import Path

import numpy as np

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent / "BodyProfiles"))
from poses import clip, stand, targets, schedule, rig
from motions import CLIPS

groups = [
    ["stand", "walk", "wide_step", "leg_out", "elbow", "arms_up"],
    ["bend", "bend_arms", "sit", "squat", "turn"],
]
assert sorted(sum(groups, [])) == sorted(CLIPS)


def prepare(i):
    parts = [stand.repeat(121, 0)]
    timing = {}
    for name in groups[i]:
        a = clip(name)
        np.testing.assert_array_equal(a[[0, -1]], stand.repeat(2, 0))
        timing[name] = [sum(map(len, parts)), len(a)]
        parts.append(a)
    parts.append(stand.repeat(71, 0))
    mat = np.concatenate(parts)
    unique, index = np.unique(mat, axis=0, return_inverse=True)
    index = index.ravel()
    values = [targets(unique[j : j + 24]) for j in range(0, len(unique), 24)]
    p, c, coarse = map(np.concatenate, zip(*values))
    np.testing.assert_allclose(p[index[0]], rig["vertices_cm"] / 100, atol=1e-7)
    tail = schedule(coarse[index])[1]
    np.savez("targets.npz", p=p, c=c, m=mat, index=index, tail=tail)
    Path("clips.json").write_text(json.dumps(timing, indent=2))
    print(len(mat), len(unique), timing, flush=True)


if __name__ == "__main__":
    prepare(int(sys.argv[1]))
