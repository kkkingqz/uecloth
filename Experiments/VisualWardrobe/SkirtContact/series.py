"""Replay paired W44 poses from V08.4–5. No cached animation or future frame in the kernel."""
from device import Display, data, frame, model, wp, np, Path, sys, time, save


def run(out,c5,h,ax,profile):
    wp.set_device('cuda:0')
    setup=[]
    rows=[]
    dest=out/'stage'/profile
    dest.mkdir()
    for b in 'SBT':
        start=time.perf_counter()
        s=model(ax,'W44_'+b)
        n=len(s.m.rest)
        first=frame(data(c5,h,s,b,'band','normal','rest'),0,n)
        dev=Display(s,first[0])
        dev.prepare(first,32,36,True,dict(fast=0.,aligned=-1.,belt=-1.,contact=-1.)[profile],dict(belt=1,contact=2).get(profile,0))
        setup.append(dict(body=b,ms=(time.perf_counter()-start)*1000,colors=len(dev.blocks),
                          triangles=dev.nf,body_faces=len(s.m.f)))
        for mode in (['band','renew'] if b!='T' else ['band']):
            for preset in ['normal','drop']:
                for clip in ['rest','move']:
                    rec=data(c5,h,s,b,mode,preset,clip)
                    stem='_'.join((b,mode,preset,clip))
                    poses=[]
                    for i in range(96):
                        batch=frame(rec,i,n)
                        p,gpu,wall=dev.compute(batch)
                        assert np.isfinite(p).all() and gpu>0.
                        poses.append(p*.001)
                        rows.append(dict(case=stem,frame=i,gpu_ms=gpu,wall_ms=wall))
                    np.save(dest/(stem+'.npy'),np.stack(poses))
                    # Revisit in reverse order after the end of the clip.
                    for i in (71,51,44,41,33,0):
                        p,_,_=dev.compute(frame(rec,i,n))
                        np.testing.assert_array_equal(poses[i],p*.001)
                    print(profile,stem,len(poses),flush=True)
    assert len(rows)==1920
    save(out/'metrics'/(profile+'_times.csv'),rows)
    save(out/'metrics'/(profile+'_setup.csv'),setup)


if __name__=='__main__':
    run(*map(Path,sys.argv[1:5]),sys.argv[5])
