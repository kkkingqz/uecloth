"""Does rechecking the actual contact plane change the result for the 2% band?"""
from inputs import *
from static_fit import describe,constrain
from support import repair


def check(root):
    dest=root/'belt'
    dest.mkdir()
    rows=[]
    code,b='W44','T'
    g,info,r,x,s,geo,_,_=load(code,b)
    with np.load(previous/'states/W44_T.npz') as donor:
        ref=contour_lengths(sew_paths(g,info),donor['cloth'][g['labels']])
    for case in ['none','press']:
        with np.load(root/'fit'/f'W44_T_{case}.npz') as z:
            skin=z['skin_mm']
        with np.load(root/'local'/f'W44_T_{case}_open.npz') as z:
            work=z['work_ratio']
            cap=z['hard_ratio']
            y=z['xyz_mm']
        phase='open'
        for i in range(3):
            trace=[]
            # Reorient the separating planes on the actual skin from the previous estimate.
            target=repair(geo,skin,geo.correct(skin,y,cap if phase=='open' else work))
            y=constrain(geo,skin,target,cap,trace)
            row,payload=describe(g,info,geo,skin,s,y,work,cap,ref)
            ok=int(row['clear'] and row['peak_cap']<=1)
            rows.append(dict(code=code,body=b,case=case,step=phase,attempt=i+1,ok=ok,
                  status='+'.join(a[2] for a in trace) or 'unchanged',
                  level_mm=row['support_z']-float(r['waist_z'])*10,**row))
            np.savez_compressed(dest/f'{case}_{i+1}.npz',**payload)
            print(case,phase,i+1,ok,row['contact'],row['self'],row['inside'],row['peak_cap'],trace,flush=True)
            if ok and phase=='return':
                break
            if ok:
                phase='return'
            elif any(a[2] not in ('Solved','AlmostSolved') for a in trace):
                break
    save(dest/'belt.csv',rows)


if __name__=='__main__':
    check(Path(sys.argv[1]))
