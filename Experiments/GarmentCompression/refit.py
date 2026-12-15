"""One outer iteration at fitting time. Same initial panels, different body collider."""
import sys
import shutil
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'GarmentTransfer'))
import common as c
lib=c.here
c.here=Path(__file__).resolve().parent
c.art=c.root/'Artifacts/GarmentCompression'
out=c.fresh('Teagan_30_rigid_and_compressed_fit')
print(out,flush=True)
run=Path(sys.argv[1])
(out/'source.txt').write_text(str(run))
for label in ['T0','S2_T1']:
    av=out/label/'avatar'
    shutil.copytree(c.old/'avatar',av)
    raw=dict(np.load(av/'A.npz'))
    points=np.memmap(run/label/'body_1.bin','f','r').reshape(961,-1,3)[300]
    base=np.memmap(run/'T0/body_1.bin','f','r').reshape(961,-1,3)[300]
    assert np.max(abs(raw['vertices_cm']-base))<.001
    raw['vertices_cm']=raw['vertices_cm']+(points-base).astype(float)
    np.savez(av/'A.npz',**raw)
def trial(args):
    label,rep=args
    av=out/label/'avatar'
    folder=av.parent/str(rep)
    folder.mkdir()
    c.blender(folder,'fit',c.fit/'fit.py',av,c.old/'drafts',folder/'panels',30,18,120,'self_contact',0,'reference',1000,'ANGULAR')
    (folder/'avatar').symlink_to(c.old/'avatar',target_is_directory=True)
    c.blender(folder,'join',lib/'join.py',av,c.old/'drafts/teagan30.json',folder/'panels',folder,c.fit,30)
    print(label,rep,flush=True)
with ThreadPoolExecutor(3) as pool:
    list(pool.map(trial,[(s,i) for i in (1,2,3) for s in ('T0','S2_T1')]))
