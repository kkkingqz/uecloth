"""Re-read Newton and Chaos positions with the same immutable 01.8.0 metrics."""
import csv
from pathlib import Path
import sys

import numpy as np
import cloth_exchange as ex


def summary(scene, folder):
    m,a = scene
    run = ex.load(folder)
    stats,series,index = ex.measure(scene,run)
    x = run[1]['position_m']
    hold = index[64:76]
    stats.update(hold_mm=series['response_mm'][hold].mean(),
                 second_mm=series['response_mm'][index[244:256]].mean(),
                 seam_hold_mm='',seam_final_mm='',panel2_peak_pct='',last_length_mm='',
                 tail_mm_s=np.linalg.norm(np.diff(x[index[-31:]],axis=0),axis=2).max()*60000)
    if len(a['seam_pairs']):
        stats['seam_hold_mm'] = series['seam_mm'][hold].mean()
        stats['seam_final_mm'] = series['seam_mm'][-1]
        ids = a['panel']==1
        tri = a['tri'][ids]
        uv = a['uv_m'][a['uv_tri'][ids]]
        stats['panel2_peak_pct'] = max(ex.deformation(x[i:i+64],tri,uv)[0].max()
                                       for i in range(1,len(x),64))*100
    if m['fixture']=='rest':
        stats['last_length_mm'] = np.linalg.norm(np.diff(x[-1].reshape(-1,5,3),axis=0),axis=2).sum(0).mean()*1000
    return stats,series,run


def analyze(suite,out):
    rows = []
    ref = {}
    with (out/'geometry.csv').open() as stream:
        geometry = {(r['variant'],r['case']):r for r in csv.DictReader(stream)}
    for folder in sorted((out/'runs').iterdir()):
        tag,name = folder.name.split('__')
        source = suite/'scenes'/name
        extra = not source.exists()
        scene = ex.load(out/'extra'/name if extra else source)
        stats,curve,run = summary(scene,folder)
        settings = run[0]['settings']
        if name not in ref and not extra:
            ref[name] = {}
            for law in ('stock','barrier'):
                path = suite/'runs'/(name+'_'+law)
                if scene[0]['fixture']=='rest':
                    if law=='barrier':
                        continue
                    path = suite/'runs'/name
                ref[name][law] = summary(scene,path)[0]
        refs = {law+'_'+k:ref.get(name,{}).get(law,{}).get(k,'') for law in ('stock','barrier')
                for k in ('hold_mm','second_mm','peak_pct','over_ms','max_area_pct','return_mm',
                          'seam_hold_mm','seam_final_mm','panel2_peak_pct','tail_mm_s')}
        geom = geometry[tag,name]
        steps = len(curve['time_s'])-1
        ex.require(steps==int(geom['steps'])==settings['substeps']*360,'incomplete substeps')
        row = dict(variant=tag,case=name,steps=steps,**stats,**refs,
                   **settings['import_audit'],loop_ms_per_frame=settings['loop_s']*1000/360,
                   **{k:geom[k] for k in ('hit_steps','max_pairs','first_s')})
        rows.append(row)
    ex.require(len(rows)==len(geometry)==53 and len(ref)==23,'incomplete series')
    with (out/'style3d.csv').open('w') as stream:
        writer = csv.DictWriter(stream,rows[0],lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    print('trajectories',len(rows),'substeps',sum(r['steps'] for r in rows),
          'hits',sum(int(r['hit_steps']) for r in rows))


if __name__=='__main__':
    analyze(*map(Path,sys.argv[1:]))
