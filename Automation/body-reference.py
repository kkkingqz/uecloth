"""R0. Compare world-space LBS with a disconnected, gravity-loaded Chaos control."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path
import numpy as np

src, out = (Path(p).resolve() for p in sys.argv[1:])
out.mkdir(parents=True, exist_ok=True)
with (src/'whole.bin').open('rb') as f:
    n, faces = map(int, np.fromfile(f, '<i4', 2))
    assert (n, faces) == (13348, 26692)
    pos = np.fromfile(f, '<f4', n*4).reshape(n, 4)
    pos[:, 3] = 1
with (src/'rig.bin').open('rb') as f:
    bones, influences, steps = map(int, np.fromfile(f, '<i4', 3))
    assert (bones, influences, steps) == (104, 9, 721)
    skin = np.fromfile(f, '<f4', n*influences*2).reshape(n, influences, 2)
    f.seek(-64*bones*steps, 2)
    matrices = np.fromfile(f, '<f4').reshape(steps, bones, 4, 4)
assert np.allclose(skin[:, :, 1].sum(1), 1, atol=2e-5)
assert np.all((skin[:,:,0] >= 0) & (skin[:,:,0] < bones))
basis = np.zeros((n, bones, 4), np.float32)
for ids in skin.transpose(1,0,2):
    basis[np.arange(n), ids[:,0].astype(int)] += pos * ids[:,1:2]
control = np.memmap(src/'control.raw', '<f4', 'r').reshape(steps, -1, 3)[:, :n]
assert np.isfinite(control).all()
with (out/'lbs.raw').open('wb') as f:
    for m in matrices:
        xyz = basis.reshape(n,-1) @ m.reshape(-1,4)[:, :3]
        assert np.isfinite(xyz).all()
        xyz.tofile(f)
control.tofile(out/'unloaded.raw')
lbs = np.memmap(out/'lbs.raw', '<f4', 'r').reshape(steps,n,3)
delta = np.linalg.norm(lbs - control, axis=2)*10
report = dict(source=str(src), first_max_mm=float(delta[0].max()),
              max_lbs_motion_mm=float(np.linalg.norm(lbs-lbs[0], axis=2).max()*10),
              inputs={k:hashlib.sha256((src/k).read_bytes()).hexdigest()
                      for k in ('whole.bin','rig.bin','control.raw')})
tests = {}
for name in ('lbs', 'unloaded'):
    csv = out/(name+'-pairs.csv')
    with csv.open('w') as f:
        subprocess.run([out/'inspect', out/(name+'.raw'), '--body'], cwd=src, stdout=f, check=True)
    per_frame = [set() for _ in range(steps)]
    for line in csv.read_text().splitlines():
        frame, a, b = map(int, line.split(','))
        per_frame[frame].add((a,b))
    tests[name] = per_frame
for name, sequence in tests.items():
    new = [p - sequence[0] for p in sequence]
    report[name] = dict(initial=len(sequence[0]), peak=max(map(len,sequence)),
                        new_pairs=len(set().union(*new)), frames_new=sum(map(bool,new)),
                        first_new=next((i for i,v in enumerate(new) if v),None))
extra = [u-l-tests['unloaded'][0] for l,u in zip(tests['lbs'],tests['unloaded'])]
report['unloaded_only'] = dict(frames=sum(map(bool,extra)), distinct=len(set().union(*extra)))
(out/'summary.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report,indent=2))
