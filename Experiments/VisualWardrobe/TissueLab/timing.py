"""Read V02.5 UE runs. Recheck sampled contact against the matching skeletal target."""
import ctypes as ct
import sys
from pathlib import Path
import numpy as np
from review import read, save, methods, presets, correction, column, skin_matrix, groups

snap=np.dtype([('clip','<i4'),('frame','<i4'),('m','<f4',(104,3,4)),
               ('base','<f4',(68558,3)),('delta','<f4',(6,26767,3))])
counts='target_self skin_self target_core skin_core target_hip skin_hip new_self new_hip new_arm'.split()


def inspect(src,motion,basis,scan,body,keys):
    rig=dict(np.load(motion/body/'rig.npz'))
    ids=np.load(basis/body/'basis.npz')['ids']
    guard=dict(np.load(motion/body/'Reserve.npz'))
    shell=skin_matrix(dict(vertices_cm=guard['v']/10,indices=guard['indices'],weights=guard['weights'],labels=rig['labels']))
    fix=correction(guard['v'],rig)
    f=np.ascontiguousarray(rig['faces'],'i')
    inner=np.ascontiguousarray(guard['f'],'i')
    group=groups(rig,f)
    path=src/(body+'.bin')
    shots=np.fromfile(path,dtype=snap)
    assert len(shots)==10 and shots.nbytes==path.stat().st_size
    for s in shots:
        t=s['m'].astype(float)
        target=np.repeat(s['base'][None].astype(float)*10,6,axis=0)
        core=np.repeat(fix(shell@column(t)*10,t)[None],6,axis=0)
        skin=target.copy()
        skin[:,ids]+=s['delta']*10
        totals=np.zeros((6,len(counts)),'i')
        scan(6,skin.shape[1],len(f),f,target,core.shape[1],len(inner),inner,core,skin,group,totals)
        for j,row in enumerate(totals):
            yield dict(body=body,clip=keys[s['clip']],frame=s['frame'],method=methods[j//2],
                       preset=presets[2+j%2],**dict(zip(counts,row,strict=True)))


def response(src):
    a=np.genfromtxt(src/'trace.csv',delimiter=',',names=True,dtype=None,encoding='utf8')
    assert len(a)==3*3*10*181
    for b in 'SBT':
        for j,mode in enumerate(methods):
            for k,preset in enumerate(presets[:4]+['low','high','1Hz','10Hz','damp004','damp150']):
                r=a[(a['body']==b)&(a['mode']==j)&(a['preset']==k)]
                np.testing.assert_array_equal(r['frame'],np.arange(181))
                d=r['dynamic_mm']
                assert np.isfinite(d).all() and (k or d.max()==0)
                yield dict(body=b,method=mode,preset=preset,peak_mm=r['total_mm'].max(),dynamic_mm=d.max(),
                           peak_at=d.argmax(),step_mm=r['step_mm'].max(),capped_frames=(r['capped']>0).sum(),
                           max_capped=r['capped'].max(),hold_peak_mm=d[48:109].max(),
                           after_250ms_mm=d[63],after_500ms_mm=d[78],after_1s_mm=d[108],
                           reset_jump_mm=r['from_first_mm'][-1])


def main(pack,src,dst,motion,basis):
    keys=(pack/'clips.txt').read_text().splitlines()
    assert len(read(src/'cycles.csv'))==3*len(keys) and len(read(src/'controls.csv'))==12
    paces=read(src/'pacing.csv')
    assert len(paces)==60
    for r in paces:
        if int(r['hz'])>=10:
            assert r['actual']==r['ideal']
        if r['long_tick_in_60ths']=='15':
            assert int(r['max_lag_frames'])==9 and int(r['recovery_ticks'])==2
    save(dst/'response.csv',list(response(src)))
    ints=np.ctypeslib.ndpointer(np.int32,flags='C_CONTIGUOUS')
    xyz=np.ctypeslib.ndpointer(np.float64,ndim=3,flags='C_CONTIGUOUS')
    scan=ct.CDLL(str(dst/'contacts.so')).inspect
    scan.argtypes=[ct.c_int]*3+[ints,xyz,ct.c_int,ct.c_int,ints,xyz,xyz,ints,ints]
    scan.restype=None
    rows=[r for b in 'SBT' for r in inspect(src,motion,basis,scan,b,keys)]
    save(dst/'contacts.csv',rows)
    print('checked',len(paces),'schedules and',len(rows),'contact samples')


if __name__=='__main__':
    main(*map(Path,sys.argv[1:]))
