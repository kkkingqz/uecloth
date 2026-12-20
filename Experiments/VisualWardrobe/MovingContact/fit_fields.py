"""V04 handoff. Sparse spatial snapshots, no animation timeline or garment IDs."""
from slide import Sample, body_inputs, Path, DEPTH, save, np, dot, length, sys
from measure import Measure


def snapshot(path,offset,depth):
    """Exact record in material coordinates. Never silently choose the nearest."""
    with np.load(path,allow_pickle=False) as a:
        found=np.flatnonzero((a['offset_mm']==offset)&(a['request_mm']==depth))
        if len(found)!=1:
            raise KeyError((path,offset,depth))
        i=found[0]
        lo,hi=a['starts'][i:i+2]
        return {k:a[k][lo:hi] for k in ('ids','axis','load','room_mm','return_field',
                                        'carry_vector','delta_mm','unmet_mm')}


def export(dest,previous,body,x,f,ins,room,m):
    info=[]
    for zone in m.rest:
        filename=body+'_'+zone+'.npz'
        records=[]
        states=[]
        payload=[]
        levels=[2,5,15,30] if zone=='cuff' else [5,15,30]
        with np.load(previous/filename) as old:
            for center in (range(0,41,4) if zone in DEPTH else [0]):
                p=Sample(x,f,room,m,zone,center)
                if not center:
                    for key in ('load','outlets','direction','core'):
                        np.testing.assert_allclose(getattr(m.rest[zone],key),getattr(p.area,key),atol=1.e-10)
                audit=Measure(x,f,p,None,'moving')
                for k,depth in enumerate(levels if not center else [DEPTH[zone]]):
                    d,accepted,gain=p.shape(depth,0)
                    stats,y=audit.row(depth,d,ins)
                    states.append(y)
                    difference=''
                    if not center:
                        assert old['levels_mm'][k]==depth
                        baseline=x.copy()
                        baseline[old['ids']]+=old['delta_mm'][k]
                        difference=length(y-baseline).max()
                    unmet=np.where(p.active,np.maximum(depth*p.w+dot(d,p.axis),0.),0.)
                    records.append(dict(body=body,zone=zone,file=filename,offset_mm=center,request_mm=depth,
                                        accepted_mm=accepted,return_mm=gain,vertices=len(p.ids),
                                        change_v33_mm=difference,**stats))
                    payload.append(dict(ids=p.ids,load=p.w,room_mm=p.limit,axis=p.axis,return_field=p.dual,
                                        carry_vector=p.carry[:,None]*p.travel,delta_mm=d,unmet_mm=unmet))
        for row,count in zip(records,ins.pairs(x,f,states),strict=True):
            row.update(new_self=count[2],reserve_pairs=count[3])
        data={k:np.concatenate([a[k] for a in payload]).astype('i' if k=='ids' else 'f') for k in payload[0]}
        path=dest/filename
        np.savez_compressed(path,**data,starts=np.cumsum([0]+[a['vertices'] for a in records]),
                            offset_mm=[a['offset_mm'] for a in records],request_mm=[a['request_mm'] for a in records])
        for row,y in zip(records,states,strict=True):
            field=snapshot(path,row['offset_mm'],row['request_mm'])
            restored=x.copy()
            restored[field['ids']]+=field['delta_mm']
            np.testing.assert_array_equal(y,restored)
            np.testing.assert_allclose(field['unmet_mm'].max(),row['worst_unmet_mm'],atol=1.e-5)
        info+=records
    return info


if __name__=='__main__':
    dest,previous,*args=map(Path,sys.argv[1:])
    info=[]
    for b in 'SBT':
        info+=export(dest,previous,b,*body_inputs(b,*args))
        print(b,flush=True)
    save(dest/'profiles.csv',info)
