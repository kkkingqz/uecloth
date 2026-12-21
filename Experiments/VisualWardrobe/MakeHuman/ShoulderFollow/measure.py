"""Compare UE outputs to the independent pre-V11 transform and measure clothing response."""
from pathlib import Path
import sys
import numpy as np
from costs import read,save
from package_io import Package, mapping
from MakeHuman.RigComparison.shoulder import follow
from MakeHuman.RigComparison.kinematics import weight


def check(pack,live,uid):
    p = Package(pack)
    rig = p.get('body')
    labels = list(rig['labels'])
    spine = labels.index('spine02')
    n = len(rig['vertices_cm'])
    active = len(rig['gravity_ids'])
    source = np.load(live/'joined.npy')
    log = (live/'main/run.log').read_text(errors='replace')
    assert 'V07_COMPLETE 3' in log
    rows = []
    for index,gain in enumerate((.25,0.,.5)):
        assert f'TRP_SHOULDER_START {index} {gain:.2f}' in log
        case = f'{uid}_fast{index}'
        dst = live/case
        trace = read(live/'main'/(case+'.csv'))
        assert len(trace)==len(source)==90
        assert all(float(r['pin_mm'])==float(r['proxy_mm'])==0 for r in trace)
        raw = np.memmap(dst/'source.bin','<f4','r',shape=(len(source),1248+3*n+6*active))
        mat = raw[:,:1248].reshape(source.shape)
        expected = follow(source,rig,gain)
        np.testing.assert_allclose(mat,expected,atol=1.e-6,rtol=0.)
        if not gain:
            np.testing.assert_array_equal(mat,source)
        np.testing.assert_array_equal(mat[:36],source[:36])
        skin,shown = (np.load(dst/(name+'.npy'),mmap_mode='r') for name in ['skin','shown'])
        np.testing.assert_array_equal(shown,np.memmap(live/'main'/(case+'.bin'),'<f4','r',shape=shown.shape))
        def lift(points,mask):
            def center(i):
                trunk = mat[i,spine].astype(float)
                return (points[i,mask].astype(float).mean(0)*1000-trunk[:,3]*10)@trunk[:,2]
            return center(89)-center(35)
        for side in 'LR':
            w = weight(rig,side)
            delta = mat[89,labels.index('breast.'+side)]-source[89,labels.index('breast.'+side)]
            row = dict(body=p.body,uid=uid,side=side,gain=gain,steps=len(mat),
                       pose_error=np.abs(mat-expected).max(),bone_mm=delta[:,3]@mat[89,spine,:,2]*10,
                       skin_mm=lift(skin,w>=.5))
            offset = 0
            for code in reversed(uid.split('_')):
                fit = p.get('fit_'+code)
                mask = np.flatnonzero(mapping(fit,'bind')@w>=.5)
                row[code+'_mm'] = lift(shown,offset+mask) if len(mask) else ''
                offset+=len(fit['pin'])
            assert offset==shown.shape[1]
            rows.append(row)
    save(live.parent/'movement.csv',rows)


if __name__=='__main__':
    check(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3])
