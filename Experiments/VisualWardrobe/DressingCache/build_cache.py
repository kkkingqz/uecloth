"""The bake is local to one immutable recipe. The packaged reader doesn't need this tree."""
import sys
import json
import time
import tempfile
from pathlib import Path
from package_io import sha,Package,SETS,digest

root=Path.cwd()
sources=set()

def track(event,args):
    if event not in ('open','ctypes.dlopen') or not isinstance(args[0],(str,bytes)):
        return
    if event=='open' and args[1] and any(s in args[1] for s in 'wa+'):
        return
    p=Path(args[0]).absolute() if isinstance(args[0],str) else None
    if p is None or not p.is_relative_to(root) or not p.is_file():
        return
    name=p.relative_to(root)
    if name.parts[0] not in ('Experiments','Patterns','Artifacts','Docs'):
        return
    if name.parts[0]=='Artifacts' and 'libs' in name.parts:
        return
    if p.name in ('sf7.bin','cloth.npy','targets.npz','clips.json','clips.txt') or 'parts-run' in name.parts:
        raise RuntimeError('motion input '+str(name))
    if p.suffix!='.pyc':
        sources.add(str(name))

def run(work):
    work.mkdir(exist_ok=True)
    dst=work/'package'
    before=time.monotonic()
    if dst.exists():
        manifest=json.loads((work/'sources.json').read_text())
        for path,value in manifest.items():
            if sha(Path(path))!=value:
                raise ValueError('changed source, prepare a fresh workspace: '+path)
        obj=Package(dst)
        if digest(manifest)!=obj.index['recipe']:
            raise ValueError('inconsistent recipe')
        for uid in SETS:
            obj.open(uid)
        print('REUSED',len(SETS),round(time.monotonic()-before,4))
        return
    sys.addaudithook(track)
    from bake import bake,previous
    from model import probe
    for library in (previous/'geometry.so',previous/'locate.so',probe):
        sources.add(str(library.relative_to(root)))
    import static_fit
    from static_fit import body_inputs,profiles,rigs,reserve,basis
    from package_io import CODES
    here=Path(__file__).resolve().parent
    for p in here.glob('*.py'):
        if p.name in ('package_io.py','bake.py','build_cache.py'):
            sources.add(str(p.relative_to(root)))
    # A failed attempt keeps its diagnostics and never publishes a partial index.
    stage=Path(tempfile.mkdtemp(dir=work,prefix='placement-'))
    model=body_inputs('B',profiles.parent/'inspect.so',rigs,reserve,basis)
    for code in CODES:
        rows=static_fit.fit(stage,code,'B',model,False,archive_contours=False)
        if len(rows)!=4 or not all(r['ok'] for r in rows):
            raise ValueError(code)
    seated=time.monotonic()
    bake(stage,stage/'bundle','pending')
    manifest={p:sha(Path(p)) for p in sorted(sources)}
    index=stage/'bundle/index.json'
    data=json.loads(index.read_text())
    data['recipe']=digest(manifest)
    index.write_text(json.dumps(data,indent=2,sort_keys=True)+'\n')
    (work/'sources.json').write_text(json.dumps(manifest,indent=2)+'\n')
    (work/'placement.txt').write_text(stage.name+'\n')
    (stage/'bundle').rename(dst)
    print('BUILT',len(SETS),'placement_s',round(seated-before,4),'total_s',round(time.monotonic()-before,4))

if __name__=='__main__':
    run(Path(sys.argv[1]).resolve())
