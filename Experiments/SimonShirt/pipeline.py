"""Three cold builds per closure state, common Teagan control and the same animation caches."""
from study import *
import numpy as np
import csv
sys.path.insert(0,str(c.root/'Experiments/GarmentMotion'))
from prepare import write,make,unit

styles=('closed','relaxed','open','teagan')
def compile_item(d,style,cache):
    is_simon=style!='teagan'
    src=d/'scripts' if is_simon else c.fit
    pattern=c.old/'drafts'/('simon34.json' if is_simon else 'teagan34.json')
    base=d/'assembled'
    common=d/'common'
    paths=d/'paths'
    for folder in base,common,paths:folder.mkdir()
    av=c.old/'avatar'
    (base/'avatar').symlink_to(av,target_is_directory=True)
    c.blender(d,'join',transfer/'join.py',av,pattern,d/'panels',base,src,34)
    with np.load(base/'surfaces/34_continuous_120.npz') as surface:
        print(d.name,'body',len(surface['body_hits']),'self',len(surface['crossing']),flush=True)
    # The upper-body motion code consumes front/back/left/right logical groups.
    edits=[('for s in (32,34):','for s in (34,):')]
    if is_simon:
        edits.append(('    assert sum(n for _,n in pieces)==len(tri)', '''    assert len(pieces)==10
    pieces=[np.sum(pieces[l:r],axis=0).tolist() for l,r in [(0,2),(2,6),(6,8),(8,10)]]
    assert sum(n for _,n in pieces)==len(tri)'''))
    adapt(c.stock/'prepare.py',d/'bind.py',edits)
    c.blender(d,'bind',d/'bind.py',base,common)
    c.specialize(c.hybrid/'cache.py',d/'bake.py','for size in (32,34):','for size in (34,):')
    c.blender(d,'bake',d/'bake.py',common,av,paths,'pose')
    begin=time.monotonic()
    for name in ['common.bin','paths.bin']:
        assert c.sha(paths/name)==c.sha(Path((cache/'sources.txt').read_text().splitlines()[0])/name)
    sk=np.load(paths/'skeleton.npz')
    names=sk['labels'].tolist()
    upper,lower,wrist=[names.index(k) for k in ('upperarm01.L','lowerarm01.L','wrist.L')]
    a,e,w=sk['heads'][[upper,lower,wrist]]
    u,v=unit(e-a),unit(w-e)
    desc=np.zeros(len(names),bool)
    for i,p in enumerate(np.load(av/'topology.npz')['parents']):desc[i]=i==lower or (p>=0 and desc[p])
    curves,perf=make(paths,paths,34,sk,lower,desc,unit(np.cross(u,v)),e,np.arccos(u@v))
    write(paths/'pose.csv',curves)
    shutil.copy(cache/'arm.bin',paths/'arm.bin')
    g=np.load(paths/'34.npz')
    # Exact contact input from the stage-five format. Body topology and capacity are identical.
    with (cache/'34_contact.bin').open('rb') as old:
        N,nf,ne,_=np.fromfile(old,'i',4)
        assert N==len(sk['body'])
        skin=old.read((N+3*nf+2*ne)*4)
    uv=g['uv'][g['panels']]
    with (paths/'34_contact.bin').open('wb') as file:
        np.array([N,nf,ne,len(g['tri'])],'i').tofile(file)
        file.write(skin)
        np.asarray(g['tri'],'i').tofile(file)
        np.asarray(np.linalg.inv(uv[:,1:]-uv[:,:1]),'f').tofile(file)
    p=base/'cache/34'
    spec=json.loads((p/'index.json').read_text())
    if is_simon:
        np.savez(paths/'front.npz',**{k:g['idx'][np.array(spec['simulation']['dims_mm'][k])] for k in ['center','snap']})
    names=['34.bin','34.npz','34_budget.bin','34_contact.bin','34_lines.npy','pose.csv']
    if is_simon:names.append('front.npz')
    products=[paths/n for n in names]+[p/'placement.npz',p/'index.json']
    digest={str(f.relative_to(d)):c.sha(f) for f in products}
    meta=dict(style=style,pattern=c.sha(pattern),bytes=sum(f.stat().st_size for f in products),sha256=digest)
    (d/'item.json').write_text(json.dumps(meta,indent=2))
    c.record(d,'item',time.monotonic()-begin,0,0)
    verify(d)
def verify(d):
    start=time.monotonic()
    meta=json.loads((d/'item.json').read_text())
    for f,h in meta['sha256'].items():assert c.sha(d/f)==h
    with np.load(d/'assembled/cache/34/placement.npz') as a:
        i,j=a['edge'].T
        rest=a['rest_mm']; x=a['positions_m']
        assert np.array_equal(np.linalg.norm(rest[i]-rest[j],axis=1),a['rest_length_mm'])
        assert np.array_equal(np.linalg.norm(x[i]-x[j],axis=1)*1000/a['rest_length_mm'],a['strain_ratio'])
    with np.load(d/'paths/34.npz') as s:
        assert np.array_equal(s['uv'],rest*.1)
        assert np.array_equal(s['idx'][s['panels']],s['tri'])
        tri=s['tri']
        assert len(np.unique(np.vstack([tri[:,[k,k-1]] for k in range(3)]),axis=0))==3*len(tri)
    return time.monotonic()-start
def batch(cache,previous=None):
    root=c.fresh('Simon_34_closure_states_and_Teagan_control')
    print(root,flush=True)
    marks=draft(root)
    completed={}
    if previous:
        assert c.sha(previous/'markers.json')==c.sha(root/'markers.json')
        assert c.sha(previous/'series.md')==c.sha(root/'series.md')
        (root/'continued.txt').write_text(str(previous))
        for row in csv.DictReader((previous/'ready.csv').open()):
            name=row['item']+'_'+row['rep']
            assert row['status']=='done' and name not in completed
            verify(previous/name)
            shutil.copytree(previous/name,root/name,symlinks=True)
            completed[name]=row
    def build(params):
        n,style=params
        d=root/f'{style}_{n}'
        if d.name in completed:return completed[d.name]
        begin=time.monotonic()
        print('start',d.name,flush=True)
        try:
            if style=='teagan':c.dress(d,c.old/'avatar',c.old/'drafts',34)
            else:trial(d,style,marks)
            compile_item(d,style,cache)
            elapsed=time.monotonic()-begin
            status='done'
        except Exception as exc:
            import traceback
            d.mkdir(exist_ok=True)
            (d/'error.log').write_text(traceback.format_exc())
            print('error',str(exc),flush=True)
            elapsed=time.monotonic()-begin
            status='failed'
        print(d.name,status,elapsed,flush=True)
        return dict(item=style,rep=n,seconds=elapsed,status=status)
    with ThreadPoolExecutor(3) as pool:
        rows=list(pool.map(build,[(n,style) for n in (1,2,3) for style in styles]))
    write(root/'runs.csv',rows)
    assert all(r['status']=='done' for r in rows)
if __name__=='__main__':batch(*map(Path,sys.argv[1:]))
