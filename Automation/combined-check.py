"""Match simulation inputs with the actual unpacked Linux demo."""
import csv
import hashlib
from pathlib import Path
import sys
import numpy as np

study,game=map(Path,sys.argv[1:])
base=game/'Shirts'
def digest(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()
tested=set()
for p in study.glob('Core-*/motion.json'):
    trial=p.parent
    _,body,width,fabric=trial.name.split('-')
    material='' if fabric=='sport' else fabric+'-'
    assert digest(base/body/f'fit-{material}width-{width}.bin')==digest(trial/'fit.bin')
    for file in ['Anny.trp','regions.bin','regions.txt','shirt.bin','sleeves.bin','whole.bin','former.bin']:
        assert digest(trial/file)==digest(base/body/file), (trial.name,file)
    r=(trial/'rig.bin').read_bytes()
    initial=(base/body/'rig.bin').read_bytes()
    off=12+8*13348*9
    assert initial[:off]==r[:off] and initial[off+5260*24:]==r[off+5260*24:]
    coords=np.frombuffer(r,dtype='<f4',count=5260*6,offset=off).reshape(-1,6)[:,3:5]
    assert coords.tobytes()==(base/f'{material}width-{width}.bin').read_bytes()
    assert 'TRP_WHOLE_COMPLETE' in (trial/'run.log').read_text()
    tested.add((body,width,fabric))
for file in ['rig.bin','whole.bin','regions.bin','regions.txt']:
    assert digest(base/'Bands'/file)==digest(study/'BandsCore'/file)
print('Game input files validated',len(tested))
preflight={(v['body'],v['cut'].split('-')[1],v['fabric']) for v in csv.DictReader((study/'preflight.csv').open()) if v['result']=='ready'}
print('Remaining',sorted(preflight-tested))
assert tested==preflight and len(tested)==36
