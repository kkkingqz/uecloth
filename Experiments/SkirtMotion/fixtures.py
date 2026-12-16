"""Repeat the selected placements and export the moving T2 fixture from the verified cache."""
from placement import *
sys.path.insert(0,'Experiments/GarmentRelease')
from prepare import fixture
op=sys.argv[1]
d,src,ref=map(Path,sys.argv[2:5])
rows={r['key']:r for r in csv.DictReader((src/'placement.csv').open()) if r['material']=='stretch' and int(r['ok'])}
bodies={r['id']:r for r in csv.DictReader((src/'bodies.csv').open())}
tests={}
for k in (ref/'figures.txt').read_text().splitlines():
    for size in sizes:
        keys=[style+str(size)+'_'+k for style in styles]
        if all(key in rows for key in keys):
            for key in keys:tests[key]=(key,'moving')
            break
for style in styles:
    key=style+'82_A'
    if key in rows:tests[key]=(key,'moving')
if 'narrow70_A' in rows:tests['low70_A']=('narrow70_A','twostep')
if op=='supported':
    tests={k:(k,'spacer') for k in tests if k.startswith(('narrow70','flare70'))}
if op=='solo':
    tests={'narrow70_A':('narrow70_A','moving')}
selected=[];manifest=[];lines=[]
for key,(base,action) in tests.items():
    r=rows[base]
    k=base[-1]
    item=bodies[k].copy()
    style=base.split('_')[0]
    fixed=src/(style+'_stretch.npz')
    p=src/(base+'_stretch.npy')
    assert sha(fixed)==r['pattern_sha256'] and sha(p)==r['sha256']
    scene=avatar(item)
    m,result=fit(src,scene,dict(np.load(fixed)),guide(scene[2],scene[3]))
    assert result['ok'] and np.array_equal(m,np.load(p))
    pattern_path=src/(style+'.json')
    temp=d/(key+'.npz')
    np.savez(temp,welded_m=np.load(p))
    item.update(case=key,garment=r['style'],size=r['size'],mode='motion',closure='sewn',pattern=str(pattern_path),
                pattern_sha256=sha(pattern_path),position_file=str(temp),file_sha256=sha(temp),
                fixed_file=str(fixed),fixed_sha256=sha(fixed),waist_z=scene[3],action=action,
                source_sha=sha(p),repeat_ms=result['search_ms'])
    name=fixture(d,item)
    for ext in ('.bin','.skin'):(d/(name+ext)).rename(d/(key+ext))
    (d/(key+'.input')).symlink_to(ref/(k+'.input'))
    if op=='supported':
        x=np.fromfile(d/(key+'.bin'),'f',3*len(m),offset=16).reshape(-1,3)
        s=np.load(ref/(k+'.npz'))
        pose=np.memmap(ref/(k+'_pose.bin'),'f','r').reshape(1261,-1,3)
        delta=x[:N,None,:]-s['rest'][None,:,:]
        dd=(delta*delta).sum(-1)
        ids=np.argsort(dd,axis=1)[:,:6]
        w=1/(.01+np.take_along_axis(dd,ids,axis=1))
        w/=w.sum(1,keepdims=True)
        ref_top=np.einsum('ij,tijk->tik',w,pose[:,ids,:])
        anchors=np.zeros((1261,len(x),3),'f')
        anchors[:,:N]=x[:N]+ref_top-ref_top[:1]
        assert np.array_equal(anchors[0,:N],x[:N])
        with (d/(key+'.spacer')).open('wb') as file:
            (np.arange(len(x))<N).astype('f').tofile(file)
            anchors.tofile(file)
    selected.append(item)
    print(key,action,sha(d/(key+'.bin')),flush=True)
for rep in (1,2,3):
    for key,(base,action) in tests.items():
        label=key+'_moving_'+str(rep)
        lines.append(f'{key}|1|{label}|{action}')
        manifest.append(dict(key=key,base=base,rep=rep,label=label,action=action,source=''))
(d/'cases.txt').write_text('\n'.join(lines)+'\n')
(d/'reference.txt').write_text(str(ref)+'\n')
table(d/'selected.csv',selected)
table(d/'manifest.csv',manifest)
