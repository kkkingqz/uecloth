"""Compare PPF frame positions with a common linear chord for every vertex."""
from pathlib import Path
import sys

import numpy as np

import cloth_exchange as ex
from ppf_cases import table
from ppf_analysis import clearance, video


def compare(out,name):
    folder = out/'cases'/name
    a = dict(np.load(folder/'input.npz'))
    r = folder/'driver'
    n = len(a['start'])
    verts = np.fromfile(folder/'session/bin/vert.bin','<f8').reshape(-1,3)
    order = np.linalg.norm(verts[:,None]-a['start'],axis=2).argmin(axis=1).argsort()
    tv,v = video(r,order)
    rec = np.fromfile(r/'accepted.bin',dtype=[('t','<f8'),('x','<f4',(n,3))])
    t = np.r_[0.,rec['t']]
    x = np.concatenate((v[:1],rec['x'][:,order]))
    hi = np.searchsorted(t,tv).clip(1)
    lo = hi-1
    w = ((tv-t[lo])/(t[hi]-t[lo]))[:,None,None]
    chord = x[lo]+w*(x[hi]-x[lo])
    def strain(y):
        return ex.deformation(y,a['tri'],a['uv'])[0]*100
    native = strain(v)
    i,j = np.unravel_index(native.argmax(),native.shape)
    pins = a['pins']
    free = np.setdiff1d(np.arange(n),pins)
    swapped = v.copy()
    swapped[:,pins] = chord[:,pins]
    diff = np.linalg.norm(v-chord,axis=2)*1000
    target = np.clip((tv-.25)/.75,0.,1.)*.05 if name.startswith('lift') else np.zeros(len(tv))
    def err(y):
        return np.max(abs(y[:,pins,2]-target[:,None]))*1000
    return dict(case=name,video_peak_pct=native.max(),video_time_s=tv[i],face=j,
                pinned_vertices=len(np.intersect1d(a['tri'][j],pins)),
                left_s=t[lo[i]],right_s=t[hi[i]],
                left_pct=strain(x[lo[i]])[j],right_pct=strain(x[hi[i]])[j],
                video_over10=int((native.max(1)>10).sum()),
                chord_pct=strain(chord).max(),swap_pin_pct=strain(swapped).max(),
                pin_delta_mm=diff[:,pins].max(),free_delta_mm=diff[:,free].max(),
                native_pin_err_mm=err(v),chord_pin_err_mm=err(chord),
                native_gap_mm=clearance(out/'gap.so',v,a['tri'],a['body'][:32]).min(),
                chord_gap_mm=clearance(out/'gap.so',chord,a['tri'],a['body'][:32]).min())


if __name__=='__main__':
    out=Path(sys.argv[1])
    table(out/'frames.csv',[compare(out,name) for name in
                            ('held','lift','lift_repeat','lift_half_dt','lift_open')])
