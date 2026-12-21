"""Compact comparisons. Counts are sums of triangle pairs over poses."""
from evaluate import Path, sys, np, save, EVENTS
from collections import defaultdict
import csv


def read(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def group(rows,key):
    parts=defaultdict(list)
    for r in rows:
        parts[key(r)].append(r)
    return parts


def count(a,k):
    return sum(int(r[k]) for r in a)


def peak(a,k):
    return max(float(r[k]) for r in a)


def low(a,k):
    return min(float(r[k]) for r in a)


def costs(a):
    out={}
    for k in ['gpu','wall']:
        val=[float(r[k+'_ms']) if k+'_ms' in r else float(r[k]) for r in a]
        for p in (50,95,99,100):
            out[f'{k}_p{p}_ms']=np.percentile(val,p)
    return out


def main(out,previous,profiles):
    m=out/'metrics'
    pilots=[]
    for trial in ('base','fast','detail','aligned'):
        for passes,a in group(read(out/(trial+'.csv')),lambda r:r['passes']).items():
            assert len(a)==120
            pilots.append(dict(trial=trial,passes=passes,n=len(a),body=count(a,'body'),self=count(a,'self'),
                over=sum(float(r['ratio'])>1 for r in a),stretch=peak(a,'ratio'),**costs(a)))
    save(m/'pilots.csv',pilots)
    def oldkey(r):
        return (r['pair'][-1],r['mode'],r['preset'])
    areas={oldkey(r):r for r in read(previous/'area-summary.csv') if r['pair'].startswith('W44')}
    prior={(*oldkey(r),int(r['frame'])):r for r in read(previous/'events.csv') if r['pair'].startswith('W44')}
    summary=[]
    events=[]
    overview=[]
    for profile in profiles:
        allrows=read(m/(profile+'_frames.csv'))
        alltimes=read(m/(profile+'_times.csv'))
        groups=group(allrows,lambda r:r['case'])
        timing=group(alltimes,lambda r:r['case'])
        assert len(groups)==len(timing)==20 and set(groups)==set(timing)
        for rows in [*groups.values(),*timing.values()]:
            assert [int(r['frame']) for r in rows]==list(range(96))
        for kind in ['move','rest']:
            a=[r for r in allrows if r['case'].endswith(kind)]
            t=[r for r in alltimes if r['case'].endswith(kind)]
            overview.append(dict(profile=profile,clip=kind,frames=len(a),body=count(a,'body'),self=count(a,'self'),
                over=sum(float(r['stretch'])>1 for r in a),stretch=peak(a,'stretch'),pin_mm=peak(a,'pin_mm'),
                near_min_pct=low([r for r in a if r['near_pct']],'near_pct'),**costs(t)))
        for name,a in sorted(groups.items()):
            if not name.endswith('_move'):
                continue
            b,mode,preset,_=name.split('_')
            ref=groups[name[:-4]+'rest']
            k=(b,mode,preset)
            old=areas[k]
            info=dict(profile=profile,body_id=b,mode=mode,preset=preset)
            worst=min(a,key=lambda r:float(r['area_change_pct']))
            summary.append(dict(**info,frames=len(a),body=count(a,'body'),self=count(a,'self'),
                stretch=peak(a,'stretch'),pin_mm=peak(a,'pin_mm'),max_mm=peak(a,'max_mm'),mean_peak_mm=peak(a,'mean_mm'),
                v085_worst_pct=old['min_change_pct'],worst_pct=worst['area_change_pct'],worst_frame=worst['frame'],
                min_area_ratio=low(a,'area_ratio'),v085_area05=old['final_low5'],min_area05=low(a,'area05'),
                min_element=low(a,'area_min'),step95_mm=peak(a,'step95_mm'),second95_mm=peak(a,'second95_mm'),
                quiet95_mm=peak(ref,'step95_mm'),**costs(timing[name])))
            for i in EVENTS['W44']:
                r=a[i]
                control=prior[(*k,i)]
                row=dict(**info,frame=i)
                for side in ('front','back'):
                    row['raw_'+side+'_mm']=control['before_'+side+'_mm']
                    row['v085_'+side+'_mm']=control['after_'+side+'_mm']
                    row[side+'_mm']=float(r[side])-float(ref[i][side])
                events.append(dict(**row,raw_near_pct=control['raw_near_pct'],v085_near_pct=control['near_pct'],
                                   near_pct=r['near_pct'],min_gap_mm=r['min_gap_mm'],area_change_pct=r['area_change_pct']))
    save(m/'summary.csv',summary)
    save(m/'events.csv',events)
    save(m/'overview.csv',overview)


if __name__=='__main__':
    main(*map(Path,sys.argv[1:3]),sys.argv[3:])
