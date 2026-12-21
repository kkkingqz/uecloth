"""Compare against the P0 rotation convention and earlier tracks before aggregation."""
from pathlib import Path
import sys, json, importlib.util
import numpy as np
from scipy.interpolate import CubicHermiteSpline
from reserve_clip import compile_curve, spec, Package, matrices, profiles, baseline
from costs import save

path=Path('Experiments/TissueKinematics/prepare.py')
ref=importlib.util.spec_from_file_location('p0',path)
p0=importlib.util.module_from_spec(ref)
ref.loader.exec_module(p0)


def reference(rig):
    data=json.loads(spec.read_text())
    keys=data['frames']
    result=np.tile(np.eye(4),(keys[-1]+1,len(rig['labels']),1,1))
    for i,name in enumerate(rig['labels']):
        if i:
            result[:,i]=result[:,rig['parents'][i]]
        if name in data['curves']:
            c=data['curves'][name]
            angles=np.empty(keys[-1]+1)
            for j,(a,b) in enumerate(zip(keys,keys[1:])):
                lo,hi=c['degrees'][j:j+2]
                angles[a:b+1]=CubicHermiteSpline([a,b],[lo,hi],[0,0])(np.arange(a,b+1))
            axis=np.eye(3)['XYZ'.index(c['axis'])]
            result[:,i]=result[:,i]@p0.rotation(axis,angles,rig['bone_heads_cm'][i].astype(float))
    return result[:,:,:3].astype('f')


def verify(out):
    records=[]
    rotations=None
    for b in ('B','S','T','New1','New2'):
        known=b in ('B','S','T')
        bank=Path('Artifacts/makehuman104') if known else profiles
        cache=Path('Artifacts/wardrobe104') if known else profiles
        rig=Package(cache/b/'fit/package').get('body')
        curve,row=compile_curve(rig)
        compare=reference(rig)
        row['matrix_diff']=float(abs(curve-compare).max())
        np.testing.assert_allclose(curve,compare,rtol=0,atol=1.e-6)
        if rotations is not None:
            np.testing.assert_array_equal(rotations,curve[...,:3])
        rotations=curve[...,:3]
        def poses(t):
            return {a.tobytes() for a in np.rint(t[...,:3]*1e5).astype('i')}
        selected=poses(curve)-poses(curve[:1])
        samples=clips=0
        for src in (bank/'pack',bank/'gait/parts'):
            names=(src/'clips.txt').read_text().splitlines()
            for clip in matrices(src,names,[],b).values():
                assert not (selected & poses(clip))
                samples+=len(clip)
                clips+=1
        records.append(dict(body=b,compared_clips=clips,compared_samples=samples,novel=len(selected),**row))
    save(out/'skeleton.csv',records)


if __name__=='__main__':
    verify(Path(sys.argv[1]))
