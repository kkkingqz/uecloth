import sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'GarmentTransfer'))
import common as c
c.here=Path(__file__).resolve().parent
c.art=c.root/'Artifacts/GarmentCompression'
run=Path(sys.argv[1])
out=c.fresh(run.name[31:]+'_geometry')
print(out,flush=True)
(out/'source.txt').write_text(str(run))
label,size,track,src,folder=(run/'source.txt').read_text().splitlines()
if size!='30':
    original=Path(sys.argv[2])/f'{label}_{track}_{size}_glide_720steps/trace_1.bin'
    assert (run/'T0/trace_1.bin').read_bytes()[:original.stat().st_size]==original.read_bytes()
def verify(mode):
    p=run/mode
    for name in ['body','trace']:
        assert len({c.sha(p/f'{name}_{i}.bin') for i in range(1,4)})==1
    crc=np.loadtxt(p/'profile.csv',delimiter=',',skiprows=1,usecols=-1,dtype='u4').reshape(6,961)
    assert (crc==crc[0]).all()
    c.blender(out/mode,'geometry',c.here/'geometry.py',run,mode,out/mode/'check',limit=900)
    print(mode,flush=True)
with ThreadPoolExecutor(4) as pool:
    list(pool.map(verify,['T0','B3_T2','S2_T1','B3_T1','S2_T2','LOD_T2','B3_T1x2']))
