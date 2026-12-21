"""Locate body intersections on the exact submitted faces, independently of gap signs."""
from measure_boundary import Track, MOTION, np, Path, sys, take, view, SETTLE, subset_hits, save
from summary_boundary import read, by


def partition(out,ax):
    metrics=out/'metrics'
    rows=[]
    for (item,events) in by(read(metrics/'events.csv'),'pair'):
        pair=item['pair']
        code,b=pair.split('_')
        m=Track(ax,code,b,MOTION[code]).m
        for k,a in by(events,'mode','preset'):
            mode,p=k['mode'],k['preset']
            second=mode in ('renew','fixed')
            mask='wide' if mode=='wide' else 'band'
            uid=pair+'_'+(mode+p if second else ('base' if mode=='wide' else mode))
            root=out/('second' if second else 'main')
            room=out/('second_room' if second else 'room')
            with np.load(out/'stage'/f'{pair}_{mask}.npz') as g:
                count=g['pin'][m.geo.t].sum(1)
            pinned=np.ascontiguousarray(m.geo.t[count==3])
            dynamic=np.ascontiguousarray(m.geo.t[count==0])
            data=view(room,uid,'move',len(m.guide),len(m.rest))
            _,shown=take(root,f'{pair}_{mode}_{p}_move',len(m.guide))
            for row in a:
                i=int(row['frame'])+SETTLE
                n=int(row['body_pairs'])
                seam=int(row['seam_body_pairs'])
                held=free=0
                if n:
                    x=data[i,:len(m.rest)].astype(float)*1000
                    y=shown[i].astype(float)*1000
                    held=subset_hits(m,pinned,x,y)
                    free=subset_hits(m,dynamic,x,y)
                assert held+seam+free==n
                rows.append(dict(**item,**k,frame=row['frame'],held=held,seam=seam,dynamic=free,total=n))
    assert len(rows)==288
    save(metrics/'partition.csv',rows)


if __name__=='__main__':
    partition(*map(Path,sys.argv[1:]))
