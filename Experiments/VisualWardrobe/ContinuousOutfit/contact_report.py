"""Report contacts before and after display, and separate boundary and sustained defects."""
from pathlib import Path
import sys
import numpy as np
from DressedMotion.audit import read,save
from metrics import col

def aggregate(name,part,stage,rows):
    def a(k): return col(rows,k)
    body=a('body_outer')+a('body_top')
    folds=a('outer_self')+a('top_self')
    layers=a('outer_top')
    over=a('limit')>1.
    skin=a('added')
    reserve=a('reserve')
    def count(v): return int(np.count_nonzero(v))
    def tick(v): return int(rows[int(v.argmax())]['tick'])
    bad=(body+folds+layers>0)|over
    return dict(case=name,part=part,stage=stage,frames=len(rows),body=count(body),self=count(folds),
                layers=count(layers),over=count(over),held_over=count(a('held')>1.),
                clean=len(rows)-count(bad),skin_added=count(skin),reserve=count(reserve),
                max_body=int(body.max()),max_self=int(folds.max()),max_layers=int(layers.max()),
                max_ratio=a('limit').max(),max_held=a('held').max(),max_skin_added=int(skin.max()),
                max_reserve=int(reserve.max()),ratio_tick=tick(a('limit')),max_display_pin_mm=a('display_pin_mm').max(),
                max_solver_display_mm=a('solver_display_mm').max(),solver_display_tick=tick(a('solver_display_mm')),
                max_mix_error_mm=a('mix_error_mm').max())

def report(out,subset):
    parts=read(out/'segments.csv')
    summary=[]
    events=[]
    for line in (out/'main/plan.txt').read_text().splitlines():
        name=line.split()[0]
        if subset and name not in subset: continue
        geo=read(out/name/'geometry.csv')
        count=int(line.split()[6])
        assert len(geo)==4*count
        for stage in ['guide','solver','mix','display']:
            rows=[row for row in geo if row['stage']==stage]
            assert [int(z['tick']) for z in rows]==list(range(count))
            for seg in parts:
                j=int(seg['first'])
                sample=rows[j:j+int(seg['frames'])]
                summary.append(aggregate(name,seg['key'],stage,sample))
                if j:
                    events.append(rows[j])
            total=aggregate(name,'route',stage,rows[int(parts[1]['first']):])
            summary.append(total)
            if stage in ('solver','display'):
                print(name,stage,*(total[k] for k in ['body','self','layers','over','clean','max_ratio','skin_added','reserve']))
    if not subset:
        save(out/'contacts.csv',summary)
        save(out/'seams.csv',events)
if __name__=='__main__':
    report(Path(sys.argv[1]),sys.argv[2:])
