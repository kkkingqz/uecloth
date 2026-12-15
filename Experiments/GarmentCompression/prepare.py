"""Rebind a welded size 30 without altering the original joint transforms or the pattern."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'GarmentTransfer'))
import common as c
c.art=c.root/'Artifacts/GarmentCompression'
c.here=Path(__file__).resolve().parent
out=c.fresh('Anny_A_Teagan_30_'+sys.argv[1])
print(out,flush=True)
base=c.old if len(sys.argv)==2 else Path(sys.argv[2])
for name in ['common','paths']:(out/name).mkdir()
c.specialize(c.stock/'prepare.py',out/'prepare.py','for s in (32,34):','for s in (30,):')
c.specialize(c.hybrid/'cache.py',out/'bake.py','for size in (32,34):','for size in (30,):')
c.blender(out,'bind',out/'prepare.py',base,out/'common')
c.blender(out,'bake',out/'bake.py',out/'common',c.old/'avatar',out/'paths','pose')
