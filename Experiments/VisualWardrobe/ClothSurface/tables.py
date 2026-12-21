"""Compare all movement frames and subtract the paired, same-age rest at each event."""
from evaluate import Path,sys,np,save,EVENTS,SETTLE
import csv


def read(filename):
    with filename.open() as f:
        for row in csv.DictReader(f):
            k=tuple(row[c] for c in ('pair','mode','preset','clip'))+(int(row['frame']),)
            yield k,row


def positions(out,k,n):
    a=np.load(out/'final'/('_'.join(map(str,k))+'.npy'))
    assert a.shape==(n,3) and np.isfinite(a).all()
    return a.astype(float)*1000.


def main(out,h):
    m=out/'metrics'
    cases={k:v for name in ('primary','third','feedback') for k,v in read(m/(name+'.csv'))}
    new=dict(read(m/'finished.csv'))
    assert len(new)==2950 and cases.keys()==new.keys()
    log=(out/'main/run.log').read_text()
    assert 'hardware=1 timestamps=1 solver=CPU' in log and 'V07_COMPLETE 8' in log
    summary=[]
    events=[]
    for key in sorted({k[:3] for k in new}):
        pair,mode,preset=key
        code=pair[:3]
        ids=EVENTS[code]
        moving=[key+('move',j) for j in range(ids[-1]+1)]
        still=[key+('rest',j) for j in ids]
        n=len(np.load(out/'final'/('_'.join(key)+'_move_0.npy')))
        folder=out if pair.endswith('_T') else h
        file=folder/('main' if mode=='band' else 'second')/('_'.join(key)+'_move.bin')
        y=np.fromfile(file,'<f4').reshape(-1,n,3)[SETTLE:].astype(float)*1000.
        z=np.stack([positions(out,k,n) for k in moving])
        assert y.shape==z.shape
        row=dict(pair=pair,mode=mode,preset=preset,frames=len(moving),still=len(still))
        for v,keyname in ((cases,'initial_body'),(cases,'initial_self'),(cases,'body'),(cases,'self'),
                          (new,'before_repair'),(new,'body'),(new,'self')):
            vals=[int(v[k][keyname]) for k in moving]
            tag='first_'+keyname if v is cases and not keyname.startswith('initial') else keyname
            row[tag]=sum(vals)
            row[tag+'_frames']=np.count_nonzero(vals)
        for tag in ('body','self'):
            row['rest_'+tag]=sum(int(new[k][tag]) for k in still)
        for tag in ('stretch','over_pct','max_mm','pin_mm','mean_mm','lift_mm'):
            row[tag]=max(float(new[k][tag]) for k in moving+still)
        row['initial_stretch']=max(float(cases[k]['source_stretch']) for k in moving)
        for name,q in [('source',y),('final',z),('correction',z-y)]:
            d=np.diff(q,axis=0)
            for tag,v in [('step',d),('second_diff',np.diff(d,axis=0))]:
                per_frame=np.percentile(np.linalg.norm(v,axis=2),95,axis=1)
                row[name+'_'+tag+'95_mm']=per_frame.max()
                row[name+'_'+tag+'_frame']=per_frame.argmax()+1
        summary.append(row)
        for i in ids:
            k=moving[i]
            ref=key+('rest',i)
            e=dict(pair=pair,mode=mode,preset=preset,frame=i)
            for src,tag,prefix in [(cases,'before','raw_'),(new,'after','')]:
                for side in ('front','back'):
                    e[tag+'_'+side+'_mm']=float(src[k][prefix+side])-float(src[ref][prefix+side])
            for tag in ('initial_body','initial_self','raw_near_pct'):
                e[tag]=cases[k][tag]
            for tag in ('body','self','stretch','mean_mm','max_mm','min_gap_mm','near_pct'):
                e[tag]=new[k][tag]
            events.append(e)
    assert len(summary)==20 and sum(k['frames'] for k in summary)==2770
    save(m/'comparison.csv',summary)
    save(m/'events.csv',events)


if __name__=='__main__':
    main(*map(Path,sys.argv[1:]))
