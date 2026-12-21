"""Check completeness, paired inputs, transfer and V04.4 local results."""
import csv
from review import Path,sys,read,table,json
from collections import Counter


def verify(out,prior):
    plans=[line.split() for line in (Path(__file__).parent/'jobs.txt').read_text().splitlines()]
    for name,base,mode in plans:
        source=prior/base
        case=out/name
        for filename in ('meta.npz','W49.npz','motion/targets.npz','motion/clips.json'):
            assert (case/filename).samefile(source/filename)
        cfg=json.loads((case/'case.json').read_text())
        assert cfg.pop('limit')==mode
        cfg['slug']=base
        assert cfg==json.loads((source/'case.json').read_text())
        log=(case/'motion/W49/solve.log').read_text()
        assert ('added tensile edges 380' in log)==(mode in ('length','both'))
        assert ('skin limits 6257' in log)==(mode in ('depth','both'))
        assert 'rest delta mm 34' in log
        settings=json.loads((case/'motion/W49/audit.json').read_text())['settings']['solve']
        assert settings==json.loads((source/'motion/W49/audit.json').read_text())['settings']['solve']
        assert settings['niter']==30 and settings['substeps']==2 and settings['collisionsiter']==4
        a,b=(read(out/'data'/(tag+'.csv')) for tag in (name,base))
        assert [(r['k'],r['clip']) for r in a]==[(r['k'],r['clip']) for r in b]
    runs=list((out/'data').glob('*.csv'))
    assert len(runs)==13
    for trial in runs:
        if trial.stem.startswith('Archive_'):
            r=read(trial)
            assert all(i['hip_mm']>0 for i in r)
    local=[]
    for trace in sorted((out/'local').glob('*.csv')):
        with trace.open() as stream:
            rows=list(csv.DictReader(stream))
        for part in ['waist','strap']:
            for depth in [0,1]:
                block=[r for r in rows if r['part']==part and int(r['depth'])==depth]
                assert [int(r['k']) for r in block]==list(range(120,181))
                c=Counter(x['status'] for x in block)
                local.append(dict(case=trace.stem,part=part,depth=depth,frames=len(block),
                    solved=c['Solved']+c['AlmostSolved'],infeasible=c['PrimalInfeasible']+c['AlmostPrimalInfeasible'],
                    unchanged=c['unchanged'],other=sum(n for k,n in c.items() if k not in
                        ('Solved','AlmostSolved','PrimalInfeasible','AlmostPrimalInfeasible','unchanged')),
                    clear_and_within=sum(int(r['ok']) for r in block),
                    min_raw_ratio=min(float(r['raw_ratio']) for r in block),
                    max_raw_ratio=max(float(r['raw_ratio']) for r in block)))
    assert len(local)==24
    table(out/'strict.csv',local)
    print('paired cases',len(plans),'sources',len(runs),'local tests',sum(r['frames'] for r in local))


if __name__=='__main__':
    verify(*map(Path,sys.argv[1:3]))
