"""Use causal input differences. Never infer motion features from a future frame."""
import csv
import json
from pathlib import Path
import sys

import numpy as np
from prepare import unpack

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'TissueMotion'))
from observations import masks, rms, norm, save


def rows(p):
    with p.open() as f:
        return list(csv.DictReader(f))


def suffix(a,i,b,j):
    # Number of consecutive matching poses, including the current one.
    n=0
    while n<=min(i,j) and np.array_equal(a[i-n],b[j-n]):
        n+=1
    return n


def group(seq,*keys):
    result={}
    for r in seq:
        result.setdefault(tuple(r[k] for k in keys),[]).append(r)
    return result.items()


def features(x,i):
    z=x[i-2:i+1,0,2,3].astype(float)*.01
    return (z[-1]-z[-2])*60,(z[-1]-2*z[-2]+z[-3])*3600


def measure(delta,zones):
    return dict(rms_mm=rms(delta),peak_mm=norm(delta).max(),
                chest_z_mm=delta[zones['chest'],2].mean(),
                **{k+'_mm':rms(delta[ids]) for k,ids in zones.items()})


def pressure(p,b,ids):
    pos=0
    for item in json.loads((p/'index.json').read_text()):
        n=item['nb']+item['ng']
        if item['body']==b and item['case']=='SF7_pressure':
            assert item['nb']==68558
            data=np.memmap(p/'readback.bin','<f4','r',offset=pos,shape=(181,n,3))
            return data[:,ids,:].copy()
        pos+=181*n*12
    raise ValueError(b)


def body(out,b,m,p):
    root=out/'pack'
    _,ids,clips=unpack(root,b)
    rig=np.load(m/b/'rig.npz')
    zones=masks(rig,ids)
    archive=np.load(m/b/'reference/trajectory.npz')
    targets=np.load(m/b/'targets.npz')
    ref=archive['ids']
    idx=np.argsort(ref)[np.searchsorted(np.sort(ref),ids)]
    np.testing.assert_array_equal(ref[idx],ids)
    x=archive['x'][:,idx]
    original=targets['m']
    acc=np.load(m/b/'reference/drive.npz')['acc']
    goal=targets['index'].reshape(-1)
    tail=targets['tail']
    controls=[]
    skin=pressure(p,b,ids)
    frames=[line.split() for line in (root/(b+'.txt')).read_text().splitlines()]
    samples={(c,int(i)):k for k,(c,i,_) in enumerate(frames)}
    assert len(samples)==len(frames)
    result=[]
    errors=[]
    for mode in ('base','low'):
        filename=out/'check'/(b+'_'+mode)
        deltas=np.memmap(filename.with_suffix('.bin'),'<f4','r',shape=(len(samples),2,len(ids),3))
        assert deltas.nbytes==filename.with_suffix('.bin').stat().st_size
        records=rows(filename.with_suffix('.csv'))
        crc={}
        for r in records:
            c,i,h=r['clip'],int(r['frame']),int(r['steps'])
            crc[c,i]=r['base_crc']
            assert -1<=h<=i
            z=float(r['rms_mm'])
            if h==-1 or h==i:
                assert z==0
            errors.append(dict(body=b,mode=mode,clip=c,frame=i,steps=h,
                               rms_mm=z,peak_mm=float(r['peak_mm'])))
        assert set(crc)=={(c,int(i)) for c,i,w in frames if w=='1'}
        for rec in rows(root/(b+'.csv')):
            c,d=rec['a'],rec['b']
            i,j=int(rec['i']),int(rec['j'])
            test=rec['test']
            s=suffix(clips[c],i,clips[d],j)
            assert s>0
            if (c,i) in crc and (d,j) in crc:
                assert crc[c,i]==crc[d,j]
            v1,a1=features(clips[c],i)
            v2,a2=features(clips[d],j)
            if test.startswith('lift_'):
                assert s==dict(speed=1,direction=1,acceleration=2,braking=2,
                               accel_brake=2,reversal=4)[test[5:]]
            if test.endswith('_pause') and c!='motion':
                assert s==i-95
            if test.endswith('_held'):
                assert s==i-95
            y,g=deltas[samples[c,i]]
            z,h=deltas[samples[d,j]]
            assert np.array_equal(g,h)
            if test.endswith('same_prefix'):
                assert np.array_equal(y,z)
            anchor=dict(body=b,test=test,a=c,i=i,b=d,j=j,matched=s,
                        vz1_m_s=v1,vz2_m_s=v2,az1_m_s2=a1,az2_m_s2=a2)
            diff=(z.astype(float)-y)*10
            result.append(dict(mode=mode,**anchor,**measure(diff,zones)))
            if mode!='base':
                continue
            if c=='motion':
                # Old Vellum input prior to conversion to the UE float32 pack.
                t=0
                while t<=min(i,j) and np.max(abs(original[i-t]-original[j-t]))<1e-10:
                    t+=1
                assert t>=s,(test,i,j,t,s)
                # Check the actual Vellum drive, including the separate tail damping switch.
                same=0
                while (same<s and goal[i-same]==goal[j-same] and tail[i-same]==tail[j-same]
                       and np.array_equal(acc[i-same],acc[j-same])):
                    same+=1
                controls.append(dict(body=b,test=test,i=i,j=j,poses=s,drive_suffix=same,
                                     same_goal=int(goal[i]==goal[j]),same_acc=int(np.array_equal(acc[i],acc[j])),
                                     tail1=int(tail[i]),tail2=int(tail[j])))
                result.append(dict(mode='V02_pressure',**anchor,**measure((x[j].astype(float)-x[i])*1000,zones)))
            if c=='arms_up':
                result.append(dict(mode='P16_dressed',**anchor,**measure((skin[j].astype(float)-skin[i])*10,zones)))
    return result,errors,controls


