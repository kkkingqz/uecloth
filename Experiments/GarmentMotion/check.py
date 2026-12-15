from pathlib import Path
import sys
from concurrent.futures import ThreadPoolExecutor
from prepare import fresh
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'GarmentTransfer'))
import common as c
run,cache,base=map(Path,sys.argv[1:])
out=fresh('Anny_A_sleeves_accepted_pose_geometry')
(out/'source.txt').write_text(str(run))
def check(leaf):
    dst=out/leaf
    c.blender(dst,'measure',Path(__file__).with_name('observe.py'),run/leaf,cache,base/leaf.split('_')[0],dst,
              c.root/'Experiments/GarmentCompression/geometry.py',limit=600)
    print(leaf,flush=True)
with ThreadPoolExecutor(4) as pool:
    list(pool.map(check,[t+'_'+k for k in ['guide','tight','loose'] for t in ['common','paths']]))
