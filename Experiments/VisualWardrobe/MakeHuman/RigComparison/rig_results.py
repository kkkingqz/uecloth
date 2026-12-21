"""Compare identical phases. Separate post-release effects from active shoulder input."""
from pathlib import Path
import sys
import numpy as np
from costs import read, save, values
from kinematics import PANELS, PHASES
from package_io import Package
from results import edges

VARIANTS = ('S_0','S_25','S_50','T_50')
CASES = ('oldB','oldS','oldT','B','S','T',*VARIANTS)


def motion(root):
    rows = []
    for case in CASES:
        track = read(root/f'track_{case}.csv')
        for side in 'LR':
            data = [r for r in track if r['side']==side]
            np.testing.assert_array_equal(values(data,'tick'), np.arange(390))
            def vector(key):
                return np.column_stack([values(data,key+'_'+axis) for axis in 'xyz'])
            inertia = np.linalg.norm(vector('free')-vector('gravity'),axis=1)
            for phase,(start,end) in PHASES.items():
                r = data[end-1]
                rows.append(dict(variant=case,side=side,phase=phase,tick=end-1,
                                 shoulder=r['shoulder'],drive=r['drive'],
                                 **{key+'_z':r[key+'_z'] for key in PANELS},
                                 inertia_peak=inertia[start:end].max(),
                                 **{k:values(data[start:end],k).max() for k in ('bone_peak','guard_peak')}))
    save(root/'motion.csv',rows)


def outcome(case,repeat,folder):
    trace = read(folder/'geometry.csv')
    assert len(trace)==1560
    for stage in ('guide','solver','mix','display'):
        data = [r for r in trace if r['stage']==stage]
        np.testing.assert_array_equal(values(data,'tick'),np.arange(390))
        periods = {'all':(36,390),'upper':(36,198),'after':(198,390),**PHASES}
        for phase,(lo,hi) in periods.items():
            def col(name):
                return values(data[lo:hi],name)
            def count(x):
                return int(np.count_nonzero(x))
            body = col('body_outer')+col('body_top')
            fold = col('outer_self')+col('top_self')
            layer = col('outer_top')
            bad = (body+fold+layer>0)|(col('limit')>1)
            extra = col('added')+col('reserve')+col('reversed_outer')
            yield dict(variant=case,repeat=repeat,stage=stage,phase=phase,n=hi-lo,
                       clean=count(~bad),all_clear=count(~bad & (extra==0)),
                       outer=count(col('body_outer')),inner=count(col('body_top')),
                       pair_outer=int(col('body_outer').sum()),pair_inner=int(col('body_top').sum()),
                       fold=count(fold),layers=count(layer),over=count(col('limit')>1),
                       held_over=count(col('held')>1),ratio=col('limit').max(),
                       added=count(col('added')),core=count(col('reserve')),
                       reversed=count(col('reversed_outer')),display_mm=col('solver_display_mm').max())


def compare(a,b,ref,dst):
    result = []
    for key in ('skin','guide','shown'):
        x,y = [np.load(d/(key+'.npy'),mmap_mode='r') for d in (ref,dst)]
        assert x.shape==y.shape and len(x)==390
        peaks = [np.linalg.norm((i-j)*1000.,axis=1).max() for i,j in zip(x,y)]
        result.append(dict(a=a,b=b,surface=key,first_mm=peaks[0],lift_mm=peaks[89],
                           upper_mm=max(peaks[36:198]),after_mm=max(peaks[198:]),
                           peak_mm=max(peaks),tick=int(np.argmax(peaks))))
    return result


def collect(root,archive):
    motion(root)
    uid = 'W09_W21'
    runs,markers,checks = [],[],[]
    for case in CASES:
        old = case.startswith('old')
        profile = case[-1] if old else case[0]
        live = (archive/profile if old else root/case)/'live'
        new = root/profile/'live'
        if case in VARIANTS:
            orig,changed = [np.load(d/'joined.npy') for d in (new,live)]
            active = np.any(orig!=changed,axis=(1,2,3))
            assert not active[:36].any() and not active[198:].any(),np.where(active)
            assert active.any()==(case!='S_0')
            package = Package(root/profile/'fit/package')
            for row in edges(package,live,uid):
                markers.append(dict(variant=case,**row))
        for repeat in range(2 if case=='S_50' else 1):
            folder = live/f'{uid}_fast{repeat}'
            runs.extend(outcome(case,repeat,folder))
            if old or case in VARIANTS:
                ref = (live if repeat else new)/(uid+'_fast0')
                checks.extend(compare(case if repeat else profile,case+('_repeat' if repeat else ''),ref,folder))
    save(root/'experiments.csv',runs)
    save(root/'differences.csv',checks)
    save(root/'arm_hem.csv',markers)
    for name,cases in [('front','BST'),('location',('B','S','T',*VARIANTS))]:
        save(root/(name+'.csv'),[r for c in cases for r in read(root/c/(name+'.csv'))])
    for name,n in [('quality',60),('full',180),('return',18),('channels',288)]:
        assert len(read(root/(name+'.csv')))==n,name
    baseline = {(r['body'],r['uid']):r for r in read(archive/'quality.csv') if r['stage']=='display'}
    summary = []
    for r in read(root/'quality.csv'):
        if r['stage']=='display':
            for rig,d in [(2401,baseline[r['body'],r['uid']]),(2403,r)]:
                summary.append(dict(rig=rig,**d))
    save(root/'baseline.csv',summary)


if __name__=='__main__':
    collect(*map(Path,sys.argv[1:]))
