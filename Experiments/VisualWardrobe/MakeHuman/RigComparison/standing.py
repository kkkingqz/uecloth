"""Six reversible 10 mm translations in a single standing sequence on T."""
import sys
from pathlib import Path
import numpy as np
from package_io import Package
from prepare_motion import write_pack
from costs import read,save,values

# Component signs for L. R mirrors only the lateral component.
TESTS = dict(up=(2,1),down=(2,-1),forward=(1,-1),backward=(1,1),outward=(0,1),inward=(0,-1))


def create(pack,dst):
    p = Package(pack)
    assert p.body=='T'
    rig = p.get('body')
    names = list(rig['labels'])
    stand = np.tile(np.eye(3,4,dtype='f'),(36,104,1,1))
    clips = {'stand':stand}
    u = np.linspace(0.,1.,13)
    curve = u*u*(3-2*u)
    pulse = np.r_[curve[1:],np.ones(18),curve[-2::-1],np.zeros(17)]
    for key,(axis,sign) in TESTS.items():
        t = np.repeat(stand[:1],59,axis=0)
        for side in 'LR':
            i = names.index('breast.'+side)
            k = -1 if side=='R' and axis==0 else 1
            t[:,i,axis,3] = k*sign*pulse
        clips[key] = t
    whole = np.concatenate(list(clips.values()))
    assert len(whole)==390
    write_pack(pack,dst,{**clips,'whole':whole},2403)
    np.save(dst/'joined.npy',whole)
    (dst/'main/motion/joined.txt').write_text('reset stand\n'+''.join(
        'continue '+key+'\n' for key in TESTS))
    (dst/'main/plan.txt').write_text('W09_W21_fast0 W09_W21 joined full all base 390 4 4 1 1 0 3 0 999\n')


def report(root):
    dst = root/'T_stand/live/W09_W21_fast0'
    track = read(root/'track_T_stand.csv')
    trace = read(dst/'geometry.csv')
    rows = []
    for stage in ['guide','display']:
        series = [r for r in trace if r['stage']==stage]
        for k,key in enumerate(TESTS):
            start = 36+k*59
            for mode,lo,hi in [('before',start-8,start),('hold',start+22,start+30),
                               ('neutral',start+51,start+59),('cycle',start,start+59)]:
                data = series[lo:hi]
                assert len(data)==hi-lo
                ratio = values(data,'limit')
                axis = 'xyz'[TESTS[key][0]]
                skin = [r for r in track if r['side']=='L' and lo<=int(r['tick'])<hi]
                rows.append(dict(direction=key,stage=stage,period=mode,first=lo,last=hi-1,
                                 ratio=ratio.mean(),peak=ratio.max(),held=values(data,'held').mean(),
                                 over=int((ratio>1).sum()),skin_axis=axis,
                                 skin_L_mm=values(skin,'skin_'+axis).mean(),
                                 **{field:int(np.count_nonzero(values(data,field))) for field in
                                    ('body_outer','body_top','outer_top','outer_self','top_self',
                                     'added','reserve','reversed_outer')}))
    save(root/'standing.csv',rows)


if __name__=='__main__':
    if len(sys.argv)==2:
        report(Path(sys.argv[1]))
    else:
        create(*map(Path,sys.argv[1:]))
