"""Offline diagnostics for the cuff hold and the isolated sleeve."""
import csv, os, subprocess, sys
from pathlib import Path
import numpy as np

root,group=Path(sys.argv[1]).resolve(),sys.argv[2]
hold=group=='hold'
folder=Path((root/'hold.path').read_text().strip()) if hold else root/group
out=[]
def mm(x):
    return round(float(x),4)

for r in csv.DictReader((folder/('hold.csv' if hold else 'trials.csv')).open()):
    name=r['file'][:-4] if hold else r['name']
    file=folder/(name+'.f32')
    x=np.fromfile(file,'<f4').reshape(-1,18,32,3) if hold else np.fromfile(file,'<f4').reshape(-1,50,24,3)
    assert np.isfinite(x).all()
    data=subprocess.check_output([root/'tube-check',group,file],env={**os.environ,'OMP_NUM_THREADS':'5'})
    hits=np.fromstring(data.decode(),sep=' ',dtype=int).reshape(-1,3)
    assert len(hits)==len(x)
    a,b,c=(hits>0).sum(0)
    stats=dict(name=name,frames=len(x),cross=a,skin_self=b,cloth_self=c)
    if hold:
        t=(np.arange(len(x))+1)/60
        center=(x[:,13:,:,-1].mean((1,2))-.37)*10
        stats.update(drop_mm=mm(center[119]-center[-1]),off=int(len(x)<480),duration=mm(t[-1]))
        cloth=x[:,13:]
    else:
        table=np.genfromtxt(folder/(name+'.csv'),delimiter=',',names=True)
        ticks=table['tick']
        assert len(ticks)==len(x) and ticks[-1]==1200 and np.array_equal(np.diff(ticks),table['dt_ticks'][1:])
        model=np.load(folder/(r['fit']+'.npz'))
        np.testing.assert_allclose(x[0],model['placed'],atol=1.e-4)
        t=ticks/120
        angle=table['angle']+model['angle']
        axis=np.stack([np.sin(angle),np.zeros_like(angle),np.cos(angle)],axis=1)
        cloth=x[:,29:]
        # Compare with the same ring of skin under the hem in the initial guide.
        rel=10*((x[:,24]-x[:,-1]).mean(1)*axis).sum(1)
        def at(tick):return rel[np.flatnonzero(ticks==tick)[0]]
        spike=table['dt_ticks'].argmax()
        if group=='fixed':
            hz,hitch=int(r['hz']),int(r['hitch_ms'])
            assert np.array_equal(ticks,np.arange(0,1201,2))
            assert (table['substeps'][1:]==4).all() and (table['iterations'][1:]==6).all()
            display=np.arange(0,1201,120//hz)
            if hitch:
                end=492+hitch*120//1000
                display=display[(display<=492)|(display>=end)]
                spike=np.flatnonzero(ticks==end)[0]
            else:
                spike=1
            np.testing.assert_array_equal(table['display_tick'],display[np.searchsorted(display,ticks)])
            stats.update(max_updates=int(np.bincount(table['display_tick'].astype(int)).max()))
        stats.update(slow_mm=mm(at(280)-at(120)),fast_mm=mm(at(532)-at(480)),
                     return_mm=mm(at(1200)-at(120)),substeps=int(table['substeps'][spike]),
                     iterations=int(table['iterations'][spike]),max_dt_ms=mm(table['dt_ticks'][spike]*1000/120),
                     fast_cross=int((hits[(ticks>=480)&(ticks<=600),0]>0).sum()),
                     hitch_cross=int(hits[spike,0]) if int(r['hitch_ms']) else '')
        # A hitch can occur after contact is already lost. Compare the same
        # physical times for all schedules, in addition to every recorded frame.
        common=(ticks%4==0)&((ticks<=492)|(ticks>=504))
        first=np.flatnonzero(hits[:,0])
        stats.update(first_hit_ms=mm(1000*t[first[0]]) if len(first) else '',
                     pairs_before_hitch=int(hits[ticks==492,0][0]),
                     pairs_at_4200ms=int(hits[ticks==504,0][0]),
                     common_cross=int((hits[common,0]>0).sum()),common_frames=int(common.sum()),
                     fast_peak_pairs=int(hits[(ticks>=480)&(ticks<=600),0].max()))
    if t[-1]>7:
        # Last two seconds. Remove mean velocity per vertex, retaining oscillations.
        win=t>=t[-1]-2
        v=10*np.diff(cloth[win],axis=0)/np.diff(t[win])[:,None,None,None]
        drift=v.mean(0)
        stats.update(drift_mm_s=mm(np.linalg.norm(drift.mean((0,1)))),
                     residual_rms_mm_s=mm(np.sqrt(((v-drift)**2).sum(-1).mean())))
    out.append(stats)
with (root/(group+'.csv')).open('w') as f:
    w=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for item in out for k in item)),lineterminator='\n')
    w.writeheader()
    w.writerows(out)
