"""Audit the UE recording and separate bone motion, pose and dynamic shifts."""
from pathlib import Path
import sys,csv,json,re
import numpy as np
from prepare import ids,zones,modes,cfg,phases
from geometry import read

def table(path,records):
    with path.open('w') as f:
        w=csv.DictWriter(f,records[0],lineterminator='\n')
        w.writeheader()
        for r in records:w.writerow({k:round(float(v),7) if isinstance(v,(float,np.floating)) else v for k,v in r.items()})

def norm(x):return np.linalg.norm(x,axis=-1)
def rotate(m,x):return np.einsum('...ji,...j->...i',m[...,:3],x)
def peak(u,a,b):return u[a:b+1].max()

def independent(d,k,s,pose,normal):
    # Verify all marker frames and the oscillator signal with double arithmetic.
    mark=s['marks']
    mats=s['matrices']
    ref=np.einsum('fvbij,vj,vb->fvi',mats[:,s['indices'][mark]],np.c_[s['rest'][mark],np.ones(7)],s['weights'][mark])
    assert np.max(abs(ref-pose[:,mark]))<1e-5
    p=np.searchsorted(s['active'],mark)
    assert np.max(abs(norm(normal)-1))<1e-5
    assert np.array_equal(pose[390],pose[558])
    coeff=np.array([cfg[v.split('.')[0]] for v in zones])
    w,damp,gain,limit=coeff.T[:,:,None]
    w=w*2*np.pi
    transforms=mats[:,s['bone']]
    centres=np.einsum('fnij,nj->fni',transforms,np.c_[s['centre'],np.ones(7)])
    accel=np.zeros_like(centres)
    accel[2:]=np.diff(centres,2,axis=0)*3600
    gravity=981*(transforms[:,:,:,2]-[0,0,1])
    target=(gravity-accel)*gain/(w*w)
    ratios=norm(target)/limit[:,0]
    target/=np.maximum(1,ratios[...,None])
    hist=np.zeros_like(centres)
    speed=np.zeros((7,3))
    for i in range(1,len(hist)):
        u=hist[i-1].copy()
        for step in range(4):
            speed+=(w*w*(target[i]-u)-2*w*damp*speed)/240
            u+=speed/240
            for j in np.flatnonzero(norm(u)>limit[:,0]):
                axis=u[j]/norm(u[j])
                u[j]=axis*limit[j]
                speed[j]-=axis*max(0,speed[j]@axis)
        hist[i]=u
    errors=[]
    for name,y in [('instant',target),('full',hist)]:
        expected=np.einsum('vn,fnj->fvj',s['mask'][p],y)
        errors.append(np.max(abs(expected-read(d,k,name)[:,p]))*10)
    assert max(errors)<1e-4
    print('reference',k,'mm',max(errors),'capped',np.sum(ratios>1),flush=True)
    return centres,accel,gravity

