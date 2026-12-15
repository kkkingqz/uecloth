"""Verify every selected input and replay, including profile duplicates."""
from pathlib import Path
import csv
import hashlib
import sys
import numpy as np

out=Path(sys.argv[1])
def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

checked={}
changed=[]
def verify(d,expected):
    manifest=d/'SHA256SUMS'
    assert digest(manifest)==expected
    for line in manifest.read_text().splitlines():
        h,name=line.split('  ',1)
        actual=digest(d/name)
        if h!=actual:
            assert name=='console.log'
            changed.append(d.name)
        checked[str(d/name)]=actual
seen=set()
for row in csv.DictReader(open(out/'sources.csv')):
    root=Path('Artifacts')/('StockCloth' if row['mode']=='stock' else 'HybridCloth')
    run=root/row['run']
    check=Path('Artifacts/HybridCloth')/row['geometry']
    if row['track']=='common' and row['mode']=='stock':check=root/row['geometry']
    verify(run,row['run_manifest'])
    verify(check,row['geometry_manifest'])
    seen.add((row['size'],row['track'],row['mode']))
    if row['mode']!='stock':
        # Machine-local path to the recorded cache, checked before UE launched.
        h,p=(run/'inputs.sha256').read_text().splitlines()[0].split('  ',1)
        assert h==digest(Path(p))
        if str(Path(p).parent/'cache.py') not in checked:verify(Path(p).parent,h)
for row in csv.DictReader(open(out/'independent.csv')):
    verify(Path('Artifacts/HybridCloth')/row['run'],row['sha256'])
assert seen=={(s,t,m) for s in ('32','34') for t in ('common','paths')
              for m in ('stock','skin','raw','pose','slide','fixed','smooth','glide')}
assert len(list(csv.DictReader(open(out/'independent.csv'))))==4
print(len(checked),'verified entries including updated console logs',len(changed))
print(*changed,sep='\n')
(out/'verified.sha256').write_text(''.join(f'{v}  {k}\n' for k,v in sorted(checked.items())))
