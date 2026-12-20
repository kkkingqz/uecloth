"""Compact transfer tables. All frame numbers refer to the original solve."""
from itertools import groupby
from statistics import median
from pathlib import Path
import csv, json, sys
import numpy as np
from measure import CONTACT, table, basis
from setup_case import matrix, here


def inputs():
    for b in 'BST':
        src=matrix/b
        yield basis/b/'basis.npz'
        for name in ('W44','W49','rig','surface'):
            yield src/(name+'.npz')
        for block in ('block0','block1'):
            path=src/block
            yield path/'clips.json'
            yield path/'targets.npz'
            for code in ('W44','W49'):
                for name in ('body','cloth'):
                    yield path/code/(name+'.npy')


def compare(root):
    pairs=[('RibBand_B_665','RibMotion_B_665','continuation'),
           ('Webbing_B_665','WebbingMotion_B_665','continuation'),
           ('Formed_B_665','Full_B_665','solver'),
           ('Belt_B_665','RibBand_B_665','waistband'),
           ('Belt_B_665','FrictionOff_B_665','friction'),
           ('Belt_B_665','Rigid_B_665','support'),
           ('Belt_B_665','Loose_B_755','takeup')]
    def start(name):
        with np.load(root/name/'motion/W49/trajectory.npz') as z:
            return z['x'][:121].copy(),len(z['mass'])
    for a,b,change in pairs:
        x,n=start(a)
        y,m=start(b)
        assert n==m and x.shape==y.shape
        diff=np.linalg.norm(x-y,axis=2)*1000
        yield dict(a=a,b=b,change=change,frames=len(x),identical=int(np.array_equal(x,y)),
                   max_skin_mm=round(float(diff[:,:n].max()),6),
                   max_cloth_mm=round(float(diff[:,n:].max()),6),
                   median_cloth_k120_mm=round(float(np.median(diff[-1,n:])),6))


def check_cases(root):
    for line in (here/'cases.txt').read_text().splitlines():
        name,b,code,mode,mm,flags=line.split()
        tags=flags.split(',')
        cfg=json.loads((root/name/'case.json').read_text())
        assert [cfg[k] for k in ['slug','body','code','mode','mm']]==[name,b,code,mode,float(mm)]
        assert cfg['friction']==('slip' not in tags) and cfg['rigid']==('rigid' in tags)
        assert (cfg['band']=='rib')==('rib' in tags) and (cfg['quality']=='full')==('full' in tags)
        assert len(cfg['clips'])==(5 if 'long' in tags else 3 if 'move' in tags else 0)
        path=root/name/'motion'/code
        solve=json.loads((path/'audit.json').read_text())['settings']['solve']
        assert [solve[k] for k in ('substeps','niter','collisionsiter')]==([3,45,6] if 'full' in tags else [2,30,4])
        assert all(solve[key]==(.3 if cfg['friction'] else 0.) for key in ('static_threshold','dynamic_scale'))


def summary(root):
    check_cases(root)
    table(root/"paired.csv",list(compare(root)))
    trials,clips,events=[],[],[]
    for source in sorted((root/'data').glob('*.npz')):
        path=source.with_suffix('.csv')
        slug=path.stem
        f=root/slug
        cfg=json.loads((f/'case.json').read_text())
        archive=cfg['mode']=='archive'
        with path.open() as stream:
            rows=list(csv.DictReader(stream))
        state=json.loads((f/'motion'/cfg['code']/'exit.json').read_text())
        assert state['exit']==0
        data=dict(case=slug,body=cfg['body'],garment=cfg['code'],mode=cfg['mode'],
                  requested_mm=cfg.get('mm',''),band=cfg.get('band',''),friction=cfg.get('friction',''),
                  rigid=cfg.get('rigid',''),quality=cfg.get('quality',''),frames=len(rows),exit=state['exit'],
                  new_wall_s='' if archive else round(state['elapsed_s'],2))
        def first(test):
            return next((int(x['k']) for x in rows if test(x)),'')
        data.update(first_below_hip=first(lambda x:float(x['hip_mm'])<0),
                    first_lost=first(lambda x:x['threaded'] and int(x['threaded'])<8),
                    first_strap_loop=first(lambda x:int(x['strap_loop'])))
        trials.append(data)
        for name,group in groupby(rows,lambda r:r['clip']):
            block=list(group)
            end=block[-1]
            def stat(key,fn):
                values=[float(x[key]) for x in block if x[key]]
                return round(fn(values),3) if values else ''
            def hit(*cols):
                return sum(any(int(x[k]) for k in cols) for x in block)
            item=dict(case=slug,clip=name,start=block[0]['k'],end=end['k'],frames=len(block),
                      min_waist_mm=stat('waist_mm',min),max_waist_mm=stat('waist_mm',max),
                      min_hip_mm=stat('hip_mm',min),min_threaded=stat('threaded',min),
                      median_belt_mm=stat('belt_mm',median),max_peak=stat('belt_peak',max),
                      max_slide_mm=stat('slide_mm',max),max_loop_ratio=stat('loop_stretch',max),
                      max_drift_mm=stat('skin_drift_mm',max),max_fold_mm=stat('fold_mm',max),
                      max_abs_lr_mm=stat('left_right_mm',lambda v:max(map(abs,v))),
                      median_near_pct=stat('near_pct',median),max_inward_mm=stat('inward_max_mm',max),
                      any_body_frames=hit(*CONTACT[:3]),any_cloth_frames=hit(*CONTACT[3:]))
            item.update({k+'_frames':hit(k) for k in CONTACT})
            clips.append(item)
            for x in block:
                if x is end or int(x['k']) in (34,46,62,90):
                    events.append({k:round(float(v),3) if v and k not in ('case','k','clip') else v
                                   for k,v in x.items()})
    for filename,rows in [('trials',trials),('clips',clips),('events',events)]:
        table(root/(filename+'.csv'),rows)
    print('cases',len(trials),'frames',sum(r['frames'] for r in trials),
          'new wall s',round(sum(r['new_wall_s'] or 0 for r in trials),2))


if __name__=='__main__':
    if sys.argv[1]=='inputs':
        for path in inputs():
            print(path.relative_to(Path.cwd()))
    else:
        summary(Path(sys.argv[1]))
