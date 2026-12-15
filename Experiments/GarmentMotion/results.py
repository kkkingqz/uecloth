"""Independent joint positions, material witnesses, performance and diagnostic aggregation."""
from pathlib import Path
import sys,shutil,csv
import numpy as np
from prepare import write,lengths,fresh
from route import route,points,norm,unit

run,cache,base,bench,geometry,signal,original,refit=map(Path,sys.argv[1:])
out=fresh('Anny_A_motion_stage_six_results')
(out/'sources.txt').write_text('\n'.join(sys.argv[1:]))
def read(path):
    return np.genfromtxt(path,delimiter=',',names=True,encoding='utf8',dtype=None)
def load(folder,name):return np.memmap(folder/name,'f','r').reshape(721,-1,3)
def angle(j):
    a,e,w=j
    return np.rad2deg(np.arccos(np.clip((unit(e-a)*unit(w-e)).sum(1),-1,1)))
def q(t):return np.percentile(t,95)
def stats(z):return {f'ms{v}':np.percentile(z,v) for v in (50,95,99)}
def fmt(rows):
    return [{k:round(float(v),7) if isinstance(v,(np.floating,float)) else v for k,v in r.items()} for r in rows]

motion=[];elastic=[];timing=[];poses=[];segments=[];tests=[];comparisons=[];resources=[]
for file in ('pose.csv','preparation.csv'):shutil.copyfile(cache/file,out/file)
shutil.copyfile(signal/'signal.csv',out/'signal.csv')
for track in ('common','paths'):
    sk=np.load(base/track/'skeleton.npz')
    request=points(sk,sk['poses'])
    rest=angle(request)[0]
    request_angle=angle(request)-rest
    t=read(base/track/'scenario.csv')
    assert np.allclose(request_angle,t['elbow_delta_deg'],atol=2e-5)
    for kind in ('bare','loose','tight','guide','long'):
        case=track+'_'+kind
        d=run/case
        size=30 if kind=='tight' else 34
        z=read(d/'motion.csv').reshape(3,721)
        for k in ('bones','skin','cloth','angle','live_mm','c1_mm'):
            assert (z[k]==z[k][0]).all(),(case,k)
        for j,row in enumerate(z):
            timing.append(dict(track=track,case=kind,rep=j+1,**stats(row['ms'][61:])))
        z=z[0]
        bones=np.fromfile(d/'bones.bin','f').reshape(721,104,3,4)
        joints=points(sk,bones)
        accepted=angle(joints)-rest
        assert np.allclose(accepted,z['angle'],atol=.0001)
        bare=run/(track+'_bare')
        if kind!='guide':
            assert np.array_equal(bones,sk['poses'][:,:,:3])
            assert (d/'rigid.bin').read_bytes()==(bare/'rigid.bin').read_bytes()
        if kind=='long':
            for suffix in ['trace_1.bin','body_1.bin']:
                assert (d/suffix).read_bytes()==(run/(track+'_loose')/suffix).read_bytes()
        rejected=(request_angle-accepted)>.0001
        if kind in ('guide','long'):
            tape=240 if kind=='guide' else 270
            def arc(j,s,h):
                return norm(np.diff(route(j,s,h,512),axis=1)).sum(1)*10
            need=arc(request,15,3)
            spent=arc(joints,z['takeup_mm'],z['indent_mm'])
            # Independent 512-chord reconstruction, strict classification with the measured error reported.
            assert np.array_equal(need>tape,rejected)
            assert spent.max()<tape+.001
            ray=geometry/(track+'_guide/rail_hits.csv')
            hits=read(ray) if kind=='guide' else None
            tests.append(dict(track=track,tape_mm=tape,rest_deg=rest,hard_no_travel_deg=np.rad2deg((tape-160)/65)-rest,
                slide_only_deg=np.rad2deg((tape-145)/65)-rest,cap_deg=np.rad2deg((tape-145)/62)-rest,
                max_spent_mm=spent.max(),min_reserve_mm=(tape-need).min(),max_error_mm=abs(z['reserve_mm']-(tape-need)).max(),
                mismatch=np.count_nonzero((need>tape)!=rejected),cross_skin=(hits['skin']>0).sum() if hits is not None else '',
                cross_cloth=(hits['cloth']>0).sum() if hits is not None else ''))
        wrist=10*norm(joints[2]-request[2])
        motion.append(dict(track=track,case=kind,requested=request_angle.max(),accepted=accepted.max(),
            limited=rejected.sum(),first=np.flatnonzero(rejected)[0] if rejected.any() else '',wrist_max_mm=wrist.max(),
            returned_mm=wrist[-1],peak_slide_mm=z['slide_mm'].max(),repeat_pose_crc_diff=0))
        if kind in ('bare','long'):continue
        lines=np.load(cache/f'{size}_lines.npy')
        hist=lengths(load(d,'trace_1.bin'),lines)
        live=hist.max(1)
        assert abs(live-z['live_mm']).max()<.0002
        err=live-z['c1_mm']
        geo=read(geometry/case/'geometry.csv')
        assert len(geo)==721 and np.all(geo['frame']==np.arange(721))
        for name,ids in [('all',np.ones(721,bool))]+[(k,t['phase']==k) for k in dict.fromkeys(t['phase'])]:
            x=geo[ids]
            segments.append(dict(track=track,case=kind,phase=name,frames=len(x),hit=(x['body']>0).sum(),
                depth_mm=x['depth_mm'].max(),hit_area_cm2=x['hit_cm2'].max(),hit_area_s=x['hit_cm2'].sum()/60,
                self_frames=(x['self']>0).sum(),skin_new_frames=(x['skin_new']>0).sum(),
                **{k:x[k].max() for k in ('warp95','weft95','shear95','major95','major_max','fold95','fold_max','cuff_mm','hem_mm')},
                last30_mm_s=geo['speed_mm_s'][-30:].max() if name=='all' else ''))
        for pct in (0,5,10,15,20):
            material=220*(1+pct/100)
            elastic.append(dict(track=track,case=kind,assumed_pct=pct,peak_mm=live.max(),peak_required_pct=100*(live.max()/220-1),
                worst_reserve_mm=material-live.max(),over_live=(live>material).sum(),over_c1=(z['c1_mm']>material).sum(),
                different=np.count_nonzero((live>material)!=(z['c1_mm']>material)),p95_error_mm=q(abs(err)),
                max_error_mm=abs(err).max(),under_mm=err.max(),over_mm=-err.min()))
        keys=[(330,390),(360,435),(300,420),(300,450)] if track=='common' else [(40,140),(60,160),(40,240),(140,340)]
        for a,b in keys:
            assert np.allclose(bones[a],bones[b],atol=.0001)
            poses.append(dict(track=track,case=kind,a=a,b=b,elbow=accepted[a],c1=z['c1_mm'][a],
                live_a=live[a],live_b=live[b],diff_max_mm=abs(live[a]-live[b]),diff_line_mm=abs(hist[a]-hist[b]).max(),
                slide_a=z['slide_mm'][a],slide_b=z['slide_mm'][b],cuff_a=geo['cuff_mm'][a],cuff_b=geo['cuff_mm'][b]))
        if track=='common' and kind=='tight':
            for name,mode in [(n,m) for n in ('original','refit') for m in ('T0','B3_T1')]:
                root=original if name=='original' else refit
                trace=np.memmap(root/mode/'trace_1.bin','f','r').reshape(961,-1,3)[:721]
                h=lengths(trace,lines).max(1)
                if name=='refit' and mode=='T0':assert np.array_equal(trace,load(d,'trace_1.bin'))
                comparisons.append(dict(fit=name,mode=mode,hold=h[300],slow=h[360],fast=h[435],peak=h.max(),
                                        worst_reserve_15_mm=253-h.max()))
        for i in range(721):
            resources.append(dict(track=track,case=kind,frame=i,request=request_angle[i],angle=accepted[i],
                nominal=z['c1_mm'][i],actual=live[i],slide=z['slide_mm'][i],takeup=z['takeup_mm'][i],indent=z['indent_mm'][i],
                cuff=geo['cuff_mm'][i],contact=geo['body'][i],skin=geo['skin_new'][i]))
