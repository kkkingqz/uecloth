"""Recompute OpenRouter summaries from editor-independent player logs; the continuation is cumulative."""
import sys,csv,json,hashlib
from pathlib import Path
import numpy as np


def check(root,docs,dst):
    folders=sorted((docs/'OpenRouter').glob('2026-12-20_*V07_OpenRouter'))
    series=[]
    for folder in folders:
        result=json.loads((folder/'observations.json').read_text())['history']
        series.append(result)
        for line in (folder/'SHA256SUMS').read_text().splitlines():
            h,p=line.split()
            assert hashlib.sha256((folder/p).read_bytes()).hexdigest()==h
    assert len(series[0])==7 and len(series[1])==8
    assert [x['measurement'] for x in series[0]]==[x['measurement'] for x in series[1][:7]]
    rows=[]
    for i,obs in enumerate(series[1],1):
        directory=root/folders[int(i==8)].name/obs['raw']
        log=(directory/'run.log').read_text(errors='replace')
        command=next(line for line in log.splitlines() if line.startswith('LogInit: Command Line:'))
        assert ('-TRPSkirtEight' in command)==bool(obs['parameters'].get('eight'))
        assert 'hardware=1 timestamps=1' in log and 'TRP_STUDIO_COMPLETE pairs=2' in log
        setup=json.loads((directory/'setup.json').read_text())
        for b in 'ST':
            check=obs['measurement'][b]
            assert setup[b]==check['mesh']
            for mode in ('reference','live','replay'):
                files=sorted(directory.glob(b+'_*_'+mode+'.csv'))
                a=np.vstack([np.loadtxt(f,delimiter=',',skiprows=1) for f in files])
                assert len(files)==13 and len(a)==2247 and (a[:,2]>0).all()
                row=dict(step=i,body=b,mode=mode,**{'setting_'+k:v for k,v in obs['parameters'].items()},**setup[b],frames=len(a))
                for k,metric in enumerate(['frame','gpu','cpu','chaos'],1):
                    z=np.percentile(a[:,k],[50,95]).round(3)
                    np.testing.assert_allclose(z,check[mode][metric])
                    row[metric+'_p50_ms'],row[metric+'_p95_ms']=z
                rows.append(row)
    with dst.open('w') as f:
        w=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for row in rows for k in row)),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
    print(len(rows),'verified series')


if __name__=='__main__':
    check(*map(Path,sys.argv[1:]))
