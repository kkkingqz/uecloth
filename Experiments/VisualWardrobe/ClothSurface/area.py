"""Check how much surface is lost when removing folds, independently of triangle hits."""
from tables import Path,np,sys,save,positions,SETTLE
from axial_room import item,patterns


def sample(g,x):
    a,b,c=(x[g['f'][:,j]] for j in range(3))
    area=.5*np.linalg.norm(np.cross(b-a,c-a),axis=1)
    ratio=area/g['area_mm2']
    return area.sum()/g['area_mm2'].sum(),np.percentile(ratio,5),ratio.min()


def report(out,h):
    rows=[]
    for key in read_comparisons(out):
        pair,mode,preset=key
        g,_=item(patterns,pair[:3])
        folder=out if pair[-1]=='T' else h
        filename=folder/('main' if mode=='band' else 'second')/('_'.join(key)+'_move.bin')
        raw=np.fromfile(filename,'<f4').reshape(-1,len(g['mass']),3)[SETTLE:].astype(float)*1000.
        for i,p in enumerate(raw):
            q=positions(out,key+('move',i),len(p))
            before,old5,_=sample(g,p)
            after,new5,low=sample(g,q)
            rows.append(dict(pair=pair,mode=mode,preset=preset,frame=i,
                             initial_ratio=before,final_ratio=after,initial_p05=old5,
                             final_p05=new5,final_min=low,change_pct=100*(after/before-1)))
    assert len(rows)==2770
    save(out/'metrics/area.csv',rows)
    summary=[]
    for key in read_comparisons(out):
        a=[v for v in rows if (v['pair'],v['mode'],v['preset'])==key]
        worst=min(a,key=lambda v:v['change_pct'])
        summary.append(dict(pair=key[0],mode=key[1],preset=key[2],frames=len(a),
                       worst_frame=worst['frame'],min_change_pct=worst['change_pct'],
                       min_area_ratio=min(v['final_ratio'] for v in a),
                       initial_low5=min(v['initial_p05'] for v in a),
                       final_low5=min(v['final_p05'] for v in a),
                       final_min=min(v['final_min'] for v in a)))
    save(out/'metrics/area-summary.csv',summary)


def read_comparisons(out):
    import csv
    with (out/'metrics/comparison.csv').open() as f:
        for row in csv.DictReader(f):
            yield (row['pair'],row['mode'],row['preset'])


if __name__=='__main__':
    report(*map(Path,sys.argv[1:]))
