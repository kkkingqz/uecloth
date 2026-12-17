"""Compare separately calibrated suites on identical input hashes and times."""
import csv
from pathlib import Path
import sys

import numpy as np

import cloth_exchange as ex


def read(root):
    with (root/'style3d.csv').open() as stream:
        return {(r['variant'],r['case']):r for r in csv.DictReader(stream)}


def compare(first,second,output):
    before,after = read(first),read(second)
    ex.require(before.keys()==after.keys(),'unpaired series')
    rows = []
    for (variant,name),r in after.items():
        folder = variant+'__'+name
        (mi,a),(mj,b) = [ex.load(root/'runs'/folder) for root in (first,second)]
        ex.require(mi['scene_sha256']==mj['scene_sha256'],'changed scene')
        np.testing.assert_array_equal(a['time_s'],b['time_s'])
        delta = np.linalg.norm(a['position_m']-b['position_m'],axis=2)*1000
        row = dict(variant=variant,case=name,max_node_mm=delta.max(),final_node_mm=delta[-1].max())
        for key in ('peak_pct','hold_mm','second_mm','return_mm','hit_steps'):
            row['delta_'+key] = float(r[key])-float(before[variant,name][key])
        rows.append(row)
    with output.open('x') as stream:
        writer = csv.DictWriter(stream,rows[0],lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


if __name__=='__main__':
    compare(*map(Path,sys.argv[1:]))
