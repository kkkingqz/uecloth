"""Compact V01.3 evidence. Counts refer to sampled frames, including repeated poses."""
import csv
import sys
from pathlib import Path
import numpy as np
from motion import CLIPS, MODES, COUNTS, table


def read(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def summarize(rows):
    row=rows[0]
    result=dict(body=row['body'],mode=row['mode'],clip=row['clip'] if rows[-1]['clip']==row['clip'] else 'all',
                frames=len(rows))
    for key in COUNTS:
        values=[int(r[key]) for r in rows]
        result[key+'_frames']=sum(v>0 for v in values)
        result[key+'_max']=max(values)
    for key in ('skin_gap_mm','core_gap_mm','knee.L_mm','knee.R_mm','forearm.L_mm','forearm.R_mm','min_area_mm2','litres'):
        worst=min(rows,key=lambda r:float(r[key]))
        result[key]=round(float(worst[key]),6)
        if key.endswith('_mm'):
            result[key+'_at']=worst['clip']+'_'+worst['frame']
    return result


def collect(root,bodies):
    out=root/'summary'
    peaks=[]
    all_rows=[]
    geometry=[]
    arms=[]
    history=[]
    for b in bodies:
        d=root/b
        rest=read(d/'reserve_geometry.csv')[0]
        history.extend(read(d/'fitting.csv'))
        controls=read(d/'reserve_poses.csv')
        assert len(controls)==1931
        control_issues=sum(any(int(r[k]) for k in r if k.endswith('_pairs')) for r in controls)
        geometry.append(dict(**rest,base_issue_frames=control_issues,
                             bytes=sum((d/x).stat().st_size for x in ('Reserve.npz','sections.npz','controls.npz','joints.npz'))))
        for name in ('elbow_probe_1','elbow_probe_0.7','elbow_0.94'):
            trial=read(d/(name+'.csv'))
            arms.append(dict(**summarize(trial),gain=trial[0]['strength'],
                             max_shift_mm=max(float(r['shift_mm']) for r in trial)))
        for mode in MODES:
            frames=read(d/(mode+'.csv'))
            assert [(r['clip'],r['frame']) for r in frames]==[(r['clip'],r['frame']) for r in controls]
            for key in CLIPS:
                peaks.append(summarize([r for r in frames if r['clip']==key]))
            all_rows.append(summarize(frames))
    for key,data in [('elbow',arms),('geometry',geometry),('fitting',history),('motion',all_rows),('clips',peaks)]:
        table(out/(key+'.csv'),data)


if __name__=='__main__':
    collect(Path.cwd(),sys.argv[1:])
