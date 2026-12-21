"""Compare the actual UE submissions against immutable clips and independent contacts."""
import sys
import re
import json
import zlib
from pathlib import Path
import numpy as np
from PIL import Image
from wardrobe import sha
from library import dimensions, SETTLE, prior, patterns, item, rigs, parse, arrays, groups, view
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from FabricEditor.audit import save, points, maxdist
from inspect_outfit import contacts, KEYS, strain

def clip(path,uid):
    nb,n,count=dimensions(uid)
    return np.memmap(path,'<f4','r',offset=path.stat().st_size-count*(nb+n)*12,shape=(count,nb+n,3))

def measure(folder,uid,rows):
    nb,n,count=dimensions(uid)
    main=folder/'main'
    trace=np.genfromtxt(main/(uid+'.csv'),delimiter=',',names=True)
    assert len(trace)==count and np.array_equal(trace['step'],np.arange(count))
    assert trace['restart'].sum()==trace[0]['restart']==1
    assert trace['pin_mm'].max()==trace['proxy_mm'].max()==0
    assert (trace['gpu_ms']>0).any() and (trace['sub'][1:]==4).all() and (trace['it'][1:]==4).all()
    raw=points(main/(uid+'.solver'),n,count)
    shown=points(main/(uid+'.bin'),n,count)
    data=clip(folder/'display.bin',uid)
    np.testing.assert_array_equal(data[:,nb:],shown)
    g,_=item(patterns,uid[:3])
    t,_=item(patterns,'W09')
    empty=np.empty((0,3),'i')
    outer=len(g['mass'])
    hits=contacts(prior/'measure.so',np.load(rigs/uid[4]/'rig.npz')['faces'],g['f'],empty,
                  t['f'] if uid.endswith('_top') else empty,outer,0,data[:,:nb],[raw,shown])
    _,_,limit=arrays(uid[:3],rows,g)
    frames=[]
    for i in range(count):
        for j,stage in enumerate(('solver','display')):
            frames.append(dict(frame=i-SETTLE,stage=stage,**dict(zip(KEYS,hits[i,j]))))
    save(folder/'session_contacts.csv',frames)
    def count_hits(j,key):
        return int(np.count_nonzero(hits[SETTLE:,j,KEYS.index(key)]))
    stats=dict(frames=count-SETTLE,steps=count,pin_mm=trace['pin_mm'].max(),proxy_mm=trace['proxy_mm'].max(),
        chaos_p50_ms=round(float(np.median(trace['chaos_ms'][SETTLE:])),3),
        gpu_p50_ms=round(float(np.median(trace['gpu_ms'][SETTLE:])),3))
    # The source W44 track has padding after the 132 physical frames.
    reference=view(prior/groups[uid]/"room",uid,"move",n,nb)[:count]
    stats.update(skin_peak_mm=round(maxdist(reference[SETTLE:,:nb],data[SETTLE:,:nb]),5),
                 correction_peak_mm=round(maxdist(raw[SETTLE:,:outer],shown[SETTLE:,:outer]),5))
    for j,stage in enumerate(('solver','display')):
        for key in ('body_outer','outer_self','outer_top','body_top','top_self'):
            stats[stage+'_'+key]=count_hits(j,key)
    stats.update(over_frames='',over_pct='')
    if np.isfinite(limit).any():
        excess=np.array([max(0.,float((strain(g,q[:outer].astype(float)*1000.)-limit).max())) for q in shown[SETTLE:]])
        stats.update(over_frames=int(np.count_nonzero(excess)),over_pct=round(float(excess.max()*100.),4))
    return stats