def run(d,out):
    log=(d/'console.log').read_text()
    assert 'TRP_KINEMATICS_COMPLETE' in log and not re.search('(: Error:|Critical error:|Fatal error:|Ensure condition failed:)',log)
    times=[];motion=[];comparison=[];shape=[]
    for k in ids:
        s=np.load(d/(k+'.npz'))
        marks=s['marks']
        ix=np.searchsorted(s['active'],marks)
        pose=read(d,k,'pose')
        normals=read(d,k,'normals')
        centres,accel,gravity=independent(d,k,s,pose,normals)
        t=np.genfromtxt(d/(k+'_timing.csv'),delimiter=',',names=True)
        crc=list(csv.DictReader((d/(k+'_crc.csv')).open()))
        for name in modes+['normals']:
            checks=[r['crc'] for r in crc if r['variant']==name]
            assert len(checks)==3 and len(set(checks))==1
        for rep in (1,2,3):
            r=t[t['rep']==rep]
            assert np.array_equal(r['frame'],np.arange(1261))
            for m in modes:
                sample=r[m][301:]
                times.append(dict(figure=k,rep=rep,mode=m,p50=np.median(sample),p95=np.percentile(sample,95),p99=np.percentile(sample,99)))
        M=s['matrices'][:,s['bone']]
        base=pose[:,marks].astype(float)
        pose_local=rotate(M,base-M[:,:,:,3])-base[0]
        anchor=normals[:,ix].astype(float)
        stored=dict(centre_cm=centres,accel_cm_s2=accel,gravity_cm_s2=gravity,pose_mm=10*pose_local,normal=anchor,world_cm=base)
        for j,zone in enumerate(zones):
            region=s['active'][s['mask'][:,j]>=.5]
            ref=pose[0,region].astype(float)
            pred=np.einsum('fij,nj->fni',M[:,j],np.c_[ref,np.ones(len(ref))])
            diff=norm(pred-pose[:,region])*10
            shape.append(dict(figure=k,zone=zone,vertex=marks[j],vertices=len(region),pose_mm=10*norm(pose_local[:,j]).max(),
                pose_p95_mm=np.percentile(diff,95,axis=1).max(),pose_max_mm=diff.max(),
                static_lean_mm=10*norm(pose_local[720,j])))
        u={name:read(d,k,name)[:,ix].astype(float)*10 for name in modes[1:]}
        assert np.max(abs(u['normal']-anchor*(u['full']*anchor).sum(2)[...,None]))<1e-4
        assert not u['full'][:301].any()
        for m,vec in u.items():
            radial=(vec*anchor).sum(2)
            tangent=norm(vec-anchor*radial[...,None])
            stored[m+'_mm']=vec
            stored[m+'_local_mm']=rotate(M,vec)
            stored[m+'_tangent_mm']=tangent
            stored[m+'_normal_mm']=radial
            for j,zone in enumerate(zones):
                # Excursion about initial shape, including the control with static sag.
                x=vec[:,j]-vec[0,j]
                amp=norm(x)
                vals={phase:peak(amp,a,b) for phase,(a,b) in phases.items()}
                motion.append(dict(figure=k,zone=zone,mode=m,rest_z=vec[0,j,2],**vals,
                    lean_hold=amp[720],turn_hold=amp[887],leg_hold=amp[1018],
                    max_tangent=tangent[:,j].max(),shift_tangent=peak(tangent[:,j],1104,1140),
                    max_normal=abs(radial[:,j]).max(),rest_speed95=np.percentile(norm(np.diff(vec[-61:,j],axis=0))*60,95),
                    final_mm=amp[-1]))
        for j,zone in enumerate(zones):
            v=u['full'][:,j]
            a=u['instant'][:,j]
            mag=norm(v)
            # First extremum after lateral acceleration. Both traces share the same discrete input.
            raw=1104+np.argmin(a[1104:1123,0])
            response=1104+np.argmin(v[1104:1127,0])
            stop=1140
            above=np.flatnonzero(mag[stop:]>.05*mag[1104:].max())
            comparison.append(dict(figure=k,zone=zone,target_frame=raw,response_frame=response,
                lag_ms=(response-raw)*1000/60,peak_mm=mag[1104:].max(),
                stop_mm=mag[stop],after100_mm=mag[stop+6],after500_mm=mag[stop+30],
                settle_ms=(above[-1]+1 if len(above) else 0)*1000/60,
                fast_slow_same_pose_mm=norm(v[558]-v[390]),gravity_delta_mm=norm(v-u['inertia'][:,j]).max(),
                inertia_delta_mm=norm(v-u['gravity'][:,j]).max(),normal_delta_mm=norm(v-u['normal'][:,j]).max(),
                coarse_delta_mm=norm(v-u['coarse'][:,j]).max(),instant_delta_mm=norm(v-a).max()))
        np.savez_compressed(d/(k+'_tracks.npz'),**stored)
    for name,r in [('timings',times),('motion',motion),('lag',comparison),('pose',shape)]:table(out/(name+'.csv'),r)

if __name__=='__main__':run(*map(Path,sys.argv[1:]))
