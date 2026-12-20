"""Compact per-method and per-pair summaries for the V04.2 record."""
import csv
from pathlib import Path
import sys
import statistics as stats
from collections import defaultdict


def read(path):
    with path.open() as stream:
        return list(csv.DictReader(stream))


def write(path,rows):
    with path.open('w') as file:
        table=csv.DictWriter(file,fieldnames=list(rows[0]),lineterminator='\n')
        table.writeheader()
        table.writerows(rows)


def table(data):
    groups=defaultdict(list)
    for r in data:
        if not int(r['negative']):
            groups[r['method'],r['profile']].append(r)
    result=[]
    for (method,profile),rows in groups.items():
        def values(k):
            return [float(r[k]) for r in rows]
        out=dict(method=method,profile=profile,n=len(rows))
        for key in ('contact','self','added_contact','added_self','inside_nodes'):
            out[key]=sum(v>0 for v in values(key))
        out['both_zero']=sum(r['self']==r['contact']=='0' for r in rows)
        out['zero_nodes_but_hits']=sum(r['inside_nodes']=='0' and r['contact']!='0' for r in rows)
        for key in ('symmetric_mm','point_mean_mm','rim_mm','rim_z_mm','support_mm',
                    'over_work_pct','over_2pct_area','zone_changes','seam_a_peak','seam_b_peak'):
            out['median_abs_'+key]=round(stats.median(map(abs,values(key))),4)
        for key in ('contact','self','symmetric_mm','point_p95_mm','rim_z_mm','peak_ratio','deep_mm'):
            out['worst_abs_'+key]=round(max(map(abs,values(key))),4)
        result.append(out)
    return result


if __name__=='__main__':
    src,dest=map(Path,sys.argv[1:])
    primary=read(src/'primary/cases.csv')
    anchors=read(src/'anchors/primary/cases.csv')
    assert len(primary)==350 and len(anchors)==150
    assert [r for r in primary if r['method']=='direct']==[r for r in anchors if r['method']=='direct']
    data=primary+[r for r in anchors if r['method']!='direct']
    assert len({tuple(r[k] for k in ('body','code','method','source','profile')) for r in data})==len(data)
    for r in data:
        if r['method']!='direct':
            assert r['body'] not in r['source']
            if r['code']=='W49':
                assert 'B' not in r['source']
    write(dest/'cases.csv',data)
    write(dest/'methods.csv',table(data))
    write(dest/'comparison.csv',[{k:r[k] for k in (
        'code','body','negative','method','source','weight','symmetric_mm','point_mean_mm','rim_z_mm',
        'support_z_mm','contact','self','inside_nodes','over_work_pct','peak_ratio','zone_changes')}
        for r in data if r['profile']=='catalog'])
