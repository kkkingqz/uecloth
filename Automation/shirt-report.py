"""Compare unloaded and clothed skin at rest, and inspect each frame for intersections."""
import csv,json,subprocess,sys
from pathlib import Path
import numpy as np

def inspect(out):
    subprocess.run(['sha256sum','--quiet','-c','SHA256SUMS'],cwd=out,check=True)
    g=np.load(out/'shirt.npz')
    with (out/'whole.bin').open('rb') as f:
        n,m=np.fromfile(f,'<i4',2)
        body=np.fromfile(f,'<f4',4*n).reshape(n,4)
    with (out/'fit.bin').open('rb') as f:
        size,count=np.fromfile(f,'<i4',2)
        start=np.fromfile(f,'<f4',3*size).reshape(size,3)
        limits=np.fromfile(f,dtype=[('i','<i4'),('j','<i4'),('cap','<f4')])
        assert len(limits)==count
    def trace(filename):
        x=np.memmap(out/filename,mode='r',dtype='<f4').reshape(721,n+len(g['start']),3)
        assert np.isfinite(x).all()
        np.testing.assert_allclose(x[0,n:],start,atol=.0001)
        return x
    test=trace('belt.raw')
    control=trace('control.raw')
    # Re-run the geometric test if a trial has not been inspected yet.
    if not (out/'hits.csv').exists() or (out/'hits.csv').stat().st_mtime_ns<(out/'belt.raw').stat().st_mtime_ns:
        code=Path(__file__).with_name('shirt-intersections.cpp').resolve()
        subprocess.run(['g++','-O3','-std=c++17','-fopenmp',str(code),'-o',str(out/'inspect')],check=True)
        with (out/'hits.tmp').open('w') as f:
            subprocess.run(['./inspect','belt.raw'],cwd=out,stdout=f,check=True)
        (out/'hits.tmp').replace(out/'hits.csv')
    hits=np.loadtxt(out/'hits.csv',delimiter=',',dtype=int,ndmin=2)
    skin=hits[hits[:,2]<m]
    old=set(map(tuple,skin[skin[:,0]==0,1:]))
    new=np.array([r for r in skin if tuple(r[1:]) not in old]).reshape(-1,3)
    garment=hits[(hits[:,1]<m)&(hits[:,2]>=m)]
    folds=hits[hits[:,1]>=m]
    assert not np.any(garment[:,0]==0) and not np.any(folds[:,0]==0),'intersecting start'
    log={}
    measures={}
    for key,lines in [('shirt_body',garment),('shirt_self',folds),('skin_new',new)]:
        count=np.bincount(lines[:,0].astype(int),minlength=721)
        measures[key]=count
        log[key]=dict(dressing_frames=int(np.count_nonzero(count[:91])),
                      motion_frames=int(np.count_nonzero(count[91:])),
                      first=int(np.flatnonzero(count)[0]) if count.any() else None,
                      last=int(np.flatnonzero(count)[-1]) if count.any() else None)
        print(key,'frames',np.count_nonzero(count),'peak pairs',count.max())
        if key!='skin_new' and len(lines):
            print('affected panels',dict(zip(g['pieces'].tolist(),np.bincount(g['part'][lines[:,2]-m],minlength=6).tolist())))
    # Measure the chest and waist at fixed material rows. The waist row is
    # nearest z=0. Radial values only use frames in the initial pose.
    shirt=test[:,n:]
    supports=json.loads((out/'fit.json').read_text()).get('support_ids',[])
    if supports:
        shift=10*np.linalg.norm(shirt[:,supports]-start[supports],axis=2)
        measures['support_shift_mm']=shift.mean(1)
        log['seam_travel_mm_at_90']=shift[90].tolist()
        print('seam travel after release mm',shift[90].astype(float).round(2).tolist())
    frames=[90,630,720]
    x,y,z=body[:,:3].T
    src=Path((out/'input.txt').read_text().strip())
    base=np.load(src/'base.npz')
    chest=float(base['bust_z']-base['waist_z'])
    for key,row,height in [('chest',24,chest),('waist',7,0.),('hem',0,-8.)]:
        ids=g['weld'][np.r_[g['front'][row,:-1],g['back'][row,:0:-1]]]
        coords=shirt[:,ids]
        def length(t):
            return np.linalg.norm(t-np.roll(t,1,axis=-2),axis=-1).sum(axis=-1)
        rest=length(g['rest'][ids])
        measures[key+'_cm']=length(coords)
        measures[key+'_mean_height_cm']=coords[:,:,2].mean(1)
        print(key,'flat and worn cm',round(rest,2),measures[key+'_cm'][frames].astype(float).round(2).tolist())
        if key=='hem':continue
        mask=(abs(z-height)<1.6)&(abs(y)<18)&(x>0)
        unit=body[mask,:2]/np.hypot(x[mask],y[mask])[:,None]
        delta=control[frames,:n,:2][:,mask]-test[frames,:n,:2][:,mask]
        depth=10*(delta*unit).sum(2)
        log[key+'_inward_mm_at_90']=float(depth[0].mean())
        print(key,'front points',mask.sum(),'mean inward mm at 90/630/720',depth.mean(1).astype(float).round(3).tolist())
    edge=np.unique(np.sort(np.column_stack((g['faces'].ravel(),np.roll(g['faces'],-1,axis=1).ravel())),axis=1),axis=0)
    i,j=edge.T
    rest=np.linalg.norm(g['rest'][i]-g['rest'][j],axis=1)
    ratios=np.stack([np.linalg.norm(q[i]-q[j],axis=1)/rest for q in shirt])
    np.testing.assert_array_equal(edge,np.column_stack([limits['i'],limits['j']]))
    cap_ratio=ratios*(rest/limits['cap'])
    measures['limit_ratio']=cap_ratio.max(1)
    print('limit peak and excess count',round(float(cap_ratio.max()),7),int((cap_ratio>1+1e-6).sum()))
    assert cap_ratio.max()<=1+1e-6
    measures['edge_p95']=np.percentile(ratios,95,axis=1)
    measures['edge_max']=ratios.max(1)
    print('edge stretch after fit, maximum over frames of p95 and max',
          round(measures['edge_p95'][90:].max(),3),round(measures['edge_max'][90:].max(),3))
    log['peak_over_limit']=float(cap_ratio.max())
    (out/'motion.json').write_text(json.dumps(log,indent=2)+'\n')
    with (out/'shirt-motion.csv').open('w') as f:
        w=csv.writer(f)
        w.writerow(['step',*measures])
        w.writerows(zip(range(721),*measures.values()))

for path in sys.argv[1:]:
    print(Path(path).name)
    inspect(Path(path).resolve())