def audit(root):
    refs={}
    pictures={}
    records=[]
    stats=[]
    actions=[]
    catalogue=json.loads((root/'catalog/catalog.json').read_text())
    assert len(catalogue)==24
    def source(uid):
        return root/'catalog'/uid/'room'/uid/'sf7.bin'
    for mode in ('matrix','save','reenter','recover'):
        home=root/'damaged' if mode=='recover' else root
        if mode=='recover' and not home.exists():
            continue
        run,=(home/'runs').glob('*_Wardrobe_'+mode)
        log=(run/'run.log').read_text()
        assert 'hardware=1 timestamps=1' in log and 'V94_COMPLETE' in log
        assert not re.search('Error:|V94_FIT_FAILED|Fatal error',log)
        assert ('V95_RESUME_INVALID' in log)==(mode=='recover')
        for p in (run/'session').glob('*.png'):
            pixels=np.asarray(Image.open(p).convert('RGB'))
            assert pixels.shape==(960,1440,3)
            pictures[p.stem]=pixels[:,400:]
        active=None
        for line in log.splitlines():
            result=re.search(r'V94_RESULT (\d+) (\w+) ([\d.]+) (.+)',line)
            if result:
                idx,action,seconds,path=result.groups()
                job=run/'session'/idx
                text=(job/'request').read_text()
                header,params=text.split('\n',1)
                uid,op,wanted=header.split('|')
                fields=parse(uid,params)
                version=(job/'version').read_text()
                key=(job/'key').read_text()
                file=Path(path)/('sf7.bin' if action=='source' else 'display.bin')
                assert sha(file)==version and (not wanted or wanted==version)
                if action=='hit':
                    assert file==home/'cache'/key/version/'display.bin'
                active=clip(file,uid)
                actions.append(dict(run=mode,request=idx,uid=uid,op=op,response=action,seconds=seconds,key=key,sha256=version))
                if action=='done':
                    print(mode,idx,uid,flush=True)
                    stats.append(dict(run=mode,request=idx,uid=uid,**measure(Path(path),uid,fields)))
            elif 'V95_VIEW ' in line:
                label,name,num,code,body,cloth,panels,sections=line.split('V95_VIEW ')[1].split()
                assert name==uid and code==version and int(sections)==int(panels)+1
                assert int(panels)==len(fields) and int(num)>=0
                nb=dimensions(name)[0]
                x=active[SETTLE+int(num)]
                assert [body,cloth]==[f'{zlib.crc32(part):08x}' for part in (x[:nb],x[nb:])]
                if label not in ('hit','source','done'):
                    refs[label]=(name,num,version,body,cloth)
                    records.append(dict(run=mode,label=label,uid=name,frame=num,body_crc=body,cloth_crc=cloth,sections=sections,sha256=version))
    for uid in catalogue:
        assert refs[uid][:2]==(uid,'58') and uid in pictures and pictures[uid].any()
    for label in ('returned','loaded','resumed','restored','final'):
        assert refs[label]==refs['tuned']
    assert refs['relayer']==refs['belt'] and refs['restarted'][1]=='0'
    assert refs['added']==refs['W21_B_top'] and refs['bare']==refs['W21_B_skin'] and refs['single']==refs['W21_B_inner']
    assert refs['removed'][3]==refs['base'][3] and refs['removed'][4]!=refs['base'][4]
    if 'fallback' in refs:
        assert refs['fallback']==refs['rejected']==refs['cancelled']
    stored=(root/'outfit.txt').read_text()
    assert 'W21_front|2EA29DFF|rib|480|30|24|0.277|315|' in stored
    assert stored==(root/'last.txt').read_text()
    if (root/'save.txt').exists():
        assert stored==(root/'save.txt').read_text()==(root/'reenter.txt').read_text()
    assert len(stats)==5
    tuned,cold=[a for a in actions if a['uid']=='W21_B_top' and a['response']=='done']
    assert tuned['key']==cold['key'] and cold['op']=='restart'
    uid=tuned['uid']
    nb=dimensions(uid)[0]
    a,b=[clip(root/'cache'/v['key']/v['sha256']/'display.bin',uid)[SETTLE:] for v in (tuned,cold)]
    outer=len(item(patterns,'W21')[0]['mass'])
    np.testing.assert_array_equal(a[:,:nb],b[:,:nb])
    np.testing.assert_array_equal(a[:,nb+outer:],b[:,nb+outer:])
    d=np.linalg.norm((a[:,nb:nb+outer]-b[:,nb:nb+outer])*1000.,axis=-1)
    delta=dict(peak_mm=float(d.max()),rms_mm=float(np.sqrt(np.mean(d**2))),peak58_mm=float(d[58].max()),
               frame=int(d.max(axis=1).argmax()))
    pix={p:int(np.any(pictures[p]!=pictures['saved'],axis=2).sum()) for p in ['loaded','resumed','restored','cold']}
    release=[]
    for pair in sorted({k[:5] for k in catalogue}):
        nb=dimensions(pair+'_skin')[0]
        skin,inner,base,top=[clip(source(pair+'_'+s),pair+'_'+s)[SETTLE:,:nb] for s in ('skin','inner','base','top')]
        release.append(dict(pair=pair,frames=len(skin),inner_bare_mm=maxdist(inner,skin),
            both_outer_mm=maxdist(top,base),both_inner_mm=maxdist(top,inner),outer_bare_mm=maxdist(base,skin)))
    for name,rows in [('views',records),('requests',actions),('solves',stats),('release',release)]:
        save(root/(name+'.csv'),rows)
    result=dict(steps=sum(s['steps'] for s in stats),visible=sum(s['frames'] for s in stats),
                cold=delta,pixels_changed=pix)
    (root/'comparison.json').write_text(json.dumps(result,indent=2)+'\n')
    print(result)
if __name__=='__main__':
    audit(Path(sys.argv[1]).resolve())
