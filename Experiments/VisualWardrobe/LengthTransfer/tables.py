"""Compact tables. Keep every measured frame and all raw editor results in Artifacts."""
from tracks import Path,sys,np,save
from axial_room import PROFILES,KEYS
from axial_results import plan
import csv


def gather(out):
    folder=out/'metrics'

    def read(name):
        with (folder/(name+'.csv')).open() as file:
            return list(csv.DictReader(file))

    def curve(group,code,p,k):
        with np.load(out/'stage'/f'{group}_{code}_S_{p}_{k}.npz') as src:
            return dict(zip(src['zones'],src['marks'][:,:,0].T))

    def index(row):
        return tuple(row[k] for k in ['series','item','body','profile','clip','frame'])

    runs=read('runs')
    assert len(runs)==97
    for group in ('batch','isolation','confirm'):
        data=[r for r in runs if r['series']==group]
        jobs=plan(out,group)
        log=(out/group/'run.log').read_text()
        assert f'V07_COMPLETE {len(jobs)}' in log and len(data)==len(jobs)
        assert 'hardware=1 timestamps=1' in log and 'solver=CPU' in log
        for r,j in zip(data,jobs):
            assert int(r['frames'])==int(j[6])==int(r['gpu_samples'])
            assert '_'.join(r[k] for k in ['item','body','profile','clip'])==j[0]
            assert log.count('V07_END '+j[0]+'\n')==1

    transfer=[]
    for group in ('batch','isolation'):
        for code in KEYS:
            for p in PROFILES:
                if group=='isolation' and p=='sport':
                    continue
                hold=slice(60,91)
                lift=curve(group,code,p,'pull')
                control='confirm' if group=='batch' and code=='W44' else group
                noise=curve(control,code,p,'repeat')
                again=curve('confirm',code,p,'pull') if group=='batch' and p=='base' else {}
                for zone,a in lift.items():
                    assert len(a)==151 and len(noise[zone])>=151
                    transfer.append(dict(series=group,item=code,profile=p,zone=zone,hold_mm=a[hold].mean(),
                        repeat_hold_mm=again[zone][hold].mean() if again else '',
                        still_max_mm=abs(noise[zone][hold]).max(),before_mm=a[30],
                        peak_mm=a.max(),min_mm=a.min(),released_mm=a[150]))
                if code=='W21':
                    np.testing.assert_allclose(lift['strapL'][hold],20,atol=.001)
                    np.testing.assert_allclose(lift['strapR'][hold],0,atol=.001)
                elif code=='W22':
                    np.testing.assert_allclose(lift['cap'][hold],20,atol=.001)
    save(folder/'transfer.csv',transfer)

    points={'raise':['90'],'bend':['90'],'reach':['117','167','212','248'],
            'squat':['41','44'],'flex':['90']}
    qa={index(r):r for r in read('quality')}
    peaks={tuple(r[k] for k in ('series','item','body','profile','clip','zone')):r for r in read('peaks')}
    motion=[]
    for r in read('markers'):
        if r['frame'] not in points.get(r['clip'],[]):
            continue
        k=index(r)
        pk=peaks[k[:-1]+(r['zone'],)]
        motion.append(dict(**r,**{a:pk[a] for a in ('peak_mm','min_mm','tail_mm')},
                           **{a:qa[k][a] for a in ('body_pairs','self_pairs','min_gap_mm')}))
    save(folder/'motion.csv',motion)
    fit=read('follow')
    assert len(fit)==870
    save(folder/'geometry.csv',[r for r in fit if r['frame'] in points[r['clip']]])
    print('verified',len(runs),'runs',sum(int(r['frames']) for r in runs),'frames',len(qa),'snapshots')


if __name__=='__main__':
    gather(Path(sys.argv[1]))
