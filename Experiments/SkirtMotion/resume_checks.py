"""Resume only measurements missing after an interrupted run. Never pad the original files."""
from observe import *
d=Path(sys.argv[1])
start=time.monotonic()
batch=[r for r in jobs7(d) if not (d/'observed'/(r['label']+'.npy')).exists()]
if len(sys.argv)>2:batch=[r for r in batch if r['rep']==sys.argv[2]]
print('remaining',len(batch),flush=True)
with ProcessPoolExecutor(6,mp_context=mp.get_context('fork')) as pool:
    list(pool.map(measure,[(d,r) for r in batch]))
print('elapsed',time.monotonic()-start)
