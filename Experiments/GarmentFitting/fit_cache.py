"""Static pre-fitted panels. Independent of a running Blender solver."""
from pathlib import Path
import hashlib
import json
import numpy as np


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def inputs(source, pattern, step, size):
    return dict(version=1, body=sha(source/'A.npz'), topology=sha(source/'topology.npz'),
                pattern=sha(pattern), step=float(step), size=int(size),
                algorithm=[sha(Path(__file__).with_name(n)) for n in
                           ('fit.py','panels.py','fit_cache.py')])


def save(folder, source, pattern, seed, size):
    folder.mkdir()
    meta=json.loads((seed/'input.json').read_text())
    assert int(meta['size'])==size and meta['step_mm']==18 and meta['mass_scale']==1000
    assert meta['mode']=='self_contact' and meta['contact']=='reference'
    assert meta['bending_model']=='ANGULAR' and meta['shift_mm']==0
    spec=inputs(source,pattern,18,size)
    spec.update(material='knit_170_mass1000_angular', state='static_zero_speed',
                frame=120, simulation=meta)
    c=np.load(seed/'cut.npz',allow_pickle=False)
    history=np.load(seed/'motion_m.npy',mmap_mode='r',allow_pickle=False)
    assert len(history)>=120
    p=history[119]
    t=c['tri']
    e=np.unique(np.sort(np.concatenate([t[:,[i,i-1]] for i in range(3)]),axis=1),axis=0)
    a,b=e.T
    rest=c['rest_mm']
    lengths=np.linalg.norm(rest[a]-rest[b],axis=1)
    ratios=np.linalg.norm(p[a]-p[b],axis=1)*1000/lengths
    np.savez_compressed(folder/'placement.npz',positions_m=p,edge=e,rest_length_mm=lengths,
                        strain_ratio=ratios,**{k:c[k] for k in c.files if k!='start_mm'})
    spec['data']=sha(folder/'placement.npz')
    (folder/'index.json').write_text(json.dumps(spec,indent=2)+'\n')


def load(folder,source,pattern,step,size):
    spec=json.loads((folder/'index.json').read_text())
    checks=inputs(source,pattern,step,size)
    checks.update(material='knit_170_mass1000_angular',state='static_zero_speed',
                  data=sha(folder/'placement.npz'))
    for key,value in checks.items():
        if spec.get(key)!=value:
            raise ValueError(f'Invalid static cache: {key}')
    meta=spec['simulation']
    with np.load(folder/'placement.npz',allow_pickle=False) as c:
        rest=c['rest_mm']
        p=c['positions_m']
        t=c['tri']
        a,b=c['edge'].T
        length=np.linalg.norm(rest[a]-rest[b],axis=1)
        np.testing.assert_array_equal(length,c['rest_length_mm'])
        np.testing.assert_array_equal(np.linalg.norm(p[a]-p[b],axis=1)*1000/length,c['strain_ratio'])
        seams={k:c[k] for k in c.files if k.endswith(('+','-'))}
        assert len(seams)==10
    return rest,p.astype(float)*1000,t,seams,meta['pieces'],meta['dims_mm']


if __name__=='__main__':
    import sys
    source,drafts,trial,transfer,dest=map(Path,sys.argv[1:])
    for size in (32,34,30):
        seed=trial/'mass_1000_ANGULAR_1' if size==32 else transfer/f'Teagan_{size}_1'
        save(dest/str(size),source,drafts/f'teagan{size}.json',seed,size)
