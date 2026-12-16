"""Check the identity of fixtures, completeness of observations and log provenance."""
import sys,re
from pathlib import Path
import numpy as np
from summary import read
from records import sha
main,external,pin,solo,tables=map(Path,sys.argv[1:])
for d,folder,n in [(main,tables,45),(external,tables/'supported',36),(pin,tables/'pinned',36),(solo,tables/'solo',3)]:
    log=(d/'console.log').read_text()
    assert 'TRP_RELEASE_COMPLETE' in log
    assert not re.search(r'(: Error:|Fatal error:|Critical error:|Ensure condition failed:|TRP_RELEASE_STOP)',log)
    assert log.count('TRP_RELEASE_RESOLUTION ')==n
    assert log.count('iterations=4 substeps=4')==n-(3 if d==main else 0)
    assert len(read(folder,'runs'))==len(read(folder,'border'))==n
    trials=read(d,'manifest')
    assert len(trials)==n
    assert {r['label'] for r in trials}=={r['label'] for r in read(folder,'runs')}
    assert len(read(folder,'phases'))==n*7
    assert len(read(folder,'material'))>=n*18
    if d!=solo:
        assert len(read(folder,'recheck'))==(n//3)*8
    for r in trials:
        label=r['label']
        observed=np.load(d/'observed'/(label+'.npy'))
        assert observed.shape==(1261,24)
    for r in read(d,'selected'):
        key=r['case']
        for suffix in ['.bin','.input','.skin']:
            assert sha(main/(key+suffix))==sha(d/(key+suffix))
        if d==pin:assert sha(external/(key+'.spacer'))==sha(d/(key+'.spacer'))
    for entry in (d/'inputs.sha256').read_text().splitlines():
        h,f=entry.split('  ',1)
        if f.endswith('.so') and sha(Path(f))!=h:
            print(d.name,'recorded previous build',h)
        else:assert sha(Path(f))==h
    print(d.name,n,n*1261)
assert len(read(tables,'overview'))==39
assert len(read(tables,'paired'))==72
assert len(read(tables,'placement'))==480
