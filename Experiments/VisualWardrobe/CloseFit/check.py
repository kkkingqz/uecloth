from fit_surface import *
import ctypes as ct
from check_contacts import groups

def audit(job):
    out,key,steps=job
    m=Model(key[:3],key[-1])
    groups_f=groups(dict(np.load(rigs/m.b/'rig.npz')),m.f)
    check=ct.CDLL(str(out/'check.so')).evaluate
    ptr=ct.c_void_p
    check.argtypes=[ct.c_int,ptr]*3+[ptr]*3+[ct.c_int]*3+[ptr]*4
    check.restype=None
    classes=np.ascontiguousarray(m.held_tri*2+m.boundary,dtype='u1')
    names='self_skin reserve new_skin new_hip new_arm free_contact edge_contact contact new_contact free_fold edge_fold fold'.split()
    rows=[]
    for pose in motion(stream/'parts',m.b):
        i=pose.step
        if i not in steps: continue
        x,d,_=m.reader.at(pose)
        t=pose.matrix_cm.astype(float)
        m.ins.v=np.ascontiguousarray(m.fix(m.shell@column(t)*10,t))
        ix=np.flatnonzero(np.any(d!=0,axis=1))
        x[ix]+=cap(d[ix],m.ins.distance(x[ix]))
        with np.load(out/'samples'/f'{key}_{i}.npz') as data:
            np.testing.assert_array_equal(data['ids'],m.ids)
            np.testing.assert_array_equal(data['held'],m.held)
            skin=np.repeat(x[None],4,axis=0)
            skin[:,m.ids]=data['skin_mm']
            cloth=data['cloth_mm']
        modes=['free','baked','curve','total']
        updated=np.stack([m.geo.correct(v,y,m.warp) for v,y in zip(skin,cloth,strict=True)])
        np.save(out/'samples'/f'{key}_{i}_adjusted.npy',updated)
        modes+=[name+'_fit' for name in modes]
        skin=np.concatenate([skin,skin])
        cloth=np.concatenate([cloth,updated])
        # Observe axial motion of paired cloth and skin markers on the original support.
        # Same rest offsets and binding throughout, including after fit correction.
        r=(m.cloth@t[:,:,:3].reshape(104,9)).reshape(-1,3,3)
        up=unit(r[:,:,2])
        baseline=mul(r,m.guide-m.bind@m.rest)
        patch=(m.follow@m.w)*m.fade*m.held
        assert patch.sum()>0
        counts=np.zeros((len(skin),12),'i')
        gaps=np.zeros(cloth.shape[:2])
        a=[m.f,m.geo.t,m.ins.f,m.ins.v,classes,groups_f,skin,cloth,counts,gaps]
        assert all(v.flags.c_contiguous for v in a)
        p=[v.ctypes.data for v in a]
        check(len(m.f),p[0],len(m.geo.t),p[1],len(m.ins.f),*p[2:6],len(skin),len(x),len(cloth[0]),*p[6:])
        for mode,row,gap,y in zip(modes,counts,gaps,cloth,strict=True):
            dist=gap[m.held]
            stress=strain(m.g,y)
            ratio=(stress/m.envelope).max(1)
            ids=m.held_tri
            idx=modes.index(mode)
            delta=length((y-cloth[idx%4])[m.held])
            rel=y-m.bind@skin[idx]-baseline
            slip=np.average(dot(rel,up),weights=patch)
            sag=skin[idx]-skin[0]
            shift=np.average(dot(m.bind@sag,up),weights=patch)
            rows.append(dict(item=key[:3],body=m.b,step=i,mode=mode,**dict(zip(names,row,strict=True)),
                inside=(dist<0).sum(),min_gap_mm=dist.min(),near5_pct=100*np.mean(abs(dist)<=5),
                cap=ratio[ids].max(),over_pct=100*np.average(ratio[ids]>1,weights=m.g['area_mm2'][ids]),
                relative_mm=slip,body_z_mm=shift,diff_median_mm=np.median(delta),diff_max_mm=delta.max()))
        print(key,i,flush=True)
    return rows


if __name__=='__main__':
    out=Path(sys.argv[1])
    jobs=[(out,code+'_'+b,steps) for b in 'SBT' for code,steps in [('W44',LOW),('W09',HIGH)]]
    with ProcessPoolExecutor(max_workers=6) as pool:
        save(out/'metrics'/'contact.csv',[r for group in pool.map(audit,jobs) for r in group])
