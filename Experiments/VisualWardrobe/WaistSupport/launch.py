"""Reuse the exact V05 opening, material, motion and load schedule."""
from setup_case import Path,sys,json,np,matrix,sf
import os
sys.path.insert(0,str(sf/'VellumCloth'))
import run

here=Path(__file__).resolve().parent
out,prior=map(lambda p:Path(p).resolve(),sys.argv[1:3])
name,base,mode=sys.argv[3:6]
src=prior/base
dst=out/name
dst.mkdir()
cfg=json.loads((src/'case.json').read_text())
cfg.update(slug=name,limit=mode)
(dst/'case.json').write_text(json.dumps(cfg))
for key in ('meta.npz','W49.npz'):
    (dst/key).symlink_to(src/key)
block=dst/'motion'
block.mkdir()
for key in ('targets.npz','clips.json'):
    (block/key).symlink_to(src/'motion'/key)
os.chdir(block)
run.root=matrix/'B/launcher-16'
run.run_job('W49',[here/'support.py'],timeout=0,allow_unattributed=True)
