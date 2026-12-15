"""Build one garment from the locked algorithms. Runtime, pattern and material are separate inputs."""
from common import *
import numpy as np

def metadata(av,pattern,size):
    profile=(av/'profile.txt').read_text().strip()
    params=json.loads((av/'profiles.json').read_text())[profile]
    return dict(body=sha(av/'A.npz'),profile=params,topology=sha(av/'topology.npz'),size=int(size),
                pattern=sha(pattern),material='knit_170_mass1000_angular',closure='pullover',step_mm=18,
                frame=120,driver='glide',algorithms={f.name:sha(f) for f in
                [fit/'fit.py',fit/'panels.py',fit/'fit_cache.py',here/'join.py',stock/'prepare.py',
                 hybrid/'cache.py',driver,here/'package.py',here/'common.py']})

def key(spec):
    return hashlib.sha256(json.dumps(spec,sort_keys=True).encode()).hexdigest()

def validate(folder,spec):
    index=json.loads((folder/'manifest.json').read_text())
    if index['inputs']!=spec or key(spec)!=index['key']:raise ValueError('stale cache')
    for name,digest in index['sha256'].items():
        if sha(folder/name)!=digest:raise ValueError('damaged cache')
    with np.load(folder/'placement.npz') as c:
        i,j=c['edge'].T
        rest=c['rest_mm']
        p=c['positions_m']
        length=np.linalg.norm(rest[i]-rest[j],axis=1)
        assert np.array_equal(length,c['rest_length_mm'])
        assert np.array_equal(np.linalg.norm(p[i]-p[j],axis=1)*1000/length,c['strain_ratio'])
    with np.load(folder/'surface.npz') as g:
        assert np.array_equal(g['uv'],rest*.1)
        assert np.array_equal(g['tri'],g['idx'][g['panels']])
    return index

def compile_item(folder,av,drafts,size,slot):
    pattern=drafts/f'teagan{size}.json'
    spec=metadata(av,pattern,size)
    base=folder/'base'
    sc=folder/'common'
    posed=folder/'paths'
    for d in [base,sc,posed]:d.mkdir()
    (base/'avatar').symlink_to(av.resolve(),target_is_directory=True)
    blender(folder,'join',here/'join.py',av,pattern,folder/'panels',base,fit,size)
    # Limit the loop to one product. Keep the exact original posing and binding code.
    specialize(stock/'prepare.py',folder/'prepare.py','for s in (32,34):',f'for s in ({size},):')
    specialize(hybrid/'cache.py',folder/'bake.py','for size in (32,34):',f'for size in ({size},):')
    blender(folder,'bind',folder/'prepare.py',base,sc)
    blender(folder,'bake',folder/'bake.py',sc,av,posed,'pose')
    start=time.monotonic()
    slot.mkdir(parents=True)
    files={'placement.npz':base/'cache'/str(size)/'placement.npz',
           'surface.npz':posed/f'{size}.npz','runtime.bin':posed/f'{size}.bin'}
    for name,p in files.items():(slot/name).write_bytes(p.read_bytes())
    with np.load(base/'surfaces'/f'{size}_continuous_120.npz') as surf:
        status=dict(body=len(surf['body_hits']),self_hits=len(surf['crossing']))
    manifest=dict(inputs=spec,key=key(spec),contact=status,sha256={p:sha(slot/p) for p in files})
    (slot/'manifest.json').write_text(json.dumps(manifest,sort_keys=True))
    validate(slot,spec)
    record(folder,'persist_verify',time.monotonic()-start,0,0)
    return manifest
