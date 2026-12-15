"""Lock the original track, material coordinates and a skeleton-weighted depth budget in cm."""
import sys
from pathlib import Path
import numpy as np

src,body,out=map(Path,sys.argv[1:4])
size=sys.argv[4]
sk=np.load(body/'skeleton.npz')
g=np.load(src/(size+'.npz'))
assert np.array_equal(sk['body'],np.load(src/'skeleton.npz')['body'])
faces=sk['faces']
# No calibration to anatomical pressure. Limit response over wrist, neck, hands and head.
def limit(name):
    for prefix,d in [('spine',.65),('pelvis',.5),('clavicle',.22),('shoulder',.3),
                     ('upperarm',.46),('lowerarm01',.34),('lowerarm02',.21),('wrist',.10),('neck',.16)]:
        if name.startswith(prefix):return d
    return 0.
cap=(np.array(list(map(limit,sk['labels'])))[sk['bi']]*sk['bw']).sum(1)
use=cap>0
f=faces[use[faces].any(1)]
edges=np.unique(np.vstack([f[:,[0,1]],f[:,[1,2]],f[:,[2,0]]]),axis=0)
edges=np.unique(np.vstack((edges,edges[:,::-1])),axis=0)
uv=g['uv'][g['panels']]
inv=np.linalg.inv(uv[:,1:]-uv[:,:1])
with (out/'contact.bin').open('wb') as file:
    for arr,kind in [([len(cap),len(f),len(edges),len(g['tri'])],'i'),(cap,'f'),(f,'i'),(edges,'i'),
                     (g['tri'],'i'),(inv,'f')]:np.asarray(arr,dtype=kind).tofile(file)
np.save(out/'cap.npy',cap)
history=np.load(body/'body.npy',mmap_mode='r')
assert history.dtype==np.float32 and history.shape==(721,len(cap),3)
history.tofile(out/'skin.bin')
print(len(f),use.sum(),len(edges))
