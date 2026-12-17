"""Isolate the CUDA solves and retain failures and partial output."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time

CONTROL = ('free_300','stretch_2d','lift','exact_limit')


def exported(out):
    return {s.split(' ',2)[1]:Path(s.split(' ',2)[2])
            for s in (out/'export.log').read_text().splitlines() if s.startswith('TRP_EXPORT ')}


def launch(folder,binary,source,backend,timeout=90):
    # The official archive owns a private output tree. Preserve the native
    # session there and copy its reference output back into the experiment.
    output = source/backend if backend=='official' else folder/backend
    if output.exists():
        raise FileExistsError(output)
    start = time.monotonic()
    with (folder/(backend+'.log')).open('x') as log:
        try:
            code = subprocess.run([str(binary),'--path',str(source),'--output',str(output)],
                cwd=source,stdout=log,stderr=subprocess.STDOUT,timeout=timeout).returncode
        except subprocess.TimeoutExpired:
            code='timeout'
    result = dict(code=code,wall_s=time.monotonic()-start)
    (folder/(backend+'.json')).write_text(json.dumps(result))
    if backend=='official' and output.exists():
        shutil.copytree(output,folder/backend)
    print(folder.name,backend,code,round(result['wall_s'],2),flush=True)


def run(out,driver,official):
    exports = exported(out)
    order = ['free_300','stretch_2d','lift','conflict_305','load_limited','load_open']
    order += sorted(set(p.name for p in (out/'cases').iterdir())-set(order))
    for tag in order:
        folder = out/'cases'/tag
        if tag not in exports:
            print(tag,'failed export',flush=True)
            continue
        trial = folder/'session'
        shutil.copytree(exports[tag],trial,ignore=shutil.ignore_patterns('*.pickle','command.sh'))
        launch(folder,driver,trial,'driver')
        if tag in CONTROL:
            launch(folder,official,exports[tag],'official')


if __name__=='__main__':
    run(*(Path(arg).resolve() for arg in sys.argv[1:]))