def summary(full):
    for (mode,b,k),r in group(full,'mode','body','test'):
        worst=max(r,key=lambda x:x['rms_mm'])
        memory=[u for u in r if u['matched']>=3]
        yield dict(mode=mode,body=b,test=k,pairs=len(r),same_v_a=len(memory),
                   median_rms_mm=np.median([u['rms_mm'] for u in r]),max_rms_mm=worst['rms_mm'],
                   i=worst['i'],j=worst['j'],matched=worst['matched'],
                   max_same_va_rms_mm=max((u['rms_mm'] for u in memory),default=''),
                   peak_mm=max(u['peak_mm'] for u in r),
                   **{z:max(u[z] for u in r) for z in ('chest_mm','upperarm_mm','glute_mm','thigh_mm')})


def history(errors):
    for (mode,h),r in group(errors,'mode','steps'):
        # Same support for every history window in the main comparison.
        for label,data in [('all',r),('common',[x for x in r if x['frame']>=90])]:
            worst=max(data,key=lambda x:x['rms_mm'])
            a=[u['rms_mm'] for u in data]
            yield dict(mode=mode,steps=h,subset=label,samples=len(data),median_mm=np.median(a),
                       p95_mm=np.percentile(a,95),max_rms_mm=max(a),peak_mm=max(u['peak_mm'] for u in data),
                       body=worst['body'],clip=worst['clip'],frame=worst['frame'])


def review(out,m,p,dst):
    allpairs=[]
    windows=[]
    archive=[]
    for b in 'SBT':
        comparisons,errors,controls=body(out,b,m,p)
        archive.extend(controls)
        allpairs.extend(comparisons)
        windows.extend(errors)
    assert all(np.isfinite(u['rms_mm']) for u in windows+allpairs)
    dst.mkdir()
    save(dst/'archive.csv',archive)
    save(dst/'pairs.csv',allpairs)
    save(dst/'summary.csv',list(summary(allpairs)))
    save(dst/'restarts.csv',windows)
    save(dst/'windows.csv',list(history(windows)))
    for (k,),r in group(allpairs,'mode'):
        print(k,len(r),'same v,a',sum(u['matched']>=3 for u in r))
    print('restores',len(windows))


if __name__=='__main__':
    review(*map(Path,sys.argv[1:]))
