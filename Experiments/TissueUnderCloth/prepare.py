from pathlib import Path
import numpy as np
import csv,hashlib,sys,shutil
ids='ABHNLOT'
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def band(s,key):
    x=s['rest']
    a=s['active']
    z=np.zeros(len(x),'i')
    co=np.full(len(x),999.,'f')
    # Assign trunk rings by height, bilateral limbs by their own skeleton axes.
    labels=s['labels']
    bone=labels[s['indices'][np.arange(len(x)),s['weights'].argmax(1)]]
    for i,name in enumerate(bone):
        if name.startswith(('spine','pelvis')):
            z[i]=1 if x[i,2]>(x[s['marks'][0],2]+x[s['marks'][2],2])/2 else 2
            co[i]=x[i,2]-x[s['marks'][0 if z[i]==1 else 2],2]
    for j,prefix in enumerate(['arm','arm','leg','leg']):
        side='.'+('L' if j%2==0 else 'R')
        v=np.char.startswith(bone,'upper'+prefix)&np.char.endswith(bone,side)
        h,b=[s['heads'][list(labels).index(p+prefix+'01'+side)] for p in ['upper','lower']]
        axis=(h-b)/np.linalg.norm(h-b)
        z[v]=3+j
        co[v]=(x[v]-x[s['marks'][j+3]])@axis
    assert np.all(z[s['marks']]==[1,1,2,3,4,5,6])
    cap=np.choose(z,[0,.65,.65,.46,.46,.65,.65]).astype('f')
    f=s['faces']
    f=f[(cap[f]>0).any(1)]
    edges=np.unique(np.vstack([f[:,[i,i-1]] for i in range(3)]),axis=0)
    edges=np.unique(np.vstack([edges,edges[:,::-1]]),axis=0)
    with key.with_suffix('.skin').open('wb') as file:
        for v in [np.int32([len(x),len(f),len(edges),1]),cap,cap,np.int32(f),np.int32(edges),np.int32([0,1,2]),np.zeros(4,'f')]:v.tofile(file)
    with key.with_suffix('.band').open('wb') as file:
        z.tofile(file);co.tofile(file)
def prepare(src,ref,d,op):
    lookup={r['case']:r for r in csv.DictReader((src/'selected.csv').open()) if r['mode']=='search'}
    selected=[]
    for k in ids:
        for size in ([32,34] if op=='cloth' else [32]):
            case=f'teagan{size}_{k}'
            r=lookup[case]
            selected.append(r)
            for p,h in [(Path(r['avatar'])/'A.npz','body_sha256'),(Path(r['avatar'])/'topology.npz','topology_sha256'),
                        (r['fixed_file'],'fixed_sha256'),(r['position_file'],'file_sha256')]:
                assert sha(p)==r[h]
            key=d/case
            shutil.copy(src/(case+'_search.bin'),key.with_suffix('.bin'))
            shutil.copy(ref/(k+'.input'),key.with_suffix('.input'))
            if op=='cloth':shutil.copy(src/(case+'_search.skin'),key.with_suffix('.skin'))
            else:band(dict(np.load(ref/(k+'.npz'))),key)
    jobs=[]
    for rep in range(1,4):
        for r in selected:
            for mode in (['moving'] if op=='cloth' else ['openband','sliding']):
                key=r['case']
                jobs.append(f'{key}|1|{key}_{mode}_{rep}|{mode}')
    assert len(jobs)==42
    (d/'cases.txt').write_text('\n'.join(jobs)+'\n')
    with (d/'selected.csv').open('w') as file:
        w=csv.DictWriter(file,selected[0],lineterminator='\n')
        w.writeheader()
        w.writerows(selected)
    for n in ('trajectory.csv','settings.json','markers.csv'):shutil.copy(ref/n,d)
    (d/'reference.txt').write_text(str(ref)+'\n')
if __name__=='__main__':prepare(*map(Path,sys.argv[1:4]),sys.argv[4])
