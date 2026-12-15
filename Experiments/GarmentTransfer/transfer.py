from package import *
from concurrent.futures import ThreadPoolExecutor

def one(args):
    study,label,size,work=args
    case=work/label/str(size)
    seed=study/label
    assert (seed/str(size)/'panels/motion_m.npy').exists()
    case.mkdir(parents=True)
    (case/'panels').symlink_to(seed/str(size)/'panels')
    slot=work/label/'catalog'/str(size)
    index=compile_item(case,seed/'avatar',old/'drafts',size,slot)
    with np.load(slot/'placement.npz') as g,np.load(old/'cache'/str(size)/'placement.npz') as c:
        for k in c.files:
            if k not in ('positions_m','strain_ratio'):assert np.array_equal(g[k],c[k]),k
    print(label,size,index['contact'],flush=True)

def combine(folder):
    for mode in ('common','paths'):
        target=folder/mode
        target.mkdir()
        for size in ('32','34'):
            case=folder/size/mode
            for p in case.glob('*'):
                assert not (target/p.name).exists() or sha(target/p.name)==sha(p)
                (target/p.name).write_bytes(p.read_bytes())
        blender(folder,'body_'+mode,stock/'body.py',target,target,limit=600)
        with open(target/'SHA256SUMS','w') as f:
            for file in sorted(target.glob('*')):
                if file.name!='SHA256SUMS':print(sha(file),'',file.name,file=f)

if __name__=='__main__':
    study=Path(sys.argv[1]).resolve()
    work=fresh('Teagan_A_D_F_glide_transfer')
    print(work,flush=True)
    (work/'source.txt').write_text(str(study))
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(one,[(study,label,size,work) for label in 'DFA' for size in [32,34]]))
        list(pool.map(combine,[work/k for k in 'DFA']))
