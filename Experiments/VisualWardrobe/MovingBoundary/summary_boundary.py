"""Check both complete batches and retain compact paired evidence for V09."""
from measure_boundary import check, Path, sys, save, EVENTS
from collections import defaultdict
from csv import DictReader


def read(path):
    with path.open() as stream:
        return list(DictReader(stream))


def by(rows,*columns):
    groups=defaultdict(list)
    for row in rows:
        groups[tuple(row[c] for c in columns)].append(row)
    for key in sorted(groups):
        yield dict(zip(columns,key)),groups[key]


def peak(rows,key):
    return max(float(r[key]) for r in rows)


def main(out):
    m=out/'metrics'
    for group in ('main','second'):
        check(out,group)
    runs,motion,quality=([r for g in ('main','second') for r in read(m/f'{g}_{k}.csv')]
                         for k in ('runs','motion','quality'))
    assert len(set(r['case'] for r in runs))==len(runs)==64
    assert sum(int(r['frames']) for r in runs)==11168
    assert len(motion)==4432 and len(quality)==1152
    assert peak(runs,'mix_error_mm')<.001 and peak(runs,'pin_mm')==peak(runs,'proxy_mm')==0
    save(m/'runs.csv',runs)
    totals=[]
    fields=['pair','mode','preset']
    for k,a in by(quality,*fields,'output'):
        assert [int(r['frame']) for r in a]==EVENTS[k['pair'][:3]]
        row=dict(**k,samples=len(a))
        for key in ('body_pairs','self_pairs','seam_body_pairs'):
            row[key]=sum(int(r[key]) for r in a)
            row[key+'_frames']=sum(int(r[key])>0 for r in a)
        for key in ('seam_max_ratio','seam_over_pct','seam_gap95_mm','seam_step95_mm',
                    'loaded_far_pct','replacement_pct','band_to_solver95_mm','band_to_guide95_mm'):
            row[key]=peak(a,key)
        for key in ('gap_min_mm','retained_pct','near_pct'):
            row[key]=min(float(r[key]) for r in a)
        totals.append(row)
    assert len(totals)==128
    save(m/'seam.csv',totals)
    save(m/'events.csv',[r for r in quality if r['output']=='shown'])
    sweep=[]
    for k,a in by(motion,*fields):
        assert [int(r['frame']) for r in a]==list(range(EVENTS[k['pair'][:3]][-1]+1))
        sweep.append(dict(**k,frames=len(a),**{key:peak(a,key) for key in
            ('seam_step95_mm','band_step95_mm','relative95_mm','quiet_step95_mm')},
            late_quiet_mm=peak(a[-12:],'quiet_step95_mm')))
    assert len(sweep)==32
    save(m/'motion.csv',sweep)
    feedback=[]
    for mode in ('fixed','renew'):
        for p in ('normal','drop'):
            for path in sorted((out/'stage').glob(f'*_{mode}{p}.csv')):
                for k,a in by(read(path),*fields,'clip'):
                    assert len(a)==EVENTS[k['pair'][:3]][-1]+1
                    assert peak(a,'over_room_mm')<.001
                    assert all(float(r['effective'])<=float(r['requested'])+.00001 for r in a)
                    feedback.extend(r for r in a if int(r['frame']) in EVENTS[k['pair'][:3]])
    assert len(feedback)==288
    save(m/'feedback.csv',feedback)


if __name__=='__main__':
    main(Path(sys.argv[1]))
