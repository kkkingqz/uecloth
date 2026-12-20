"""Separate the held Vellum result, a local crop and volume-restored crop."""
import json
from pathlib import Path
import sys
import time
import numpy as np
from common import source, record, Patch, REGIONS, length, volume
from geometry import smooth, apply, triangles
from series import save


def extract(root,b,zone,x,f,w):
    ts=time.perf_counter()
    folder=root/'vellum'/b/zone
    p=Patch.load(root/'vellum'/b/(zone+'.npz'))
    with np.load(folder/'trajectory.npz') as z:
        ids=z['ids']
        paths=z['x'][:,:len(ids)]
    assert len(paths)==79
    np.testing.assert_allclose(paths[0].astype(float)*1000,x[ids],atol=.00015,rtol=0)
    press=np.zeros(len(x))
    press[p.ids]=p.vectors[:,0,1]
    np.testing.assert_array_equal(press[ids],np.load(folder/'press.npy'))
    def state(i):
        d=np.zeros_like(x)
        d[ids]=(paths[i].astype(float)-paths[0])*1000
        return d
    d=state(48)
    contact=press!=0
    np.testing.assert_allclose(d[contact,1],15*press[contact],atol=.00015,rtol=0)
    record(root/'whole',b,zone,d,[15,0,0],ts,len(ids))
    local=x[p.ids]
    pos=(local-p.center)[:,[0,2]]/[54,46]
    taper=smooth((2.1-length(pos))/.55)*smooth((w[p.ids]-.03)/.32)
    taper[contact[p.ids]]=1.
    cut=np.zeros_like(x)
    cut[p.ids]=d[p.ids]*taper[:,None]
    record(root/'crop',b,zone,cut,[15,0,0],ts,len(p.ids))
    # Only the two unprescribed return fields may compensate a local deficit.
    t=x[f[np.isin(f,p.ids).any(axis=1)]]
    cropped=t+triangles(cut[p.ids],p)
    rim=triangles(apply(p,[0,1,1]),p)
    target=volume(t)
    low,high=0.,12.
    for _ in range(23):
        mid=(low+high)*.5
        if volume(cropped+mid*rim)<target:
            low=mid
        else:
            high=mid
    gain=(high+low)*.5
    combined=cut.copy()
    combined[p.ids]+=apply(p,[0,gain,gain])
    record(root/'restored',b,zone,combined,[15,gain,gain],ts,len(p.ids))
    report=json.loads((folder/'audit.json').read_text())
    assert not report['warnings'] and report['counts']['pressure']==1
    return dict(body=b,zone=zone,locked=contact.sum(),solve_s=report['seconds'],
                baseline_mm=length(state(6)).max(),hold_mm=length(d-state(24)).max(),
                last_100ms_mm=length(d-state(42)).max(),released_mm=length(state(78)).max(),
                added_gain_mm=gain,trajectory_bytes=(folder/'trajectory.npz').stat().st_size)


if __name__=='__main__':
    root=Path(sys.argv[1])
    for name in ('whole','crop','restored'):
        (root/name).mkdir()
    history=[]
    for b in 'SBT':
        x,f,w,_,_=source(root,b)
        for j,zone in enumerate(REGIONS):
            history.append(extract(root,b,zone,x,f,w[:,j]))
    save(root/'solver.csv',history)
