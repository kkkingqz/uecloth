"""Local belt prescription and return from the repaired geometric candidates."""
from inputs import *
from static_fit import constrain,describe
from support import repair
from concurrent.futures import ProcessPoolExecutor


def one(args):
    dest,b=args
    fit=dest.parent/'fit'
    support=dest.parent/'support'
    rows=[]
    for code in ['W44']+({'S':['W21'],'B':['W30'],'T':[]}[b]):
        g,info,r,x,s,geo,cap,y=load(code,b)
        work=g['work_ratio'].copy()
        with np.load(previous/'states'/f'{code}_{b}.npz') as old:
            ref=contour_lengths(sew_paths(g,info),old['cloth'][g['labels']])
        for name in ['none','press']:
            slug=f'{code}_{b}_{name}'
            with np.load(fit/(slug+'.npz')) as z:
                skin=z['skin_mm']
                if code=='W44':
                    # Only the waistband changes. Starting belt elevation is unconstrained.
                    mask=g['panel'][g['face_uv'][:,0]]=='waistband'
                    assert mask.any()
                    work[mask]=1.01
                    cap[mask]=1.02
                    p=z['return_xyz_mm'] if name=='none' else np.load(support/f'{code}_{b}.npz')['xyz_mm']
                else:
                    p=np.load(support/(slug+'_bound.npz'))['xyz_mm']
                    if (strain(g,p)>cap).any() or geo.pairs(skin,[p])[0,:2].any():
                        continue
            def audit(v,step,trace):
                row,payload=describe(g,info,geo,skin,s,v,work,cap,ref)
                ok=int(row['clear'] and row['peak_cap']<=1)
                rows.append(dict(code=code,body=b,case=name,step=step,ok=ok,
                        solver='+'.join(a[2] for a in trace) or 'unchanged',
                        from_waist_mm=row['support_z']-float(r['waist_z'])*10,**row))
                np.savez_compressed(dest/f'{slug}_{step}.npz',work_ratio=work,hard_ratio=cap,**payload)
                print(slug,step,ok,row['contact'],row['peak_cap'],trace,flush=True)
                return ok
            trace=[]
            opened=constrain(geo,skin,p,cap,trace)
            if not audit(opened,'open',trace):
                continue
            adjusted=geo.correct(skin,opened,work)
            trace=[]
            back=constrain(geo,skin,repair(geo,skin,adjusted),cap,trace)
            audit(back,'return',trace)
    return rows


if __name__=='__main__':
    dest=Path(sys.argv[1])
    dest.mkdir()
    with ProcessPoolExecutor(3) as pool:
        save(dest/'local.csv',[r for rows in pool.map(one,[(dest,b) for b in 'SBT']) for r in rows])
