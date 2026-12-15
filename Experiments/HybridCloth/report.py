"""Exploratory aggregation of stock, driven, and independent solver trajectories."""
import csv
import hashlib
import sys
from pathlib import Path
import numpy as np

cache,source,out=map(Path,sys.argv[1:4])
root=cache.parent
stock=source.parent
def read(path):
    return np.genfromtxt(path,delimiter=',',names=True,dtype=None,encoding='utf8')

def save(name,rows):
    if not rows:return
    with open(out/(name+'.csv'),'w') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def q(a,p=50):
    return round(float(np.percentile(a,p)),5)
def trace(run,rep=1):
    return np.memmap(run/f'trace_{rep}.bin',mode='r',dtype='f').reshape(-1,len(rest),3)
def first(a):
    v=np.flatnonzero(a>0)
    return int(v[0]) if len(v) else ''
def norm(x):return np.linalg.norm(x,axis=-1)
def mm(x):return 10*norm(x)

def stats(a):
    b=a['body']>0
    c=a['self']>0
    starts=np.flatnonzero(np.diff(np.r_[False,b,False].astype(int)))
    return dict(frames=len(a),body=int(b.sum()),self_frames=int(c.sum()),clean=int((~b&~c).sum()),
                streak=int(np.diff(starts)[::2].max(initial=0)),area95=q(a['hit_cm2'],95),
                area_max=max(a['hit_cm2']),depth=max(a['local_depth_mm']),fold95=max(a['fold95']),
                fold=max(a['fold_max']),stretch95=max(a['stretch95']),stretch=max(a['stretch_max']),
                warp=max(a['warp95']),weft=max(a['weft95']),shear=max(a['shear95']),
                cuff_min=min(a['cuff_up_mm']),cuff_max=max(a['cuff_up_mm']),hem_min=min(a['hem_z_mm']),
                hem_max=max(a['hem_z_mm']),speed95=q(a['speed95'],95))

independent={}
for candidate in sorted(root.glob('*Z_Blender_*_450steps')):
    if (candidate/'SHA256SUMS').exists():
        s,r=candidate.name.split('_')[-3:-1]
        independent[s,r[4:]]=candidate
catalog={}
for item in csv.DictReader(open('Docs/Reports/StockCloth/serial/sources.csv')):
    catalog['common',item['size'],'stock']=stock/item['run'],stock/item['analysis']
for d in sorted(root.glob('*Z_Geometry_*_720steps')):
    if not (d/'SHA256SUMS').exists():continue
    run=Path((d/'run.txt').read_text().strip())
    track,size,mode=run.name.split('_')[-4:-1]
    if mode=='substeps':track,mode='paths','stock'
    if mode in ('fixed','smooth') and 'Frame zero' not in (run/'HybridCloth.cpp').read_text():continue
    catalog[track,size,mode]=run,d

rows,phases,times,paths,sources,examples,diverge,entries=[],[],[],[],[],[],[],[]
for (track,size,mode),(run,d) in sorted(catalog.items()):
    g=np.load(cache/(size+'.npz'))
    rest=g['x']
    tag=dict(track=track,size=size,mode=mode)
    data=read(d/'geometry.csv')
    assert len(data)==2163
    hashes=[sha(run/f'trace_{rep}.bin') for rep in range(1,4)]
    sources.append(dict(**tag,run=run.name,geometry=d.name,hashes=len(set(hashes)),trace1=hashes[0],
                        run_manifest=sha(run/'SHA256SUMS'),geometry_manifest=sha(d/'SHA256SUMS')))
    if mode!='stock':
        assert len(set(hashes))==1
        t=read(run/'profile.csv')
        assert len(t)==4326 and len(set(t['crc'][t['frame']==720]))==1
    for rep in range(1,4):
        ids=dict(**tag,rep=rep)
        x=trace(run,rep)
        a=data[data['repeat']==rep]
        start=mm(x[0]-rest).max()
        assert start<.001
        rows.append(dict(**ids,first_body=first(a['body']),first_self=first(a['self']),
                         start_mm=q([start]),end_speed=q(a['speed95'][-30:]),
                         end_cuff=a['cuff_up_mm'][-1],**stats(a[1:])))
        for phase in np.unique(a['phase'][1:]):
            phases.append(dict(**ids,phase=phase,**stats(a[(a['phase']==phase)&(a['frame']>0)])))
        if mode=='stock':
            t=read(run/f'profile_{rep}.csv')[61:]
            core=t['solver_ms']
            render=t['render_ms']
            inspect=t['data_ms']
            avatar=t['body_ms']
            ram=load=init=''
        else:
            t0=t[(t['trace']==0)&(t['repeat']==rep)&(t['frame']>60)]
            core=t0['drive_ms']
            render=t0['render_ms']
            inspect=t0['inspect_ms']
            avatar=np.zeros_like(core)
            ram,load,init=t0['rss_mb'][0],t0['load_ms'][0],t0['init_ms'][0]
        total=core+render+avatar
        times.append(dict(**ids,load_ms=load,init_ms=init,rss_mb=ram,avatar=q(avatar),core=q(core),
                          render=q(render),inspect=q(inspect),ms50=q(total),ms95=q(total,95),ms99=q(total,99)))
        if track=='paths':
            def delta(i,j):
                return q(mm(x[i]-x[j]),95)
            paths.append(dict(**ids,route95=delta(40,140),same95=delta(240,440),other95=delta(340,540),
                              route_cuff=round(a['cuff_up_mm'][40]-a['cuff_up_mm'][140],5),
                              cycles95=delta(200,600),rest95=delta(600,720),return95=delta(0,720),
                              max_return=q(mm(x[0]-x[720]),100)))
        if track=='common':
            for i in [0,1,300,330,360,420,435,450,480,540,600,630,720]:
                u=a[i]
                examples.append(dict(**ids,frame=i,**{k:u[k] for k in ('body','self','skin','hit_cm2',
                    'local_depth_mm','cuff_up_mm','hem_z_mm','fold95','stretch95','stretch_max','speed95')}))
            for rate in ('0.15','1'):
                candidate=independent[size,rate]
                h=trace(candidate)
                b=read(candidate/'check.csv')
                assert len(h)==len(b)==451
                if mode=='skin' and rep==1:
                    entries.append(dict(size=size,rate=rate,run=candidate.name,sha256=sha(candidate/'SHA256SUMS'),
                                        first=first(b['hit_pairs']),first_self=first(b['self_pairs']),
                                        body=(b['hit_pairs']>0).sum(),self_frames=(b['self_pairs']>0).sum(),
                                        time_s=q(b['elapsed_s'],100),avatar_max=max(b['avatar_error_mm']),
                                        gap_max=max(b['gap_max_mm'])))
                for i in (0,1,2,300,310,330,360,420,435,450):
                    delta=mm(x[i]-h[i])
                    diverge.append(dict(**ids,rate=rate,frame=i,mm50=q(delta),mm95=q(delta,95),
                                        mm_max=q(delta,100),arm95=q(delta[rest[:,0]>28],95),
                                        body=a['body'][i],self_pairs=a['self'][i],
                                        ref_body=b['hit_pairs'][i],ref_self=b['self_pairs'][i]))
for k,r in [('runs',rows),('phases',phases),('timings',times),('history',paths),('sources',sources),
            ('samples',examples),('independent',entries),('divergence',diverge)]:save(k,r)
print('records',len(catalog),len(rows),len(entries))
