"""Compact per-pass and pooled measurements, excluding the initial settling ticks."""
from pipeline import cases, save, Path, sys, np, SETTLE
from collections import defaultdict
import csv


def table(file):
    with file.open() as f:
        return list(csv.DictReader(f))


def data(rows,k):
    return np.array([float(r[k]) for r in rows])


def summary(out):
    geo=defaultdict(list)
    for row in table(out/'geometry.csv'):
        geo[row['case']].append(row)
    perf=defaultdict(list)
    for row in table(out/'replay.csv'):
        perf[row['case']].append(row)
    results=[]
    speed=[]
    events=[]
    combined=defaultdict(list)
    for name,uid,clip,preset in cases(out):
        rows=geo[name]
        trace=table(out/'main'/(name+'.csv'))
        assert len(rows)+SETTLE==len(trace)==len(perf[name])
        r=dict(case=name,uid=uid,clip=clip,preset=preset,ticks=len(trace),frames=len(rows))
        for key in ['raw_body','raw_self','mixed_body','mixed_self','body','self','limit',
                    'layer_ignore','layer_mixed','layer_display']:
            v=data(rows,key)
            r[key+'_frames']=sum(v>int(key=='limit'))
            r[key+'_max']=v.max()
        for key in ['mix_mm','late_pin_mm','late_proxy_mm','late_display_mm','double_mm',
                    'support_offset_mm','anchor_offset_mm','free_offset_mm','area_loss_pct','seam_mm','seam_change_mm','seam_edges']:
            r[key]=data(rows,key).max()
        for key in ['pin_mm','proxy_mm']:
            r[key]=data(trace,key).max()
        r['replay_mm']=data(perf[name],'replay_mm').max()
        results.append(r)
        for row in rows:
            if any(int(row[k]) for k in ['body','self','layer_display']) or float(row['limit'])>1:
                events.append(row)
        series=[dict(a,worker_ms=b['worker_ms'],kernel_ms=b['gpu_ms'])
                for a,b in zip(trace,perf[name])][SETTLE:]
        combined[name]=series
        if name.endswith(('_rest','_move')):
            combined[name[:3]+'_reference'].extend(series)
    for name,series in combined.items():
        r=dict(case=name,count=len(series))
        for key in ['input_ms','chaos_ms','worker_ms','kernel_ms','output_ms','submit_ms','draw_ms',
                    'interval_ms','gpu_ms']:
            vals=data(series,key)
            r[key+'_median'],r[key+'_p95']=np.percentile(vals,[50,95])
        speed.append(r)
    save(out/'results.csv',results)
    save(out/'speed.csv',speed)
    if events:
        save(out/'events.csv',events)
    print('ticks',sum(r['ticks'] for r in results),'frames',sum(r['frames'] for r in results))
    for key in ['raw_body','raw_self','mixed_body','mixed_self','body','self','limit',
                'layer_ignore','layer_mixed','layer_display']:
        print(key,sum(r[key+'_frames'] for r in results),max(r[key+'_max'] for r in results))
    for key in ['mix_mm','late_pin_mm','late_proxy_mm','late_display_mm','double_mm','support_offset_mm','anchor_offset_mm','free_offset_mm',
                'area_loss_pct','seam_change_mm','replay_mm']:
        print(key,max((r[key],r['case']) for r in results))
    if (out/'timing-only').exists():
        return
    for k in ['body_ms','fit_ms']:
        print(k,np.percentile(data(table(out/'live.csv')[1:],k),[50,95]))
    for code in ['W44','W21']:
        change=[r for r in table(out/'switch.csv') if r['case'].startswith(code)]
        print(code,'ramp / abrupt',data(change,'ramp_mm').max(),data(change,'abrupt_mm').max())


if __name__=='__main__':
    summary(Path(sys.argv[1]))
