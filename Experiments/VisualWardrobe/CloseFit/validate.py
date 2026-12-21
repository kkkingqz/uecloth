"""Match paired audits, sample counts and response after releasing the pressure."""
from summarize import *


def validate(out):
    folder=out/'metrics'
    offsets=read(folder/'offsets.csv')
    contact={(r['item'],r['body'],r['step'],r['mode']):r for r in read(folder/'contact.csv')}
    summary=[]
    for row in offsets:
        if row['mode']!='follow':
            orig=contact[row['item'],row['body'],row['step'],row['mode']+'_fit']
            assert row['held_pairs']==orig['contact'] and row['held_cap']==orig['cap']
    for code,steps in [('W44',LOW),('W09',HIGH)]:
        for b in 'SBT':
            rows=[r for r in offsets if r['item']==code and r['body']==b]
            follow=[r for r in rows if r['mode']=='follow']
            assert [int(x['step']) for x in follow]==steps
            for i in (918,932):
                fitted=np.load(out/'samples'/f'{code}_{b}_{i}_adjusted.npy')
                np.testing.assert_array_equal(fitted[0],fitted[3])
                np.testing.assert_array_equal(fitted[0],np.load(out/'samples'/f'{code}_{b}_{i}_follow.npy'))
            paired=[r for r in rows if r['mode']=='total' and float(r['pressure_weight'])>0]
            same=[r for r in follow if r['step'] in {p['step'] for p in paired}]
            assert [r['step'] for r in same]==[r['step'] for r in paired]
            def hits(key):
                return int(np.count_nonzero(col(follow,key)))
            summary.append(dict(item=code,body=b,samples=len(steps),contact=hits('held_pairs'),
                fold=hits('held_fold'),inside=hits('inside'),cap_frames=int((col(follow,'held_cap')>1).sum()),
                peak_cap=col(follow,'held_cap').max(),compared=len(same),
                mixed_near5=col(paired,'loaded_near5').mean(),follow_near5=col(same,'loaded_near5').mean(),
                mixed_gap_mm=col(paired,'loaded_distance_mm').mean(),follow_gap_mm=col(same,'loaded_distance_mm').mean()))
    save(folder/'follow.csv',summary)
    save(folder/'feedback.csv',read(fit/'feedback.csv'))
    print('complete')


if __name__=='__main__':
    validate(Path(sys.argv[1]))
