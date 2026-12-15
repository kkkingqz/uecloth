"""Compare reconstructions, closure gaps and UE traces. No pass thresholds."""
from pipeline import c,styles,verify,write,Path,sys,np,json
from history import read,predict
from prepare import lengths

fits,run,geo,loc,prev=map(Path,sys.argv[1:])
out=c.fresh('Simon_34_transfer_results')
print(out,flush=True)
(out/'sources.txt').write_text('\n'.join(sys.argv[1:]))
cost,metrics,frames,matching,regions=[],[],[],[],[]
runs=read(fits/'runs.csv')
wardrobe=read(run/'wardrobe.csv')
for k in ('teagan','closed','relaxed','open'):
    d=fits/(k+'_1')
    src=d/'paths'
    g=np.load(src/'34.npz')
    meta=json.loads((d/'item.json').read_text())
    trials=[fits/f'{k}_{i}' for i in range(1,4)]
    sec=runs['seconds'][runs['item']==k]
    w=wardrobe[np.char.startswith(wardrobe['case'],k+'_')]
    assert len(w)==9 and not w['resume_delta_mm'].any() and len(np.unique(w['crc']))==1
    times=[read(item/'times.csv') for item in trials]
    checks=[verify(item) for item in trials]
    joined=[np.load(item/'assembled/surfaces/34_continuous_120.npz') for item in trials]
    phases={s:np.median([float(t['seconds'][t['step']==s][0]) for t in times]) for s in times[0]['step']}
    line=dict(style=k,reproductions=len(trials),unique_items=len(set(c.sha(p/'item.json') for p in trials)),
              first_s=sec[0],rebuild_s=np.median(sec[1:]),median_s=np.median(sec),**phases,
              rss_peak_mib=max(max(t['rss_mib']) for t in times),verify_ms=1000*np.median(checks),
              bytes=meta['bytes'],motion_bytes=sum((src/n).stat().st_size for n in ('34.bin','34_budget.bin','34_contact.bin')),
              driver_bytes=w['driver_bytes'][0],vertices=len(g['x']),triangles=len(g['tri']),
              body=max(len(t['body_hits']) for t in joined),crossings=max(len(t['crossing']) for t in joined),
              clear_fits=sum(not(len(t['crossing']) or len(t['body_hits'])) for t in joined),
              restart_mm=max(w['restart_delta_mm']),resume_mm=max(w['resume_delta_mm']))
    for key in ('read_ms','load_with_track_ms','dress_ms','redress_ms'):line[key]=np.median(w[key])
    cost.append(line)
    keys=read(src/'pose.csv')
    table=np.array([keys['line_'+str(i)] for i in range(9)]).T.reshape(18,3,9)[:,[0,2],:].astype('f')
    table.tofile(out/(k+'_history.bin'))
    for track in ('common','paths'):
        name=track+'_'+k
        rd=run/name
        t=read(rd/'motion.csv').reshape(3,721)
        for field in ('frame','bones','cloth','skin','live_mm','slide_mm'):
            assert np.all(t[field]==t[field][0])
        if k=='teagan':
            for f in ('bones.bin','rigid.bin','trace_1.bin','body_1.bin'):
                assert c.sha(rd/f)==c.sha(prev/(track+'_loose')/f)
        else:
            for f in ('bones.bin','rigid.bin'):assert c.sha(rd/f)==c.sha(run/(track+'_teagan')/f)
        z=t[0]
        a=read(geo/name/'geometry.csv')
        x=np.memmap(rd/'trace_1.bin','f','r').reshape(721,-1,3)
        actual=lengths(x,np.load(src/'34_lines.npy')).max(1)
        hist=predict(table,z['request'])
        row=dict(style=k,track=track,frames=len(a),cpu50=0,cpu95=0,cpu99=0,
                 check_mm=max(abs(actual-z['live_mm'])),peak_mm=max(actual))
        for pct in (50,95,99):row['cpu'+str(pct)]=np.median(np.percentile(t['ms'][:,61:],pct,axis=1))
        for label,estimate in [('pose',z['c1_mm']),('history',hist)]:
            err=abs(actual-estimate)
            row[label+'95']=np.percentile(err,95)
            row[label+'Max']=max(err)
        for key in ('body','self','back_pairs','neck_pairs','front_pairs','arm_pairs','other_pairs','skin_new','reversed','rigid_faces'):
            row[key+'_frames']=np.count_nonzero(a[key])
            row[key+'_peak']=max(a[key])
        assert np.all(sum(a[n+'_pairs'] for n in ('back','neck','front','arm','other'))==a['self'])
        for key in ('depth_mm','hit_cm2','fold95','fold_max','warp95','weft95','major95','major_max','rotation','cuff_mm','hem_mm','neck_mm'):
            row[key]=max(a[key])
        row.update(depth_frame=a['depth_mm'].argmax(),hem_min=min(a['hem_mm']),neck_min=min(a['neck_mm']),
                   rest_mm_s=max(a['speed_mm_s'][661:]),rest_skin_mm_s=max(a['skin_speed_mm_s'][661:]))
        extra={}
        if k!='teagan':
            h=read(loc/name/'locations.csv')
            assert len(h)==a['body'].sum()
            for panel in np.unique(h['piece']):
                ids=h['frame'][h['piece']==panel]
                regions.append(dict(style=k,track=track,piece=panel,first=min(ids),last=max(ids),
                                    affected=len(np.unique(ids)),pairs=len(ids),peak=max(np.bincount(ids))))
            front=np.load(src/'front.npz')
            left,right=front['snap']
            constraint=left==right
            assert sum(constraint)==dict(closed=8,relaxed=5,open=0)[k]
            def gap(u,v):return 10*np.linalg.norm(x[:,u]-x[:,v],axis=2)
            buttons=gap(left,right)
            assert not buttons[:,constraint].any()
            u,v=front['center']
            gapline=gap(u,v)
            anchors=np.flatnonzero(np.isin(u,left[constraint]))
            extra=dict(top=buttons[:,0],lower=buttons[:,-1],bottom=gapline[:,-1])
            if len(anchors):
                extra['between']=gapline[:,anchors[0]:anchors[-1]+1].max(1)
            for j in range(8):extra[f'pair_{j+1}']=buttons[:,j]
        for key in ('top','lower','bottom','between'):
            for label,fn in [('min',min),('max',max)]:row[key+'_'+label]=fn(extra[key]) if key in extra else ''
        metrics.append(row)
        for i in range(721):
            frame=dict(style=k,track=track,frame=i,angle=z['angle'][i],slide_mm=z['slide_mm'][i],live_mm=actual[i],c1_mm=z['c1_mm'][i],prediction_mm=hist[i])
            for key in ('body','self','skin_new','depth_mm','cuff_mm','hem_mm','neck_mm'):frame[key]=a[key][i]
            for key in ['top','lower','bottom','between']+['pair_'+str(j+1) for j in range(8)]:
                frame[key]=extra[key][i] if key in extra else ''
            frames.append(frame)
        for i,j in ([(330,390),(360,435)] if track=='common' else [(40,140)]):
            assert z['bones'][i]==z['bones'][j]
            matching.append(dict(style=k,track=track,a=i,b=j,angle=z['angle'][i],length_delta_mm=abs(actual[i]-actual[j]),
              prediction_delta_mm=abs(hist[i]-hist[j]),max_delta_mm=10*np.linalg.norm(x[i]-x[j],axis=-1).max(),
              hem_delta_mm=abs(a['hem_mm'][i]-a['hem_mm'][j]),cuff_delta_mm=abs(a['cuff_mm'][i]-a['cuff_mm'][j])))
for file,rows in [('cost',cost),('metrics',metrics),('frames',frames),('matched',matching),('locations',regions)]:
    for r in rows:
        for key,v in r.items():
            if isinstance(v,(float,np.floating)):r[key]=round(float(v),6)
    write(out/(file+'.csv'),rows)
