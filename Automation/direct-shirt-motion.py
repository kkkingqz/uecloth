"""Put the first non-neutral pose immediately after step 90, preserving the fit."""
import shutil, sys
from pathlib import Path
import numpy as np

grid,out=map(Path,sys.argv[1:])
for name,start in [('Bend',106),('Turn',286),('Elbow',466)]:
    for b in 'AC':
        src=grid/b/'width-100'
        dst=out/name/b/'width-100'
        (dst/'sport').mkdir(parents=True)
        for k in ['shirt.bin','shirt.npz','former.bin','input.txt','sport/fit.bin','sport/fit.json']:
            shutil.copy(src/k,dst/k)
        rig=(src/'rig.bin').read_bytes()
        n=721*104*64
        matrices=np.frombuffer(rig[-n:],'<f4').reshape(721,104,4,4)
        assert np.array_equal(matrices[start-1],matrices[90])
        assert not np.array_equal(matrices[start],matrices[90])
        result=matrices.copy()
        result[91:]=matrices[np.minimum(720,np.arange(start,start+630))]
        (dst/'rig.bin').write_bytes(rig[:-n]+result.tobytes())
