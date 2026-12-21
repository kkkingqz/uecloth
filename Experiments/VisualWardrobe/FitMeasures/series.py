"""Build fixed cohorts. Wait for an in-progress external reference only on request."""
import csv
import sys
import time
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from measures import NAMES, CODES, body_row, profile, item, contour_lengths, sew_paths, save
from compare import run
from snapshot import extract


def series(out,matrix,direct,patterns,lib,locator,wait):
    jobspec=[(k,b) for k in CODES for b in NAMES[:3]]
    jobspec += [('W30','Mid'),('W44','Mid'),('W44','Wide'),('W44','Deep'),
                ('W09','Mid'),('W21','Mid'),('W49','Mid')]
    samples=out/'states'
    samples.mkdir()
    rows=[]
    measures=[body_row(b,profile(b,matrix,direct)) for b in NAMES]
    save(out/'bodies.csv',measures)
    for code in CODES:
        g,info=item(patterns,code)
        for name,length in contour_lengths(sew_paths(g,info),g['uv']).items():
            rows.append(dict(code=code,path=name,mm=length))
    save(out/'paths.csv',rows)
    with (patterns/'stand.csv').open() as stream:
        known={(r['code'],r['body']):r for r in csv.DictReader(stream)}
    refs=[]; paths=[]; jobs=[]
    for name in ['primary','repeat']:
        (out/name).mkdir()
    with ProcessPoolExecutor(max_workers=4) as pool:
        for code,b in jobspec:
            if b not in NAMES[:3]:
                end=direct/b/'block0'/code/'exit.json'
                if not end.exists() and wait:
                    print('awaiting',code,b,flush=True)
                    until=time.monotonic()+600
                    while not end.exists() and time.monotonic()<until:
                        time.sleep(3)
                assert end.exists(),end
            row,lengths=extract(code,b,matrix,direct,patterns,lib,samples)
            if (code,b) in known:
                old=known[code,b]
                from hashlib import sha256
                with np.load(samples/f'{code}_{b}.npz') as z:
                    for field,tag in [('cloth','xyz'),('skin','skin')]:
                        assert sha256((z[field]*.001).astype('f').tobytes()).hexdigest()==old['stand_'+tag+'_sha256']
            refs.append(row)
            paths+=lengths
            print('reference',code,b,row['offset_mm'],row['near5_pct'],flush=True)
            save(out/'direct.csv',refs)
            save(out/'contours.csv',paths)
            if (code,b)==('W49','B'):
                continue
            # Defer the first block until every old donor is present.
            if len(refs)<15:
                continue
            for k,target in (jobspec[:15] if len(refs)==15 else [(code,b)]):
                if (k,target)==('W49','B'):
                    continue
                for name in ['primary','repeat']:
                    jobs.append((name,pool.submit(run,k,target,out/name,matrix,direct,patterns,lib,locator,samples)))
        assert len(jobs)==42
        for name in ['primary','repeat']:
            results=[r for part,job in jobs if part==name for r in job.result()]
            save(out/name/'comparison.csv',results)


if __name__=='__main__':
    series(*map(Path,sys.argv[1:7]),wait='--follow' in sys.argv[7:])
