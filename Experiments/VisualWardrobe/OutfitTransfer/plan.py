"""Switch outfits within one editor process per profile, using one skeleton stream."""
from pathlib import Path
import sys,json
from sequence import prepare
from package_io import Package,SETS
from costs import read

def plan(package,dst,body):
    p=Package(package)
    assert p.body==body
    restored=read(dst/'restored.csv')
    assert [a['uid'] for a in restored]==list(SETS)
    for a in restored:
        assert a['key']==p.index['keys'][a['uid']]
        assert (int(a['free'])==0)==(a['uid']=='W09')
    prepare(package,dst)
    # Removing an outer layer must recover W09 with no residual motion.
    order=['W09','W21','W09_W21','W09','W44','W09_W44','W09',
           'W21','W09_W21','W44','W09_W44']
    lines=[]
    for i,uid in enumerate(order):
        idx=order[:i].count(uid)
        key,count=('stand',36) if idx else ('joined',390)
        mode='bound' if uid=='W09' else 'base'
        lines.append(f'{uid}_fast{idx} {uid} {key} full all {mode} {count} 4 4 1 1 0 3 0 999\n')
    (dst/'main/plan.txt').write_text(''.join(lines))

if __name__=='__main__':
    plan(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3])
