"""Compare every frame independently of the UE playback. V02.1 and V02.2 use different controls."""
from pathlib import Path
import sys
import numpy as np
from scipy.sparse import csr_matrix
from reconstruct import METHODS

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'TissueMotion'))
from observations import Recording, save, masks, norm

NAMES=['sf7','skeleton']+METHODS


def intervals(body,clip):
    if clip=='roll':
        return dict(bend=(40,69),kneel=(109,158),prone=(201,248),left=(291,328),
                    supine=(371,408),right=(451,488),hold=(489,530))
    if body=='S':
        return dict(squat=(157,195),repeat=(121,246),turn=(337,366),reversal=(262,321),stop=(367,436))
    return dict(arms=(40,156),squat=(164,202),turn=(218,247),stop=(248,317))


def lag(ref,pred):
    # Single time shift of the 3D mean, no axis picked after seeing predictions.
    a,b = (v-v.mean(0) for v in (ref,pred))
    denominator = np.linalg.norm(a)*np.linalg.norm(b)
    if denominator<1e-8 or norm(b).max()<1e-6:
        return '', '', ''
    pad = np.pad(b,((8,8),(0,0)))
    scores=[float((a*pad[i:i+len(a)]).sum()/denominator) for i in range(17)]
    return np.argmax(scores)-8, scores[8], max(scores)


def reducer(rig,ids):
    zones=dict(all=np.arange(len(ids)),**masks(rig,ids))
    x=np.zeros((len(zones),len(ids)))
    for j,k in enumerate(zones.values()):
        x[j,k]=1/len(k)
    return list(zones),csr_matrix(x)


def read_series(dest,source,basis,b,clip):
    folder=dest/b/clip
    rec=Recording(source/b,'reference' if clip=='motion' else 'gravity')
    ids=np.load(basis/b/'basis.npz')['ids']
    idx=np.searchsorted(rec.ids,ids)
    np.testing.assert_array_equal(rec.ids[idx],ids)
    zones,reduce=reducer(np.load(source/b/'rig.npz'),ids)
    d=np.load(folder/'displacements.npy',mmap_mode='r')
    assert len(rec.x)==len(d)
    fields=np.empty((len(NAMES),len(ids),3),'f')
    means=np.empty((len(d),len(NAMES),len(zones),3))
    err,activity,recoil=[np.zeros(means.shape[:-1]) for _ in range(3)]
    # Residual vibration measured against each method's own last ten frames.
    end=len(d)-71 if clip=='motion' else 488
    assert np.ptp(rec.ix[end:])==0
    final=np.zeros_like(fields)
    final[0]=(rec.x[-10:,idx].astype(float).mean(0)-rec.p[rec.ix[-1],ids])*1000
    final[2:]=d[-10:].mean(0,dtype=float)
    fields[1].fill(0)
    def energy(v):
        return (reduce@np.einsum('knj,knj->kn',v,v).T).T
    for i in range(len(d)):
        fields[0]=(rec.x[i,idx]-rec.p[rec.ix[i],ids])*1000
        fields[2:]=d[i]
        means[i]=(reduce@fields.transpose(1,0,2).reshape(len(ids),-1)).reshape(len(zones),len(NAMES),3).transpose(1,0,2)
        err[i]=energy(fields-fields[:1])
        activity[i]=energy(fields-fields[2:3])
        if i>=end:
            recoil[i]=energy(fields-final)
    assert np.isfinite(means).all() and not err[:,0].any() and not activity[:,2].any()
    np.savez(folder/'motion_stats.npz',zones=zones,names=NAMES,means=means,error2=err,activity2=activity,
             recoil2=recoil[end:],end=end)
    print(b,clip,'measured',flush=True)


def tables(dest,b,clip):
    data=dict(np.load(dest/b/clip/'motion_stats.npz'))
    pos,err,activity=data['means'],data['error2'],data['activity2']
    # Compare displacement relative to the same orientation-dependent static field.
    dynamic=pos-pos[:,2:3]
    centered=np.maximum(0,err-norm(pos-pos[:,:1])**2)
    scores=[]; stops=[]; pairs=[]
    for k,method in enumerate(NAMES):
        for j,zone in enumerate(data['zones']):
            labels=dict(body=b,clip=clip,method=method,zone=zone)
            for name,(a,e) in intervals(b,clip).items():
                sl=slice(a,e+1)
                peak=a+activity[sl,k,j].argmax()
                shift,c0,best=lag(dynamic[sl,0,j],dynamic[sl,k,j]) if k!=1 else ('','','')
                scores.append(dict(**labels,phase=name,start=a,end=e,
                    error_mm=np.sqrt(err[sl,k,j].mean()),centered_mm=np.sqrt(centered[sl,k,j].mean()),
                    peak_mm=np.sqrt(activity[peak,k,j]),peak_frame=peak,lag_frames=shift,
                    corr0=c0,corr_best=best,min_z_mm=pos[sl,k,j,2].min(),max_z_mm=pos[sl,k,j,2].max()))
            recoil=np.sqrt(data['recoil2'][:,k,j])
            stops.append(dict(**labels,start=int(data['end']),peak_after=recoil.argmax(),peak_mm=recoil.max(),
                    **{f'after_{i}_mm':recoil[i] for i in (0,3,6,15,30)},
                    last10_mm=np.sqrt((recoil[-10:]**2).mean())))
            if clip=='motion':
                first=165 if b=='S' else 172
                second=first+21
                z=pos[[first,second],k,j,2]
                pairs.append(dict(**labels,down_frame=first,up_frame=second,
                                  down_z_mm=z[0],up_z_mm=z[1],swing_mm=z[0]-z[1]))
    return scores,stops,pairs


if __name__=='__main__':
    dest,motion,roll,basis=map(Path,sys.argv[1:5])
    summary,decay,pairs=[],[],[]
    for b in 'BST':
        for clip,source in [('motion',motion),('roll',roll)]:
            read_series(dest,source,basis,b,clip)
            a,c,d=tables(dest,b,clip)
            summary+=a
            decay+=c
            pairs+=d
    for name,rows in [('metrics',summary),('decay',decay),('same_pose',pairs)]:
        save(dest/(name+'.csv'),rows)
