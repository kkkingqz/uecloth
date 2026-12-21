"""Measure V06.2 surface differences in mm; V01 continuous correction is a reference, not truth."""
import ctypes as ct
from concurrent.futures import ProcessPoolExecutor
from poses import (sys, Path, np, Rotation, JOINTS, KEYS, N, COUNT, SWEEP, TWIST,
                   load, bank, expanded, read_tracks, column, table)

METHODS=('raw','direct','angle','linear','rbf','driver','asset','driver_asset','driver12','asset12')


def length(v):
    return np.sqrt(np.einsum('...i,...i->...',v,v))


def geometry(m,h,p,skin,parents,term,keys,rot,weights,samples):
    ids,a,b,t,mix=term
    xyz=p[ids]
    patch=skin[ids]
    below=np.zeros(len(parents),bool)
    for j,parent in enumerate(parents):
        below[j]=j==b or (parent>=0 and below[parent])
    # Closed-form V01 correction on an isolated hinge. A vertex's lower-chain
    # LBS mass is replaced by the anatomical blend at that vertex.
    frac=patch[:,3::4]@below.astype(float)
    factor=(mix*(t-frac))[:,None]*(xyz-h[b])*10
    shapes=factor@(keys-np.eye(3)).transpose(0,2,1)
    vectors=Rotation.from_matrix(rot).as_rotvec()
    theta=length(vectors)
    axis=Rotation.from_matrix(keys[1]).as_rotvec()
    hinge=Rotation.from_rotvec(theta[:,None]*axis/length(axis)).as_matrix()
    # Real reference uses all bone weights, adjacent joints and the V01.4
    # straight-joint branch; isolated probes use a full off-axis rotation.
    target=np.empty((COUNT,len(ids),3))
    target[N:]=factor@(rot[N:]-np.eye(3)).transpose(0,2,1)
    for i in range(0,N,128):
        x=m[i:i+128]
        sm=(patch@x.transpose(1,3,0,2).reshape(x.shape[1]*4,-1)).reshape(len(ids),len(x),3).transpose(1,0,2)
        hi=xyz@x[:,a,:,:3].transpose(0,2,1)+x[:,a,None,:,3]
        lo=xyz@x[:,b,:,:3].transpose(0,2,1)+x[:,b,None,:,3]
        delta=(hi+(lo-hi)*t[:,None]-sm)*mix[:,None]*10
        delta[np.max(abs(x[:,a]-x[:,b]),axis=(1,2))<=1.e-6]=0
        target[i:i+len(x)]=delta@x[:,a,:,:3]
    stats=np.zeros((COUNT,len(METHODS),4))
    snapshots=np.zeros((len(samples),len(METHODS),len(ids),3))
    for k,method in enumerate(METHODS):
        if method=='raw':
            prediction=np.zeros_like(target)
        elif method=='direct':
            prediction=target
        elif method=='angle':
            prediction=factor@(hinge-np.eye(3)).transpose(0,2,1)
        else:
            prediction=(weights[:,k-3]@shapes.reshape(len(keys),-1)).reshape(target.shape)
        error=length(target-prediction)
        stats[:,k,0]=np.mean(error**2,axis=1)
        stats[:,k,1]=error.max(1)
        stats[:,k,2]=length(prediction).max(1)
        # Frame-to-frame change in the local correction only, excluding root travel.
        stats[1:,k,3]=length(np.diff(prediction,axis=0)).max(1)
        snapshots[:,k]=prediction[samples]@m[samples,a,:,:3].transpose(0,2,1)
    return stats,snapshots,np.degrees(theta)


def samples_for(tracks):
    keys=[]
    for name in ('walk','wide_step','elbow','leg_out','squat','sit','travel'):
        frames={'walk':[30,75,105], 'travel':[36,60,90,120,150]}.get(name,[30,45,60,90])
        for i in frames:
            keys.append((name,i,tracks[name].start+i))
    return keys


def audit(out,body,m,skin,faces,poses,selected):
    affected=np.isin(faces,np.concatenate([v for v,_ in poses])).any(axis=1).astype('i')
    fn=ct.CDLL(str(out/'self.so')).inspect
    fn.restype=None
    fn.argtypes=[ct.c_int,ct.c_int,ct.c_void_p,ct.c_void_p,ct.c_int,ct.c_void_p,ct.c_void_p]
    for k,(name,i,index) in enumerate(selected):
        base=skin@column(m[index])*10
        p=np.tile(base[None],(len(METHODS),1,1))
        for ids,poses_by_method in poses:
            p[:,ids]+=poses_by_method[k]
        hits=np.zeros((len(METHODS),4),'i')
        assert p.flags.c_contiguous and np.isfinite(p).all()
        fn(len(base),len(faces),faces.ctypes.data,affected.ctypes.data,len(p),p.ctypes.data,hits.ctypes.data)
        for method,(total,raw,ref,local) in zip(METHODS,hits):
            yield dict(body=body,clip=name,k=i,method=method,pairs=total,local_pairs=local,added_vs_raw=raw,
                       added_vs_direct=ref if method!='raw' else '')


