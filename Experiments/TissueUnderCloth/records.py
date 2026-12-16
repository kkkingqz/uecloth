from pathlib import Path
import csv,sys,hashlib
import numpy as np
def jobs(d):
    return [line.split('|') for line in (d/'cases.txt').read_text().splitlines()]
def info(d):
    return {r['case']:r for r in csv.DictReader((d/'selected.csv').open())}
def buffers(d,label):
    key,mode,rep=label.rsplit('_',2)
    n,m,_,_=np.fromfile(d/(key+'.bin'),'i',4)
    if mode=='moving':
        raw=np.memmap(d/(label+'.bin'),'f','r').reshape(1261,3*n+4*m+28)
        cloth=raw[:,:3*n].reshape(1261,n,3)
        z=raw[:,3*n:3*n+m]
        signals=raw[:,3*n+m:3*n+m+28]
    else:
        raw=np.memmap(d/(label+'.response'),'f','r').reshape(1261,4*m+28)
        cloth=None
        z=raw[:,28:28+m]
        signals=raw[:,:28]
    return raw,cloth,z,signals[:,:7],signals[:,7:].reshape(1261,7,3),raw[:,-3*m:].reshape(1261,m,3)
def ref_path(d):return Path((d/'reference.txt').read_text().strip())
def baseline(d,k):
    src=ref_path(d)
    s=dict(np.load(src/(k+'.npz')))
    for name in ('pose','full'):
        s[name]=np.memmap(src/(k+'_'+name+'.bin'),'f','r').reshape(1261,-1,3)
    s['tracks']=dict(np.load(src/(k+'_tracks.npz')))
    return s
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def table(path,rows):
    with path.open('w') as f:
        w=csv.DictWriter(f,rows[0],lineterminator='\n')
        w.writeheader()
        for row in rows:
            w.writerow({k:round(float(v),7) if isinstance(v,(float,np.floating)) else v for k,v in row.items()})
def norm(x):return np.linalg.norm(x,axis=-1)
