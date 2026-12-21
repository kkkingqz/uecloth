"""Summaries use the V09 measures and keep both sources of failures separate."""
import json
from pathlib import Path
import sys
import numpy as np
from combined import profiles
from reserve_clip import spec
from package_io import Package, sha
from costs import read, save, values
from results import stage_stats, returns, ROUTE
from inputs import strain

CLIP=[('initial',36,55),('left',55,90),('right',90,110),('reverse',110,145),
      ('both',145,174),('lower',174,217),('stop',217,247)]
STAGES=('guide','solver','mix','display')


def cache_for(root,b):
    if b in ('B','S','T'):
        return Path('Artifacts/wardrobe104')/b/'fit/package'
    return root/(root/(b+'.trial')).read_text().strip()/b/'fit/package'


def metrics(records):
    def numbers(field):
        return values(records,field)
    touch=numbers('body_outer')+numbers('body_top')
    fold=numbers('outer_self')+numbers('top_self')
    layers=numbers('outer_top')
    fail=(touch+fold+layers+numbers('reversed_outer')+numbers('added')+numbers('reserve')>0)|(numbers('limit')>1)
    return dict(n=len(records),body_frames=(touch>0).sum(),self_frames=(fold>0).sum(),
                layer_frames=(layers>0).sum(),over=(numbers('limit')>1).sum(),peak=numbers('limit').max(),
                added=(numbers('added')>0).sum(),core=(numbers('reserve')>0).sum(),all_clear=(~fail).sum())


def cloth_area(p,folder,uid):
    # Compute the affected area separately for each layer in pattern space.
    _,layers,_=p.open(uid)
    cloth=np.load(folder/'shown.npy',mmap_mode='r')
    fields=[]
    index=0
    for code,(g,v) in zip(uid.split('_')[::-1],layers[::-1],strict=True):
        size=len(g['mass'])
        xyz=cloth[36:,index:index+size]
        ratio=np.array([(strain(g,f.astype(float)*1000)/g['hard_ratio']).max(1) for f in xyz])
        a=g['area_mm2']
        area=100*((ratio>1)@a)/a.sum()
        tick,face=np.unravel_index(ratio.argmax(),ratio.shape)
        panel=g['panel'][g['face_uv'][face,0]]
        fields.append(dict(body=p.body,uid=uid,code=code,n=len(area),over=(area>0).sum(),
                       median_pct=np.median(area),max_pct=area.max(),peak=ratio.max(),
                       tick=tick+36,face=face,panel=panel))
        index+=size
    assert index==cloth.shape[1]
    return fields


def collect(root,route,bodies):
    dest=root/route
    phases=ROUTE if route=='known' else CLIP
    count=phases[-1][2]
    groups={key:[] for key in ('quality','segments','return','resource','area','capture','history')}
    for b in bodies:
        cache=cache_for(root,b)
        p=Package(cache)
        folder=dest/b/'live'
        assert (dest/b/'audit.log').read_text().count('verified ')==2*len(p.sets)
        used=json.loads((folder/'reads.json').read_text())
        assert {Path(v).stem for v in used if v.endswith('.npz')}==set(p.files)
        for path in [*sorted(cache.iterdir()),folder/'main/motion'/(b+'.bin'),folder/'joined.npy',folder/'reads.json']:
            groups['resource'].append(dict(body=b,file=path.name,bytes=path.stat().st_size,sha256=sha(path)))
        if route=='known':
            np.testing.assert_array_equal(np.load(folder/'joined.npy'),np.load(profiles/b/'live/joined.npy'))
        else:
            meta=json.loads((folder/'compile.json').read_text())
            assert meta['common']==0 and meta['frames']==count-36
            groups['resource'].append(dict(body=b,file='clip1.json',bytes=spec.stat().st_size,sha256=meta['sha256']))
        for uid in p.sets:
            d=folder/(uid+'_fast0')
            geo=read(d/'geometry.csv')
            assert len(geo)==4*count
            show=[r for r in geo if r['stage']=='display']
            for stage in STAGES:
                row=stage_stats(b,uid,stage,geo,phases)
                groups['quality'].append(row)
                if stage=='display':
                    assert row['all_clear']==metrics(show[36:])['all_clear']
            for name,i,j in [('warmup',0,36),*phases]:
                groups['segments'].append(dict(body=b,uid=uid,phase=name,start=i,end=j-1,**metrics(show[i:j])))
            groups['return'].append(returns(folder,b,uid+'_fast1',uid))
            groups['area'].extend(cloth_area(p,d,uid))
            ue=read(folder/'main'/(uid+'_fast0.csv'))
            wr=read(d/'timing.csv')
            active=slice(phases[1][1] if route!='known' else 36,phases[-1][1])
            groups['capture'].append(dict(body=b,uid=uid,steps=count,
                  compile_ms='' if route=='known' else meta['build_ms'],equip_ms=wr[0]['equip_ms'],
                  recorded_s=values(ue,'interval_ms').sum()/1000,
                  gpu_ms=np.median(values(ue,'gpu_ms')[active]),chaos_ms=np.median(values(ue,'chaos_ms')[active]),
                  cuda_guide_ms=np.median(values(wr,'guide_gpu_ms')[active]),source_sha=sha(d/'source.bin'),
                  geometry_sha=sha(d/'geometry.csv')))
            if route!='known':
                # Exact same bones when neutral before and after motion.
                transforms=np.load(folder/'joined.npy')
                for i in (216,246):
                    np.testing.assert_array_equal(transforms[54],transforms[i])
                    rec=dict(body=b,uid=uid,tick=i)
                    for name in ('skin','guide','shown'):
                        a=np.load(d/(name+'.npy'),mmap_mode='r')
                        dist=np.linalg.norm(a[i].astype(float)-a[54],axis=1)*1000
                        rec[name+'_max_mm']=dist.max()
                        rec[name+'_p95_mm']=np.percentile(dist,95)
                    groups['history'].append(rec)
    for name,rows in groups.items():
        if rows:
            save(dest/(name+'.csv'),rows)


if __name__=='__main__':
    collect(Path(sys.argv[1]),sys.argv[2],sys.argv[3:])
