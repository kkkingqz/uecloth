"""V11.4. Combine the frozen V11.1 bodies with the sole V11.2 L resource."""
from pathlib import Path
import csv
import sys
import time
import shutil
from package_io import sha, Package
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"PatternExpansion"))
from package import prepare
from placement import run
sys.path.remove(str(Path(__file__).resolve().parents[1]/"PatternExpansion"))

archive=Path('Artifacts/VisualWardrobe')
profiles=archive/'2026-12-21_13-28-56Z_V11_1_Anny_2403_Unseen_Bodies'
shorts=archive/'2026-12-21_14-12-18Z_V11_2_Anny_2403_Unseen_Pattern_L'
baseline=archive/'2026-12-21_12-30-17Z_MakeHuman104_Pre_V11_Rig_Comparison'


def combine(root,b):
    for name in ('pattern.npz','pattern.json'):
        src=shorts/'primary/W13'/name
        dest=root/'primary/W13'/name
        dest.parent.mkdir(exist_ok=True,parents=True)
        if not dest.exists():
            shutil.copyfile(src,dest)
        assert sha(src)==sha(dest)
    for trial in ('oriented','raised'):
        start=time.monotonic()
        run(root,trial,b,expanded=profiles)
        d=root/trial/b
        print(trial,'fit_seconds',time.monotonic()-start,flush=True)
        def valid(case):
            with (d/'static'/f'W13_{b}_{case}.csv').open() as f:
                return [(r['step'],r['ok']) for r in csv.DictReader(f)]==[('open','1'),('return','1')]
        if not all(valid(k) for k in ('none','press')):
            print(trial,'rejected',flush=True)
            continue
        start=time.monotonic()
        prepare(root,trial,b,expanded=profiles)
        p=Package(d/'fit/package')
        assert p.files['item_W13']==Package(shorts/'oriented/B/fit/package').files['item_W13']
        assert p.files['body']==Package(profiles/b/'fit/package').files['body']
        print(trial,'package_seconds',time.monotonic()-start,flush=True)
        (root/(b+'.trial')).write_text(trial+'\n')
        return
    raise ValueError('no admissible fit '+b)


if __name__=='__main__':
    combine(Path(sys.argv[1]),sys.argv[2])
