"""Keep raw solver failures visible. No display smoothing in any measurement."""
from setup_case import Path,np,sys,json
from measure import CONTACT,table
import csv
from itertools import groupby


def read(path):
    with path.open() as stream:
        return [{k:v if not v or k in ('case','clip') else float(v) for k,v in row.items()}
                for row in csv.DictReader(stream)]


def section_summary(name,group,rows):
    def stat(key,func):
        values=[r[key] for r in rows if r[key]!='']
        return round(float(func(values)),4) if values else ''
    def count(keys):
        return sum(any(r[k]>0 for k in keys) for r in rows)
    def first(test):
        return next((int(r['k']) for r in rows if test(r)),'')
    item=dict(case=name,part=group,start=int(rows[0]['k']),end=int(rows[-1]['k']),frames=len(rows),
              first_below=first(lambda r:r['hip_mm']<0),end_waist_mm=rows[-1]['waist_mm'],
              max_pct_below=stat('pct_band_below_hip',max),
              min_hip_mm=stat('hip_mm',min),median_length_mm=stat('active_mm',np.median),
              peak_length_mm=stat('active_mm',max),peak_top_mm=stat('top_mm',max),
              peak_bottom_mm=stat('bottom_mm',max),max_cap_ratio=stat('band_ratio_max',max),
              over_ring_frames=sum(r['active_mm']>r['ring_max_mm'] for r in rows),
              over_local_frames=sum(r['band_ratio_max']>1 for r in rows),
              mapped_max_extra_mm=stat('limit_excess_mm',max),max_pct_above=stat('limited_points_pct',max),
              max_tilt_deg=stat('tilt_deg',max),max_fold_mm=stat('fold_mm',max),
              max_slide_mm=stat('slide_mm',max),max_drift_mm=stat('skin_drift_mm',max),
              min_threaded=stat('threaded',min),min_near_pct=stat('near_pct',min),
              min_loaded_mm=stat('loaded_mm',min),min_bounded_mm=stat('bounded_mm',min),
              first_body_hit=first(lambda r:any(r[k] for k in CONTACT[:3])),
              body_frames=count(CONTACT[:3]),cloth_frames=count(CONTACT[3:]))
    item.update({k+'_frames':count([k]) for k in CONTACT})
    return item


def report(out):
    series=[]
    points=[]
    matrix=[]
    attempts=[]
    for path in sorted((out/'cuts').glob('*.csv')):
        name=path.stem
        folder=out/name
        cfg=json.loads((folder/'case.json').read_text())
        frames=read(out/'data'/path.name)
        rows=read(path)
        assert len(rows)==len(frames)-120
        def first(test):
            return next((int(r['k']) for r in frames if test(r)),'')
        drop=first(lambda r:r['hip_mm']<0)
        touch=first(lambda r:any(r[k] for k in CONTACT[:3]))
        gear=first(lambda r:any(r[k] for k in CONTACT[3:]))
        loss=first(lambda r:r['threaded']!='' and r['threaded']<8)
        ctrl='limit' not in cfg
        log=folder/'motion'/cfg['code']/'exit.json'
        job=json.loads(log.read_text())
        assert job['exit']==0
        attempts.append(dict(case=name,source='V05' if ctrl else 'V09.2',body=cfg['body'],code=cfg['code'],
            mode=cfg['mode'],limits=cfg.get('limit','none'),measured=len(frames),
            first_below=drop,first_body_hit=touch,first_fabric_hit=gear,first_loop_loss=loss,
            end_waist_mm=round(frames[-1]['waist_mm'],2),run_s='' if ctrl else round(job['elapsed_s'],2)))
        events={drop,touch,gear,loss,120,148,180}
        for clip,group in groupby(rows,key=lambda r:r['clip']):
            part=list(group)
            if clip=='settle':
                continue
            series.append(section_summary(name,clip,part))
            events.update([int(part[-1]['k']),int(min(part,key=lambda x:x['hip_mm'])['k'])])
        if cfg['code']=='W49':
            window=[r for r in rows if r['k']<=180]
            assert len(window)==61
            series.append(section_summary(name,'120-180',window))
        points.extend(r for r in rows if int(r['k']) in events)
        if not ctrl or cfg['code']!='W49':
            continue
        # Relaxed circumference test on a frozen pose. Negative margin rules out
        # this planar path, positive margin does not prove it is reachable.
        for r in window:
            for length,depth in [(0,0),(1,0),(0,1),(1,1)]:
                available=min(r['active_mm'],r['ring_max_mm']) if length else r['active_mm']
                cut=r['bounded_mm' if depth else 'loaded_mm']
                inclined=r['bounded_oblique_mm' if depth else 'oblique_mm']
                matrix.append(dict(case=name,k=int(r['k']),length=length,depth=depth,
                                   available_mm=available,horizontal_mm=cut,oblique_mm=inclined,
                                   margin_mm=round(available-cut,4),
                                   oblique_margin_mm=round(available-inclined,4) if inclined!='' else ''))
    table(out/'runs.csv',attempts)
    table(out/'parts.csv',series)
    table(out/'events.csv',points)
    table(out/'planes.csv',matrix)
    print('cases',len(attempts),'frames',sum(r['measured'] for r in attempts))


if __name__=='__main__':
    report(Path(sys.argv[1]))
