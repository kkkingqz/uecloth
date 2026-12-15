"""Check seven interior positions on each accepted gravity correction."""
import csv,os,re,subprocess,sys,tempfile
from pathlib import Path
import numpy as np

d=Path(sys.argv[1]).resolve()
summary=[]
for group in sys.argv[2:]:
    for path in sorted((d/group).glob('*.path')):
        f=Path(path.read_text().strip())
        for line in (f/'inputs.txt').read_text().splitlines():
            key=line.split()[0]
            p=f/key
            post='partial' if (p/'partial.raw').exists() else 'belt'
            def trace(tag):
                return np.memmap(p/(tag+'.raw'),'<f4','r').reshape(-1,13348+5260,3)
            x,y=trace('before-limit'),trace(post)
            assert len(x)==len(y) and 60<len(x)<=91
            count=7*(len(x)-61)
            with tempfile.NamedTemporaryFile(suffix='.raw',dir=p) as tmp:
                for t in range(61,len(x)):
                    delta=y[t]-x[t]
                    for j in range(1,8):
                        (x[t]+delta*(j/8)).tofile(tmp)
                tmp.flush()
                out=subprocess.check_output([f/'inspect',tmp.name],cwd=p,
                                             env={**os.environ,'OMP_NUM_THREADS':'5'})
            hits=np.zeros(count,int)
            for entry in out.splitlines():
                tick,i,j=map(int,entry.split(b','))
                if i<26692<=j:hits[tick]+=1
            log=(p/'run.log').read_text()
            flags=[int(x) for x in re.findall(r'unseparated=(\d+)',log)]
            stats=dict(case=key,samples=count,crossings=int((hits>0).sum()),
                       max_unseparated=max(flags,default=0))
            print(stats,flush=True)
            summary.append(stats)
with (d/('path-'+'-'.join(sys.argv[2:])+'.csv')).open('w') as f:
    w=csv.DictWriter(f,fieldnames=summary[0],lineterminator='\n')
    w.writeheader()
    w.writerows(summary)
