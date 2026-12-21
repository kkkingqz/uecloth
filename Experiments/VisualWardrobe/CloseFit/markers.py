"""Paired markers. Test how much commanded slip survives the same V04 geometry correction."""
from fit_surface import *
from concurrent.futures import ProcessPoolExecutor


def trace(job):
    out,key,steps=job
    m=Model(key[:3],key[-1])
    rows=[]
    # Independent uninterrupted replay. The first run used serialised state on sample frames.
    original=list(csv.DictReader(open(out/'metrics'/(key+'.csv'))))
    pressures=np.load(out/'cache'/(key+'.npy'),mmap_mode='r')
    weight=m.fade*(m.follow@m.w)*m.held
    meridian=weight/weight.sum()
    for pose,x,d,k in m.frames():
        i=pose.step
        np.testing.assert_array_equal(k['pressure'].astype('<f4'),pressures[i])
        assert abs(k['held']-float(original[i]['carry_mm']))<1e-7
        if i not in steps: continue
        free,baked,curve,total=snapshot(m,pose,x,d,k)
        body,cloth,obs=total
        with np.load(out/'samples'/f'{key}_{i}.npz') as sample:
            err=length(sample['skin_mm'][3]-body[m.ids]).max()
            err_y=length(sample['cloth_mm'][3]-cloth).max()
            assert max(err,err_y)<.0001
        # Remove the explicit slipping term while preserving skin and the same normal loading.
        y0=cloth-obs['used']*(k['travel']-k['held'])*m.fade[:,None]*(m.follow@(k['up']*m.w[:,None]))*k['gain']
        corrected=m.geo.correct(body,cloth,m.warp)
        fixed=m.geo.correct(body,y0,m.warp)
        rot=(m.cloth@pose.matrix_cm[:,:,:3].astype(float).reshape(104,9)).reshape(-1,3,3)
        z=unit(rot[:,:,2])
        gap=m.geo.closest(body,corrected)[0]
        near=meridian*(np.abs(gap)<=5)
        # Check against the full skin including all faces outside the patch.
        dv=volume(body[m.f])-volume(free[0][m.f])
        assert abs(dv-obs['total_cc'])<1e-6
        dy=dot(corrected-fixed,z)
        rows.append(dict(item=key[:3],body=m.b,step=i,load=k['load'],drive_mm=k['travel'],
            command_mm=k['held'],skin_mm=obs['carry_mm'],remainder_mm=k['travel']-k['held'],
            raw_motion_mm=meridian@dot(cloth-y0,z),fitted_motion_mm=meridian@dy,
            near_weight=near.sum(),near_motion_mm=near@dy/near.sum() if near.sum()>0 else '',
            total_cc=dv,repeat_skin_mm=err,repeat_cloth_mm=err_y))
    print(key,len(rows),flush=True)
    return rows


if __name__=='__main__':
    out=Path(sys.argv[1])
    jobs=[(out,code+'_'+b,steps) for b in 'SBT' for code,steps in [('W44',LOW),('W09',HIGH)]]
    with ProcessPoolExecutor(max_workers=6) as pool:
        save(out/'metrics/markers.csv',[r for group in pool.map(trace,jobs) for r in group])
