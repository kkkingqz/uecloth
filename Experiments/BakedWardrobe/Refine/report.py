"""Collect source tables, retaining failures and separating selected replays."""
from pathlib import Path
import csv
import sys
from model import table

variants='extra local compact fixed smooth mix weave filtered joint center'.split()


def read(path):
    with path.open() as stream:
        return list(csv.DictReader(stream))


def report(o,z):
    dst=z/'summary'
    dst.mkdir(exist_ok=True)
    for name in ('probe','target','contact','skin','coverage','compare','combined','isolate'):
        table(dst/(name+'.csv'),[r for k in 'BST' for r in read(z/f'{k}_{name}.csv')])
    for name,labels in [('motion',variants),('keys','extra local fixed smooth weave'.split()),
                        ('corners',['joint','center'])]:
        rows=[]
        for v in labels:
            for k in 'BST':
                for r in read(z/v/k/(name+'.csv')):
                    rows.append(dict(variant=v,**{a:b for a,b in r.items() if a!='variant' and a!='seconds'}))
        table(dst/(name+'.csv'),rows)
    old={(r['body'],r['clip']):r for r in read(o/'summary/motion.csv')
         if r['method']=='grid' and (r['order']=='turn')==(r['clip']=='bend_arms')}
    rows=[]
    for r in read(dst/'motion.csv'):
        if r['variant'] not in ('compact','filtered'):
            continue
        src=old.pop((r['body'],r['clip']))
        assert src['frames']==r['frames']
        rows.append(dict(body=r['body'],clip=r['clip'],variant=r['variant'],frames=r['frames'],
                         prior_over=src['over_frames'],over=r['over'],prior_ratio=src['ratio'],
                         ratio=r['ratio'],prior_faces=src['over'],faces=r['faces'],
                         contact=r['contact'],fold=r['fold']))
    assert not old and len(rows)==21
    table(dst/'selected.csv',rows)
    for field in ['frames','prior_over','over','contact','fold']:
        print(field,sum(int(r[field]) for r in rows))


if __name__=='__main__':
    report(*map(Path,sys.argv[1:]))
