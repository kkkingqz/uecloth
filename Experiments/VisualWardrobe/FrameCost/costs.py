"""Report synchronous costs, without adding overlapping host, CUDA and RHI clocks."""
import csv,json,re,sys
from pathlib import Path
import numpy as np


def read(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def save(path,rows):
    with path.open('w') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        for r in rows:
            w.writerow({k:round(float(v),5) if isinstance(v,(float,np.floating)) else v for k,v in r.items()})


def values(data,k):
    v=np.array([float(r[k]) for r in data])
    assert np.isfinite(v).all(),k
    return v


def host(root,label):
    trace=read(root/(label+'.host.csv'))
    rows=trace[1:]
    assert rows and float(trace[0]['s'])==0
    d=dict(run=label,seconds=float(rows[-1]['s']),samples=len(rows),
           initial_gpu_mib=float(trace[0]['gpu_total_mib']),initial_busy=float(trace[0]['gpu_busy_pct']))
    for k in ('ue_cores','worker_cores','external_cores','gpu_busy_pct','gpu_total_mib','ue_mib','worker_mib'):
        v=values(rows,k)
        d[k]=np.median(v)
        d[k+'_max']=v.max()
    for k in ('all_cores','other_cores','wait_cores','swap_in_mib_s','swap_out_mib_s','available_mib'):
        v=values(rows,k) if k in rows[0] else None
        d[k]=np.median(v) if v is not None else ''
        d[k+'_p95']=np.percentile(v,95) if v is not None else ''
        d[k+'_max']=v.max() if v is not None else ''
    d['external_peak_name']=rows[values(rows,'external_cores').argmax()]['top_external']
    return d


def one(root,label):
    folder=root/label
    lean=int(label=='timing')
    log=(folder/'main/run.log').read_text(errors='replace')
    assert 'api=Vulkan' in log and 'hardware=1 timestamps=1 solver=CPU' in log
    assert 'V07_BEGIN 1440x900' in log
    count={'reference':2,'compare':6,'timing':10}[label]
    assert f'V07_COMPLETE {count}' in log
    names=(folder/'main/plan.txt').read_text().splitlines()
    assert len(names)==count
    assert json.loads((folder/'reads.json').read_text())
    opening={k:float(ms) for k,flag,ms in re.findall(r'V966_OPEN (\w+) (\d) ([.\d]+)',log) if int(flag)==lean}
    assert len(opening)==count
    body_read=float(re.search(r'read body ms ([.\d]+)',(folder/'worker.log').read_text())[1])
    rows=[]
    initial=[]
    monitors=[]
    if lean:
        watch=read(root/'timing.host.csv')[1:]
        lines=(folder/'worker.log').read_text()
    for idx,line in enumerate(names):
        name,uid,key,*_=line.split()
        assert key==('whole' if lean else 'joined')
        main=folder/'main'
        data=folder/name
        for f in (data/'source.bin',data/'shown.npy',main/(name+'.bin'),main/(name+'.solver')):
            assert f.exists()==(not lean),f
        ue=read(main/(name+'.csv'))
        wr=read(data/'timing.csv')
        assert len(ue)==len(wr)==390
        for i,(a,b) in enumerate(zip(ue,wr)):
            assert int(a['step'])==int(b['step'])==i and int(a['restart'])==int(not i)
            assert int(a['sub'])==int(a['it'])==(4 if i else 0)
            assert float(a['pin_mm'])==float(a['proxy_mm'])==0.
            assert float(a['gpu_ms'])>0 and a['ispc']=='1'
            assert int(b['reused'])==int(name.endswith('fast2'))
            assert i<36 or not int(b['cached'])
        data={k:values(src,k) for src in (ue,wr) for k in src[0] if k!='level'}
        d=data
        assert np.ptp(d['bytes'])==0
        d['exchange_ms']=d['input_ms']+d['output_ms']
        d['other_ms']=d['exchange_ms']-d['calc_ms']-d['tissue_ms']
        d['socket_ms']=d['rx_ms']+d['tx_ms']
        d['cuda_ms']=sum(d[k] for k in ['gap_gpu_ms','guide_gpu_ms','anchor_gpu_ms','display_gpu_ms'])
        assert not lean or d['record_ms'].max()<5.
        common=dict(run=label,case=name)
        if lean:
            method=name.rsplit('_',1)[1][:-1]
            audited='reference' if method=='full' else 'compare'
            source=root/'control.txt'
            archive=Path(source.read_text().strip()) if source.exists() else root
            reference,=(archive/audited).glob(uid+'_'+method+'?/timing.csv')
            verified=read(reference)
            for field in ('press','carry_mm','bytes','cached','active'):
                np.testing.assert_allclose(d[field],values(verified,field),atol=1.e-6,rtol=0.)
            start=float(re.search(r'start '+name+r' ([.\d]+)',lines)[1])
            end=float(re.search(r'done '+name+r' [.\d]+ ([.\d]+)',lines)[1])
            samples=[row for row in watch if start+1<float(row['epoch'])<=end]
            assert samples
            mon=dict(case=name,samples=len(samples))
            for k in ['ue_cores','worker_cores','other_cores','wait_cores','swap_in_mib_s','swap_out_mib_s',
                      'ue_mib','worker_mib','gpu_total_mib','gpu_busy_pct','available_mib']:
                v=values(samples,k)
                mon[k],mon[k+'_p95'],mon[k+'_max']=np.percentile(v,[50,95,100])
            monitors.append(mon)
        initial.append(dict(**common,read_body_ms=body_read if not idx else '',open_ms=opening[name],
            reused=int(d['reused'][0]),worker_equip_ms=d['equip_ms'][0],first_compute_ms=d['calc_ms'][0],
            input_ms=d['input_ms'][0],chaos_init_ms=d['chaos_ms'][0],first_interval_ms=d['interval_ms'][0],
            reserved_mib=d['cache_mib'][0],peak_ue_mib=d['rss_mib'].max(),active=int(d['active'][0]),
            particles=int(d['particles'][0]),dynamic=int(d['dynamic'][0]),proxy=int(d['proxy'][0]),
            bytes=int(d['bytes'][0]),saved_stand=int(sum(d['cached']))))
        for phase,sl in [('motion',slice(36,300)),('stop',slice(300,390)),('stand',slice(1,36))]:
            a=d['interval_ms'][sl]
            r=dict(**common,phase=phase,n=len(a),avg_ms=a.mean(),fps=1000./a.mean(),
                   worst_ms=a.max(),over33=int((a>1000/30).sum()),over16=int((a>1000/60).sum()))
            for k in ('interval_ms','draw_ms','input_ms','chaos_ms','output_ms','submit_ms','gpu_ms',
                      'tissue_ms','body_ms','guide_ms','display_ms','calc_ms','cpu_ms','exchange_ms','other_ms',
                      'socket_ms','record_ms','cuda_ms','gap_gpu_ms','guide_gpu_ms','anchor_gpu_ms','display_gpu_ms'):
                r[k],r[k+'_p95']=np.percentile(d[k][sl],[50,95])
            rows.append(r)
    if monitors:
        save(root/'background.csv',monitors)
    return rows,initial


def report(root,labels):
    rows=[]
    initial=[]
    for name in labels:
        r,i=one(root,name)
        rows.extend(r)
        initial.extend(i)
    save(root/'windows.csv',rows)
    save(root/'entry.csv',initial)
    setup=[] if (root/'control.txt').exists() else ['create','reload','profile']
    save(root/'host.csv',[host(root,k) for k in [*setup,*labels]])
    save(root/'motion.csv',[r for r in rows if r['phase']=='motion'])
    for r in rows:
        if r['phase']=='motion':
            print(r['run'],r['case'],*[round(r[k],2) for k in ('interval_ms','interval_ms_p95','fps','body_ms','guide_ms','display_ms','chaos_ms','gpu_ms','cuda_ms')])


if __name__=='__main__':
    report(Path(sys.argv[1]),sys.argv[2:] or ['reference','compare','timing'])
