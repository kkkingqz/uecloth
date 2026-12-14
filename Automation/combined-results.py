"""Export contact counts and failures separately. Never classify a size by a failed solve."""
import csv
import json
from pathlib import Path
import re
import sys
from collections import Counter

study=Path(sys.argv[1])
spec=Path(__file__).resolve().parents[1]/'Experiments/CombinedFit/trials.txt'
def counts(path):
    by_frame=Counter()
    with path.open() as rows:
        for t,kind,*_ in csv.reader(rows):
            by_frame[int(t),kind]+=1
    pairs=[by_frame[t,'skin'] for t in range(0,721,30)]
    return [by_frame[0,'self'],sum(k>0 for k in pairs),pairs[3],pairs[18],max(pairs)]

def entry(name):
    d=study/name
    # Some recorded runs used a new folder for a technical retry.
    if name=='Gravity-A-100-sport' and (study/'Weighted-A-100-sport').exists():
        d=study/'Weighted-A-100-sport'
    if name=='BandsView50' and (study/'BandsVerify50').exists():
        d=study/'BandsVerify50'
    if not (d/'run.log').exists(): return [name,'pending']
    log=(d/'run.log').read_text(errors='replace')
    kind='editor' if 'UnrealEditor' in log and 'LogEditor' in log else 'game'
    if 'TRP_WHOLE_COMPLETE' not in log or 'LogExit: Exiting.' not in log:
        error=re.search(r'unresolved step=(\d+)',log)
        state='failed' if 'TRP_FIT_FAILED' in log else 'pending'
        return [name,state,kind,error[1] if error else '']
    if not (d/'SHA256SUMS').exists():return [name,'pending']
    if name.startswith('Bands'):
        row=[name,'complete',kind]+['']*10
    else:
        if not (d/'motion.json').exists():return [name,'pending']
        data=json.loads((d/'motion.json').read_text())
        assert data['limit_checks']==720
        row=[name,'complete',kind,'']
        for key in ['shirt_body','shirt_self','skin_new']:
            row.extend([data[key]['dressing_frames'],data[key]['motion_frames']])
        row.extend([data.get('first_shirt_body_pair',{}).get('panel',''),round(data['chest_inward_mm_at_90'],3),data['peak_over_limit']])
    if (d/'core-pairs.csv').exists():row+=counts(d/'core-pairs.csv')
    return row

rows=[entry(s.split()[0]) for s in spec.read_text().splitlines() if s.strip()]
with (study/'summary.csv').open('w') as out:
    writer=csv.writer(out)
    header=['case','state','runtime','failed_step','cloth_skin_fit','cloth_skin_move','cloth_self_fit',
            'cloth_self_move','new_skin_fit','new_skin_move','first_panel','chest_mm','max_edge_over_cap',
            'inner_self_pairs_at_start','inner_skin_samples','inner_skin_pairs_90','inner_skin_pairs_540','inner_skin_peak']
    writer.writerow(header)
    for row in rows:writer.writerow(row+['']*(len(header)-len(row)))
print(Counter(row[1] for row in rows))
for fabric in ('sport','stretch','cotton'):
    batch=[r for r in rows if r[0].startswith('Core-') and r[0].endswith(fabric) and r[1]=='complete']
    print(fabric,len(batch),'clean motion',sum(r[5]==0 for r in batch),'clean fit+motion',sum(r[4]==r[5]==0 for r in batch))
