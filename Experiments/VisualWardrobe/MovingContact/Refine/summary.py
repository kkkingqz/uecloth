"""Compact view of the reverse scan. Retain the full two runs locally."""
import csv
from pathlib import Path
import sys

def summarize(path):
    with path.open() as f:
        rows=list(csv.DictReader(f))
    fields=['body','zone','limit_mm','guard']
    keys=lambda row:tuple(row[name] for name in fields)
    for key in dict.fromkeys(map(keys,rows)):
        group=[r for r in rows if keys(r)==key]
        hits=[r for r in group if int(r['reserve_pairs'])]
        unloading=[r for r in group if float(r['load'])<1]
        item=dict(zip(fields,key,strict=True))
        item.update(states=len(group),hit_states=len(hits),first_hit_target_mm=hits[0]['target_mm'] if hits else '',
                    release_hits=sum(int(r['reserve_pairs'])>0 for r in unloading),
                    min_gap_mm=min(float(a['min_gap_mm']) for a in group),
                    move_step_mm=max(float(a['step_mm']) for a in group if float(a['load'])==1),
                    release_step_mm=max(float(a['step_mm']) for a in unloading))
        for name in ('new_self','reserve_pairs','rotated90','edge_max','bend_max_deg','balance_cc','worst_unmet_mm'):
            item[name]=max(abs(float(a[name])) for a in group)
        yield item

if __name__=='__main__':
    results=list(summarize(Path(sys.argv[1])))
    w=csv.DictWriter(sys.stdout,fieldnames=list(results[0]),lineterminator='\n')
    w.writeheader()
    w.writerows(results)