def body_run(args):
    src,out,folder,body,index=args
    m,h,skin,p,parents,terms=load(src,body)
    faces=np.fromfile(src/'input/input.bin','<i4',137100*3,offset=len(parents)*4).reshape(-1,3)
    tracks=read_tracks(src)
    selected=samples_for(tracks)
    samples=[r[2] for r in selected]
    weights=np.fromfile(out/'check/weights.bin','<f4').reshape(-1,4,COUNT,5,4)[index].astype(float)
    wide=np.fromfile(out/'wide/weights.bin','<f4').reshape(-1,4,COUNT,5,12)[index].astype(float)
    assert np.isfinite(weights).all() and np.isfinite(wide).all()
    np.testing.assert_array_equal(wide[:,:,1],wide[:,:,2])
    entries=[]
    records=[]
    snapshots=[]
    for j,joint in enumerate(JOINTS):
        keys,rot=bank(m,h,terms,j,tracks)
        w=weights[j]
        all_weights=np.concatenate([np.pad(w,((0,0),(0,0),(0,8))),wide[j][:,[2,4]]],axis=1)
        wide_keys=expanded(keys,h,terms[j][2])
        stats,poses,angles=geometry(m,h,p,skin,parents,terms[j],wide_keys,rot,all_weights,samples)
        ids=terms[j][0]
        snapshots.append((ids,poses))
        np.savez_compressed(folder/(body+'_'+joint+'.npz'),stats=stats,angle=angles,ids=ids)
        entries.append(dict(body=body,joint=joint,vertices=len(ids),
                            driver_rbf_max=abs(w[:,1]-w[:,2]).max(),
                            asset_linear_max=abs(w[:,0]-w[:,3]).max(),
                            asset_driver_max=abs(w[:,2]-w[:,4]).max(),
                            driver12_rbf_max=abs(wide[j,:,1]-wide[j,:,2]).max(),
                            asset12_driver_max=abs(wide[j,:,2]-wide[j,:,4]).max(),
                            sum12_error=abs(wide[j].sum(-1)-1).max(),
                            sum_error=abs(w.sum(-1)-1).max(),
                            key_error=abs(w[N+np.arange(4)*6]-np.eye(4)[:,None]).max()))
        for clip,sl in tracks.items():
            assert np.max(angles[sl])<=180
            ids_k=np.arange(sl.start,sl.stop)
            for k,method in enumerate(METHODS):
                r=stats[ids_k,k]
                records.append(dict(body=body,joint=joint,clip=clip,method=method,
                    frames=len(r),vertices=len(ids),angle_deg=angles[sl].max(),
                    rms_mm=np.sqrt(r[:,0].mean()),worst_mm=r[:,1].max(),
                    worst_k=int(np.argmax(r[:,1])),offset_mm=r[:,2].max(),
                    step_mm=r[1:,3].max()))
    print('surface',body,flush=True)
    contacts=list(audit(out,body,m,skin,faces,snapshots,selected))
    print('contact',body,flush=True)
    return entries,records,contacts


def rounded(r):
    return {k:round(float(v),8) if isinstance(v,(float,np.floating)) else v for k,v in r.items()}


def summarize(folder,bodies,tracks):
    rows=[]
    regions={'motion':np.arange(N),'keys':N+np.arange(4)*6,
             'between':N+np.flatnonzero((SWEEP%30!=0)&(SWEEP<90)),
             'beyond':N+np.flatnonzero(SWEEP>90),'twist':np.arange(N+len(SWEEP),COUNT)}
    for body in bodies:
        for joint in JOINTS:
            with np.load(folder/(body+'_'+joint+'.npz')) as z:
                r=z['stats']
                n=len(z['ids'])
                deg=z['angle']
            for part,frames in regions.items():
                for k,name in enumerate(METHODS):
                    data=r[frames,k]
                    i=frames[np.argmax(data[:,1])]
                    if i<N:
                        key=next(c for c,s in tracks.items() if s.start<=i<s.stop)
                        ident=f'{key}/{i-tracks[key].start}'
                    elif i<N+len(SWEEP):
                        ident=f'{SWEEP[i-N]:g}'
                    else:
                        x=i-N-len(SWEEP)
                        ident=f'{TWIST[x%len(TWIST)]:g}/{-20 if x<len(TWIST) else 20:+d}'
                    rows.append(dict(body=body,joint=joint,region=part,method=name,count=n*len(data),
                                     mse=data[:,0].mean(),worst_mm=data[:,1].max(),
                                     example=ident,angle_deg=deg[i]))
    for part in regions:
        for name in METHODS:
            group=[r for r in rows if r['region']==part and r['method']==name]
            worst=max(group,key=lambda r:r['worst_mm'])
            rms=np.sqrt(np.average([r['mse'] for r in group],weights=[r['count'] for r in group]))
            yield dict(region=part,method=name,rms_mm=rms,worst_mm=worst['worst_mm'],
                       body=worst['body'],joint=worst['joint'],example=worst['example'],angle_deg=worst['angle_deg'])


if __name__=='__main__':
    src,out,folder=map(Path,sys.argv[1:])
    folder.mkdir()
    names=(src/'input/profiles.txt').read_text().splitlines()
    with ProcessPoolExecutor(3) as pool:
        results=list(pool.map(body_run,[(src,out,folder,b,i) for i,b in enumerate(names)]))
    for key,groups in zip(('weights','motions','contacts'),zip(*results)):
        table(folder/(key+'.csv'),[rounded(r) for group in groups for r in group])
    table(folder/'summary.csv',[rounded(r) for r in summarize(folder,names,read_tracks(src))])