control=read(run/'common_guide/motion.csv')[:721]
perf=[]
for mode in ('C1','C2','full','camera','budget'):
    for count in (1,2,4):
        for j,z in enumerate(read(bench/f'{mode}_{count}.csv').reshape(3,721)):
            assert np.array_equal(z['crc'],control['bones'])
            assert np.array_equal(z['first_angle'],control['angle'])
            assert (z['full']+z['low']+z['off']==count).all()
            if mode!='C1':assert np.array_equal(z['first_live'],control['live_mm'])
            if mode=='budget':assert (z['off'][321:451]==count).all() and (z['full'][451:]>0).all()
            perf.append(dict(mode=mode,people=count,repeat=j+1,**stats(z['ms'][61:]),rss_mib=z['rss_mib'][0],
                over4=(z['ms'][61:]>4).sum(),over8=(z['ms'][61:]>8).sum(),over16_7=(z['ms'][61:]>16.7).sum(),
                full=z['full'].sum(),low=z['low'].sum(),off=z['off'].sum(),forced=z['forced'].sum(),
                off_outside=z['off'][z['forced']==0].sum(),mismatch=0,return_deg=z['first_angle'][-1]))
for name,rows in [('motion',motion),('tape',tests),('sensitivity',elastic),('history',poses),('compression',comparisons),
                  ('geometry',segments),('timing',timing),('scale',perf),('frames',resources)]:
    write(out/(name+'.csv'),fmt(rows))
