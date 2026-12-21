"""Repeat geometric tests and historical analysis, excluding solver wall times."""
from pathlib import Path
import hashlib
import sys
import csv
import json


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def verify(root):
    manifest=[]
    for part in ['fit','archive','support','local','belt']:
        a,b=root/part,root/'repeat'/part
        assert sorted(p.name for p in a.iterdir())==sorted(p.name for p in b.iterdir())
        for p in sorted(a.iterdir()):
            other=b/p.name
            if p.suffix=='.json':
                def steps(path):
                    r=json.loads(path.read_text())
                    return {k:[v[:-1] for v in r[k]] for k in ['open','release']}
                assert steps(p)==steps(other),p
            elif p.suffix=='.csv' and part=='fit':
                def table(f):
                    with f.open() as stream:
                        data=list(csv.DictReader(stream))
                    for r in data:
                        r.pop('solve_s')
                    return data
                assert table(p)==table(other),p
            else:
                assert digest(p)==digest(other),p
            manifest.append(p)
    print(len(manifest),'repeated files matching, excluding timings')
    for item in ['releases','restart']:
        if item=='releases':
            manifest+=list((root/item).glob('*.*'))
        else:
            for pattern in ['*/*.npz','*/motion/*.npz','*/motion/*/trajectory.npz',
                            '*/motion/*/audit.json','*/motion/*/exit.json']:
                manifest+=list((root/item).glob(pattern))
    manifest+=list(root.glob('*.csv'))
    with (root/'results.sha256').open('w') as sink:
        for p in sorted(manifest):
            print(digest(p),p.relative_to(root),sep='  ',file=sink)


if __name__=='__main__':
    verify(Path(sys.argv[1]))
