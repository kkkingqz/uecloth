"""Prepare the finite research catalogue once. Never write to V09.3 or UE1."""
import json
import tempfile
import subprocess
import sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from library import session_groups,groups,setup,prior,files_hash,dimensions,patterns,layers

session_groups()
here=Path(__file__).resolve().parent

def build(folder):
    folder.mkdir(parents=True,exist_ok=True)
    for uid in groups:
        if not (folder/uid/'uid').exists():
            with tempfile.TemporaryDirectory(dir=folder) as tmp:
                setup(Path(tmp)/uid,uid)
                (Path(tmp)/uid).rename(folder/uid)
    def make(pair):
        targets=[pair+'_skin',pair+'_inner']
        if not all((folder/t/'uid').exists() for t in targets):
            with tempfile.TemporaryDirectory(dir=folder) as tmp:
                subprocess.run([sys.executable,here/'underlayer.py',tmp,pair],check=True)
                for t in targets:
                    if not (folder/t).exists():
                        (Path(tmp)/t).rename(folder/t)
    pairs=sorted({uid[:5] for uid in groups})
    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(make,pairs))
    out={}
    for uid in sorted([*groups,*[p+'_'+s for p in pairs for s in ('skin','inner')]]):
        sub=folder/uid
        assert (sub/'uid').read_text()==uid
        room=sub/'room'/uid
        nb,n,count=dimensions(uid)
        assert (room/'sf7.bin').stat().st_size>(nb+n)*count*12
        paths=[room/'sf7.bin',room/'clips.txt',sub/'panels.bin',sub/'panels.txt',sub/'fabrics.txt']
        paths+=[patterns/c/'pattern.npz' for c in layers(uid)]
        if uid in groups:
            paths.extend([room/'support.bin',room/'fabric.txt'])
        out[uid]=dict(count=count,body=nb,cloth=n,sha=files_hash(paths))
        print(uid,out[uid],flush=True)
    assert len(out)==24
    tmp=folder/'catalog.tmp'
    tmp.write_text(json.dumps(out,indent=2))
    tmp.replace(folder/'catalog.json')

if __name__=='__main__':
    build(Path(sys.argv[1]).resolve())
