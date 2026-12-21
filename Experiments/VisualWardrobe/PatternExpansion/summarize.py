"""Measure W13 on the same clocks and material axes as V09.6.7."""
import sys, json
from pathlib import Path
import numpy as np
from results import stage_stats, edges, returns, read, save, values
from package_io import Package, sha
from inputs import item, strain
from placement import control

TRIALS={'B':'oriented','S':'raised','T':'oriented'}


def regions(live,g,fit,b):
    shown=np.load(live/'W13_fast0/shown.npy',mmap_mode='r')
    ratio=np.array([(strain(g,p.astype(float)*1000)/g['hard_ratio']).max(1) for p in shown[36:]])
    panels=g['panel'][g['face_uv'][:,0]]
    held=fit['pin'][g['f']]
    zones={'all':np.ones(len(panels),bool),'waistband':panels=='waistband',
           'attached':held.all(1),'transition':held.any(1)&~held.all(1),'dynamic':~held.any(1)}
    for k,mask in zones.items():
        a=g['area_mm2'][mask]
        r=ratio[:,mask]
        area=100*((r>1)@a)/a.sum()
        tick,j=np.unravel_index(r.argmax(),r.shape)
        f=np.flatnonzero(mask)[j]
        yield dict(body=b,zone=k,faces=mask.sum(),over_frames=(area>0).sum(),
                   median_area_pct=np.median(area),max_area_pct=area.max(),peak=r.max(),tick=tick+36,
                   face=f,panel=panels[f],flat_y_mm=g['uv'][g['face_uv'][f],1].mean())


def summary(root,bodies):
    records,quality,check,markers,parts,counts,resources,loads=[],[],[],[],[],[],[],[]
    def add(p):
        resources.append(dict(file=str(p.relative_to(root) if p.is_relative_to(root) else p),
                              bytes=p.stat().st_size,sha256=sha(p)))
    for f in ['garments/W13.json','fabrics.json']:
        add(Path('Patterns/Womenswear')/f)
    for f in ['pattern.npz','pattern.json']:
        add(root/'primary/W13'/f)
        assert sha(root/'primary/W13'/f)==sha(root/'repeat/W13'/f)
    original,info=item(root/'primary','W13')
    for trial in ['first','oriented','repaired','relaxed','raised']:
        for p in sorted((root/trial).glob('*/static/*.csv')):
            if trial!='repaired' or 'press' not in p.name:
                records.extend(dict(trial=trial,**r) for r in read(p))
    save(root/'static.csv',records)
    for b in bodies:
        folder=root/TRIALS[b]/b
        cache=folder/'fit/package'
        p=Package(cache)
        rig,layers,_=p.open('W13')
        assert p.files['body']==Package(control/b/'fit/package').files['body']
        (g,fit),=layers
        for k in original:
            np.testing.assert_array_equal(g[k],original[k])
        for f in sorted(cache.iterdir()):
            add(f)
        live=folder/'live'
        for f in ['joined.npy','main/plan.txt','main/motion/'+b+'.bin','reads.json',
                  'W13_fast0/geometry.csv','W13_fast1/geometry.csv']:
            add(live/f)
        accesses=json.loads((live/'reads.json').read_text())
        assert {Path(v).stem for v in accesses if v.endswith('.npz')}==set(p.files)
        trace=read(live/'W13_fast0/geometry.csv')
        for stage in ['guide','solver','mix','display']:
            quality.append(stage_stats(b,'W13',stage,trace))
        check.append(returns(live,b,'W13_fast1','W13'))
        groups={k:np.unique(np.concatenate([g['labels'][info['contours'][piece+'_'+k+'.hem']]
                   for piece in ('front','back')])) for k in 'LR'}
        groups['belt']=np.array(info['supports']['waistband'])
        markers.extend(edges(p,live,'W13',groups))
        parts.extend(regions(live,g,fit,b))
        ue=read(live/'main/W13_fast0.csv')
        wr=read(live/'W13_fast0/timing.csv')
        assert len(ue)==len(wr)==390 and values(ue,'gpu_ms').min()>0
        for seg in read(live/'segments.csv'):
            start=int(seg['first'])
            end=start+int(seg['frames'])
            rows=[r for r in trace if r['stage']=='display' and start<=int(r['tick'])<end]
            loads.append(dict(body=b,segment=seg['key'],n=len(rows),
               contact=(values(rows,'body_outer')>0).sum(),self_frames=(values(rows,'outer_self')>0).sum(),
               self_peak=values(rows,'outer_self').max(),over=(values(rows,'limit')>1).sum(),
               peak=values(rows,'limit').max(),added=(values(rows,'added')>0).sum(),
               core=(values(rows,'reserve')>0).sum(),press_min=values(wr[start:end],'press').min(),
               press_max=values(wr[start:end],'press').max()))
        sizes={f.stem:f.stat().st_size for f in cache.glob('*.npz')}
        solve=sum(json.loads(f.read_text())['seconds'] for f in (folder/'static').glob('*.json'))
        counts.append(dict(body=b,trial=TRIALS[b],pinned=fit['pin'].sum(),free=(~fit['pin']).sum(),
           static_s=solve,package_bytes=sum(f.stat().st_size for f in cache.iterdir()),
           body_bytes=sizes['body'],item_bytes=sizes['item_W13'],
           pair_bytes=sizes['fit_W13']+sizes['set_W13'],read_ms=read(live/'restored.csv')[0]['read_ms'],
           equip_ms=wr[0]['equip_ms'],recorded_s=values(ue,'interval_ms').sum()/1000,
           gpu_ms_median=np.median(values(ue,'gpu_ms')[36:300])))
    for name,rows in [('quality',quality),('return',check),('edges',markers),('regions',parts),
                      ('preparation',counts),('resources',resources),('segments',loads)]:
        save(root/(name+'.csv'),rows)


if __name__=='__main__':
    summary(Path(sys.argv[1]),sys.argv[2:] or TRIALS)
