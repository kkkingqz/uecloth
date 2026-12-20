"""Validate and reduce the individual studies. No new quality thresholds."""
from contact_results import GROUPS, PAIRS, MOTION, SWITCH, np, Path, sys, save, read
import csv


def tissue(out):
    summaries=[]
    rows=[]
    for pair in PAIRS:
        data=np.genfromtxt(out/'maps'/pair/'response.csv',names=True,delimiter=',',dtype=None,encoding='utf8')
        for label in ('baseflow','half','changed','transition'):
            t=data[data['action']==label]
            assert np.array_equal(t['frame'],np.arange(len(t)))
            dyn=t['core_dyn_mm']
            ref=t['free_dyn_mm']
            displacement=t['indent_mm']
            gain=t['gain']
            if label=='changed':
                assert not displacement.any() and not t['carry_mm'].any()
                np.testing.assert_array_equal(dyn,ref)
            elif label=='transition':
                q=data[data['action']=='baseflow']
                for field in ('core_dyn_mm','indent_mm','carry_mm'):
                    np.testing.assert_array_equal(t[field][gain==1],q[field][gain==1])
                np.testing.assert_array_equal(dyn[gain==0],ref[gain==0])
            h=ref.argmax()
            summaries.append(dict(pair=pair,series=label,action=MOTION[pair[:3]],steps=len(t),
                    attenuation_pct=100*(1.-np.linalg.norm(dyn)/np.linalg.norm(ref)),
                    peak_free_frame=h,free_mm=ref[h],loaded_mm=dyn[h],indent_mm=displacement[h],
                    max_abs_carry_mm=max(abs(t['carry_mm'])),max_over_mm=max(t['over_room_mm']),
                    max_abs_cc=max(abs(t['total_cc']))))
            for r in t:
                rows.append({name:r[name] for name in t.dtype.names})
    save(out/'metrics/body.csv',summaries)
    save(out/'metrics/tissue.csv',rows)


def collect(out):
    tissue(out)
    runs=[]
    compact=[]
    for group,expected in zip(GROUPS,[54,30,24,18,18]):
        run=read(out,group+'_runs')
        assert len(run)==expected
        runs.extend(run)
        contact=read(out,group+'_contact')
        carry=read(out,group+'_carry')
        def key(r):
            return tuple(r[k] for k in ('pair','preset','action','frame'))
        points={key(r):r for r in carry}
        assert len(points)==len(carry)
        for row in contact:
            if row['action']=='rest':
                continue
            q=points.pop(key(row))
            assert q['mu']==row['mu'] and q['gain']==row['gain']
            for k in ('candidate_slip_mm','candidate_carry_mm','authored_carry_mm','slip_rms_mm'):
                assert np.isfinite(float(q[k]))
            pair,_,action,frame=key(row)
            start,end=SWITCH[pair[:3]]
            common={start-1,start+1,end-1,end+1,end+12}
            frames=dict(bend={60,90,180},squat={41,44,95},pull={60,75,90,150})
            if int(frame) in common|frames[action]:
                compact.append({**row,**q})
        assert not points
    save(out/'metrics/runs.csv',runs)
    save(out/'metrics/events.csv',compact)
    print('runs',len(runs),'frames',sum(int(r['frames']) for r in runs),
          'gpu timestamps',sum(int(r['gpu_samples']) for r in runs),'events',len(compact))


if __name__=='__main__':
    collect(Path(sys.argv[1]))
