"""Read the data actually submitted by the Linux editor, including cold replays."""
import csv
import sys
import re
from PIL import Image
from library import (Path, np, prior, groups, dimensions, item, patterns, rigs, view, SETTLE, parse,
                     original, arrays, json, digest, files_hash)
from recipes import changed
from inspect_outfit import contacts, KEYS, strain

def save(file,rows):
    with file.open('w') as fp:
        w=csv.DictWriter(fp,fieldnames=rows[0],lineterminator='\n')
        w.writeheader()
        w.writerows(rows)

def points(path,n,count):
    return np.memmap(path,dtype='<f4',mode='r',shape=(count,n,3))

def maxdist(a,b):
    return max(float(np.linalg.norm((p-q)*1000.,axis=1).max()) for p,q in zip(a,b,strict=True))

def measure(root,uid):
    nb,n,count=dimensions(uid)
    g,_=item(patterns,uid[:3])
    t,_=item(patterns,'W09')
    top=uid.endswith('_top')
    empty=np.empty((0,3),'i')
    outer=len(g['mass'])
    src=prior/groups[uid]
    ref=view(src/'room',uid,'move',n,nb)[:count]
    frame=slice(SETTLE,None)
    saved=points(src/'main'/(uid+'.bin'),n,count)
    rig=np.load(rigs/uid[4]/'rig.npz')
    log=(root/'run.log').read_text()
    assert f'V94_COMPLETE {uid} 7' in log and 'hardware=1 timestamps=1' in log
    assert not re.search('Error:|Failed to compile Material|V94_FIT_FAILED',log)
    results=re.findall(r'V94_RESULT (\d+) (\w+) ([\d.]+) (.+)',log)
    assert len(results)==7
    records=[]
    stats=[]
    keys=[]
    before={}
    for idx,action,ts,path in results:
        job=root/idx
        data=(job/('cold' if idx=='6' else 'fit')).read_text()
        rows=parse(uid,data)
        key=(job/'key').read_text()
        assert digest(uid,(root/'inputs').read_text(),rows)==key
        keys.append(key)
        dst=Path(path)
        assert files_hash([dst/'display.bin'])==(dst/'checksum').read_text()
        if idx in ('1','2','7'):
            assert rows==original(uid)
        if idx in ('3','5','6'):
            assert rows==changed(uid)
        if action=='hit':
            assert key in before and before[key]==dst
        if action=='done':
            assert dst==job/groups[uid] and json.loads((dst/'rows.json').read_text())==json.loads(json.dumps(rows))
            before[key]=dst
        records.append(dict(case=uid,request=idx,operation=action,elapsed_s=ts,key=key,target=dst.parent.name))
        if action=='hit':
            continue
        main=dst/'main'
        trace=np.genfromtxt(main/(uid+'.csv'),delimiter=',',names=True)
        assert len(trace)==count and np.array_equal(trace['step'],np.arange(count))
        assert trace['restart'].sum()==trace[0]['restart']==1
        assert trace['pin_mm'].max()==trace['proxy_mm'].max()==0
        assert (trace['gpu_ms']>0).any() and (trace['sub'][1:]==4).all() and (trace['it'][1:]==4).all()
        stream=view(dst/'room',uid,'move',n,nb)[:count]
        x=stream[:,:nb]
        guide=stream[:,nb:]
        display=points(main/(uid+'.bin'),n,count)
        raw=points(main/(uid+'.solver'),n,count)
        pin=np.fromfile(dst/'room'/uid/'support.bin','u1',n,offset=16).astype(bool)
        np.testing.assert_array_equal(raw[:,pin],guide[:,pin])
        np.testing.assert_array_equal(display[:,outer:],guide[:,outer:])
        submitted=np.memmap(dst/'display.bin','<f4','r',offset=stream.offset,shape=stream.shape)
        for a,b,c in zip(submitted,x,display):
            assert np.array_equal(a[:nb],b) and np.array_equal(a[nb:],c)
        hits=contacts(prior/'measure.so',rig['faces'],g['f'],empty,t['f'] if top else empty,
                      outer,0,x,[raw,display])
        _,work,limit=arrays(uid[:3],rows,g)
        stress=np.array([strain(g,y[:outer].astype(float)*1000) for y in display])
        extra=np.maximum(stress-limit,0)
        over=(extra>0).any(axis=(1,2))
        local=np.isfinite(limit)
        data=[]
        for i in range(count):
            for j,label in enumerate(['solver','display']):
                data.append(dict(tick=i,frame=i-SETTLE,stage=label,**dict(zip(KEYS,hits[i,j])),
                                 exceeds_limit=int(over[i]) if j else '',peak_over_pct=extra[i].max()*100 if j else ''))
        save(dst/'measurements.csv',data)
        def frames(j,k):
            return int(np.count_nonzero(hits[frame,j,KEYS.index(k)]))
        stats.append(dict(case=uid,request=idx,steps=count,frames=count-SETTLE,
            mass_g=round(1000*trace[-1]['mass_kg'],4),skin_change_mm=round(maxdist(x,ref[:,:nb]),5),
            top_change_mm=round(maxdist(guide[:,outer:],ref[:,nb+outer:]),5) if top else '',
            cloth_change_mm=round(maxdist(display[:,:outer],saved[:,:outer]),4),
            solver_skin=frames(0,'body_outer'),solver_self=frames(0,'outer_self'),solver_layers=frames(0,'outer_top'),
            skin=frames(1,'body_outer'),self=frames(1,'outer_self'),layers=frames(1,'outer_top'),
            inner_skin=frames(1,'body_top'),inner_self=frames(1,'top_self'),
            frame58_self_pairs=int(hits[SETTLE+58,1,KEYS.index('outer_self')]),
            over_limit=int(over[frame].sum()) if local.any() else '',peak_over_pct=round(extra[frame].max()*100,3) if local.any() else '',
            gpu_p50_ms=round(float(np.median(trace['gpu_ms'])),3)))
        print(uid,idx,stats[-1],flush=True)
        if idx=='3':
            target=stream,display
        elif idx=='6':
            assert maxdist(target[0],stream)==0.
            delta=maxdist(target[1],display)
    assert keys[0]==keys[1]==keys[6]!=keys[2]==keys[4]==keys[5] and keys[3]!=keys[2]
    def picture(name):
        return np.array(Image.open(root/(name+'.png')).convert('RGB'))[:,400:].astype('i')
    a=picture('initial')
    b=picture('recolor')
    rgb=np.count_nonzero(np.abs(a-b).max(2)>10)
    assert rgb>0
    return records,stats,dict(case=uid,cold_display_delta_mm=round(delta,5),recolor_pixels=int(rgb),
        over_limit_frames_changed=stats[1]['over_limit'],over_limit_frames_cold=stats[-1]['over_limit'])

if __name__=='__main__':
    for name in sys.argv[1:]:
        root=Path(name).resolve()
        records,stats,cold=measure(root,root.name)
        for kind,data in [('requests',records),('contacts',stats),('repeat',[cold])]:
            save(root/(kind+'.csv'),data)
