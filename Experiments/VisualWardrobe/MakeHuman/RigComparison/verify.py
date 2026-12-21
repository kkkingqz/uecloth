"""Check provenance and determinism of the comparison inputs, independent of visual quality."""
from pathlib import Path
import sys
import numpy as np
from costs import read,save,values
from package_io import Package,sha
from kinematics import PANELS
from rig_results import VARIANTS
from shoulder import follow


def check(out,archive):
    # The two historical datasets share the rest surface and patch indices, not a rig.
    records = []
    for profile in 'BST':
        live = out/profile/'live'
        base = Package(out/profile/'fit/package')
        older = Package(archive/profile/'fit/package')
        for name in ('W09','W21','W44'):
            assert base.files['item_'+name]==older.files['item_'+name]
        for key in ('vertices_cm','faces'):
            np.testing.assert_array_equal(base.get('body')[key],older.get('body')[key])
        for side in 'LR':
            def vector(variant,field):
                seq = read(out/('track_'+variant+'.csv'))
                rows = [r for r in seq if r['side']==side]
                return np.column_stack([values(rows,field+'_'+axis) for axis in 'xyz'])
            for key in PANELS:
                delta = np.linalg.norm(vector(profile,key)-vector('old'+profile,key),axis=1)
                records.append(dict(body=profile,side=side,surface=key,lift_mm=delta[89],
                                    peak_mm=delta.max(),tick=int(delta.argmax())))
        for line in (live/'main/plan.txt').read_text().splitlines():
            entry,_,_,_,_,_,n,*_ = line.split()
            assert len(read(live/entry/'geometry.csv'))==4*int(n)
    save(out/'rig_delta.csv',records)
    for name in (*VARIANTS,'T_stand'):
        live = out/name/'live'
        poses = np.load(live/'joined.npy')
        raw = live/'W09_W21_fast0/source.bin'
        ref = out/name[0]/'live'
        if name!='T_stand':
            rig = Package(out/name[0]/'fit/package').get('body')
            expected = follow(np.load(ref/'joined.npy'),rig,int(name.split('_')[1])/100)
            np.testing.assert_array_equal(poses,expected)
        if name=='S_0':
            assert sha(raw)==sha(ref/'W09_W21_fast0/source.bin')
        if name=='S_50':
            assert sha(raw)==sha(live/'W09_W21_fast1/source.bin')
        expected_count = 2 if name=='S_50' else 1
        assert f'V07_COMPLETE {expected_count}' in (live/'main/run.log').read_text(errors='ignore')
        for repeat in range(expected_count):
            path = live/f'W09_W21_fast{repeat}'
            assert len(read(path/'geometry.csv'))==1560
            np.testing.assert_array_equal(np.load(path/'shown.npy',mmap_mode='r')[0],
                                          np.load(ref/'W09_W21_fast0/shown.npy',mmap_mode='r')[0])
    assert len(read(out/'standing.csv'))==48
    print('Verified all profiles, paired inputs, repeat streams and first frames.')


if __name__=='__main__':
    check(*map(Path,sys.argv[1:]))
