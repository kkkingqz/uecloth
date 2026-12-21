"""Read actual Vellum histories. Do not use standing world axes as a moving skin frame."""
from inputs import *
from restart import JOBS
from concurrent.futures import ProcessPoolExecutor
import csv,os,time


def restored(folder,b,code):
    # Same exported body convention as PatternShowcase/measure.py, including the arm cap.
    os.environ.update(P0=str(project/'Artifacts/BakedWardrobe/2026-12-17_09-43-46Z_P0_Anny_B_S_T_60Hz'),
                      AC=str(reserve),PREV=str(matrix/b),SF70=str(matrix/b))
    sys.path.insert(0,str(project/'Experiments/BakedWardrobe/SideFX/RepeatedMotion'))
    import joints
    joints.rig=dict(np.load(matrix/b/'rig.npz'))
    with np.load(folder/'targets.npz') as z, np.load(folder/code/'trajectory.npz') as sim:
        index=z['index']
        ids,v=sim['ids'],sim['x']
        assert len(v)==len(index)==373 and len(sim['mass'])==len(ids)+5
        skin=z['p'][index]
        delta=(v[:,:len(ids)]-skin[:,ids])*1000
        skin[:,ids]+=joints.bake_arms(ids,delta,6.)/1000
        return skin,v[:,len(sim['mass']):]


def track(args):
    dest,restart,b,code,block=args
    live=restart is not None
    base=restart/b/'motion' if live else matrix/b/f'block{block}'
    folder=base/code
    clips=json.loads((base/'clips.json').read_text())
    assert json.loads((folder/'exit.json').read_text())['exit']==0
    g,info,r,x,s,geo,cap,y=load(code,b)
    if live:
        text=(folder/'solve.log').read_text()
        assert 'rest delta mm 34 ' in text and 'rest delta mm 372 ' in text
        skin,cloth=restored(base,b,code)
        np.testing.assert_allclose(cloth[0],np.load(base.parent/(code+'.npz'))['start'],atol=1e-6)
        clips={'return':(0,35),'settle':(35,86),**clips,'tail':(302,71)}
    else:
        skin,cloth=[np.load(folder/f'{name}.npy',mmap_mode='r') for name in ('body','cloth')]
        with (folder/'measured.csv').open() as stream:
            reference=list(csv.DictReader(stream))
        assert len(reference)==len(skin)==len(cloth)
    skirt=code in ('W44','W49')
    level=float(r['waist_z'])*10 if skirt else np.mean(
        [r['bone_heads_cm'][list(r['labels']).index('upperarm01.'+side),2]*10 for side in ('L','R')])
    # Region tracking uses a fixed corresponding material point on the loaded body.
    # Initialise against the transfer candidate, even when the recorded skirt already fell.
    _,idx,w=geo.closest(x,y[s])
    rows=[]
    history=[]
    maps={}
    for name,(start,n) in clips.items():
        section=[]
        maxima=np.zeros_like(cap)
        for k in range(start,start+n):
            a=cloth[k].astype(float)*1000
            strain4=strain(g,a)
            assert np.isfinite(strain4).all()
            maxima=np.maximum(maxima,strain4)
            over=(strain4>cap).any(1)
            work=(strain4>g['work_ratio']).any(1)
            site=np.einsum('ij,ijk->ik',w,skin[k,idx])*1000
            drift=norm(a[s]-site)
            sample=live or (k-start in (0,n//2,n-1))
            if sample:
                body=np.ascontiguousarray(skin[k],float)*1000
                gap=abs(geo.closest(body,a[s])[0])
                near=np.mean(gap<=5)*100
                hits=geo.pairs(body,[a])[0,:2] if live else None
            else:
                near=''
            if not live:
                z=reference[k]
                assert int(z['frame'])==k and z['clip']==name
                hits=int(z['pairs']),int(z['self_pairs'])
            row=dict(body=b,code=code,block=block,clip=name,k=k,pairs=hits[0],self=hits[1],
                     ref_mm=np.median(drift),near5_pct=near,world_z_mm=np.median(a[s,2]),
                     over_pct=100*np.average(over,weights=g['area_mm2']),
                     work_pct=100*np.average(work,weights=g['area_mm2']),
                     peak_cap=(strain4/cap).max())
            section.append(row)
        history+=section
        maps[name]=maxima.astype('f')
        first,last=section[0],section[-1]
        def peak(field):
            return max(z[field] for z in section)
        rows.append(dict(body=b,code=code,block=block,clip=name,n=n,
             start_z_mm=first['world_z_mm']-level,end_z_mm=last['world_z_mm']-level,
             dz_mm=last['world_z_mm']-first['world_z_mm'],ref_peak_mm=peak('ref_mm'),
             near_start_pct=first['near5_pct'],near_mid_pct=section[n//2]['near5_pct'],
             near_end_pct=last['near5_pct'],contact_frames=sum(int(z['pairs']>0) for z in section),
             self_frames=sum(int(z['self']>0) for z in section),max_contact=peak('pairs'),max_self=peak('self'),
             over_frames=sum(int(z['peak_cap']>1) for z in section),peak_cap=peak('peak_cap'),
             worst_area_pct=peak('over_pct'),end_area_pct=last['over_pct'],end_work_pct=last['work_pct']))
    save(dest/f'{b}_{code}_{block}.csv',history)
    np.savez_compressed(dest/f'{b}_{code}_{block}.npz',**maps)
    print(b,code,block,len(history),flush=True)
    return rows


if __name__=='__main__':
    dest=Path(sys.argv[1])
    dest.mkdir()
    if len(sys.argv)==2:
        cases=[(dest,None,b,k,i) for b in 'SBT' for k in CODES for i in range(3)]
        with ProcessPoolExecutor(3) as pool:
            rows=[r for result in pool.map(track,cases) for r in result]
        assert len(rows)==195
    else:
        rows=[]
        for b,k,clip,i in JOBS:
            restart=Path(sys.argv[2])
            end=restart/b/'motion'/k/'exit.json'
            while not end.exists() and '--follow' in sys.argv and time.time()-dest.stat().st_mtime<900:
                time.sleep(5)
            rows+=track((dest,restart,b,k,i))
        assert len(rows)==12
    save(dest/'clips.csv',rows)
