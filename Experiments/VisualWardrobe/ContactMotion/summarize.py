"""Compact tables for the report. Underlying rows are retained in the dated captures."""
import csv
import sys
from pathlib import Path
from itertools import groupby
from statistics import mean


def read(path):
    with path.open() as stream:
        return list(csv.DictReader(stream))


def table(path,rows):
    first=next(rows)
    with path.open('w') as stream:
        w=csv.DictWriter(stream,fieldnames=list(first),lineterminator='\n')
        w.writeheader()
        w.writerow(first)
        w.writerows(rows)


def groups(rows,fields):
    def key(row):
        return tuple(row[k] for k in fields)
    for values,g in groupby(sorted(rows,key=key),key):
        yield dict(zip(fields,values,strict=True)),list(g)


def worst(g,k):
    return max(abs(float(a[k])) for a in g)


def hits(g,k):
    return sum(float(a[k])!=0 for a in g)


def geometry(rows):
    for info,g in groups(rows,('preset','mode')):
        mode=info['mode']
        ref='bounded' if mode in ('wide','safe') else 'mild' if mode=='mild' else 'free'
        info.update(cases=len(g),reference=ref,new_self=hits(g,'self_vs_'+ref),
                    new_reserve=hits(g,'reserve_vs_'+ref))
        for k in ('reserve','self_vs_gravity','self_vs_free','rotated90'):
            info['cases_'+k]=hits(g,k)
        for k in ('edge_max','bend_deg','outward_mm','over_room_mm','volume_pressure_cc','volume_reference_cc','volume_free_cc'):
            info['max_'+k]=worst(g,k)
        yield info


def scan(rows):
    for info,g in groups(rows,('body','mode')):
        assert [int(a['frame']) for a in g]==list(range(len(g)))
        info['frames']=len(g)
        for k in ('reference_reserve','reserve','new_self','new_reserve','added_vs_gravity','rotated90'):
            info['frames_'+k]=hits(g,k)
        for k in ('reference_core_mm','core_mm','reference_near_mm','near_mm','carry_mm','material_mm','new_self',
                  'effect_step_mm','rotated90','edge_max','over_room_mm','pressure_cc','reference_cc'):
            info['max_'+k]=worst(g,k)
        info['release_mm']=g[-1]['effect_mm']
        yield info


def movement(rows):
    for info,g in groups(rows,('body','clip','zone')):
        info['frames']=len(g)
        for k in ('hard','soft','wide','mild'):
            name=k+'_step_mm'
            info[k+'_max_mm']=worst(g,name)
            info[k+'_mean_mm']=round(mean(float(a[name]) for a in g[1:]),6)
        info['carry_max_mm']=worst(g,'carry_peak_mm')
        info['slide_max_mm']=worst(g,'material_mm')
        info['after_release_mm']=g[-1]['tail_mm']
        yield info


if __name__=='__main__':
    src,dst=map(Path,sys.argv[1:])
    rows=read(src/'primary/surface.csv')
    assert len(rows)==2772
    table(dst/'modes.csv',geometry(rows))
    table(dst/'sweep.csv',scan(read(src/'sweep/primary.csv')))
    table(dst/'movement.csv',movement(read(src/'primary/travel.csv')))
