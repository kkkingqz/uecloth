"""Two diagnostics after initial fits. Follow a static pressure morph and check belt sections."""
from inputs import *
from measures import chain
from static_fit import describe,constrain
from interiors import inspect
import ctypes as ct
import csv


def repair(geo,x,p):
    locator=ct.CDLL(str(previous/'locate.so')).locate_pairs
    i=np.ctypeslib.ndpointer(np.int32,flags='C_CONTIGUOUS')
    d=np.ctypeslib.ndpointer(np.float64,flags='C_CONTIGUOUS')
    locator.argtypes=[ct.c_int,i,d,ct.c_int,i,d,ct.c_int,i]
    locator.restype=ct.c_int
    return inspect(locator,geo,x,p)[1]


def review(fit,dest):
    dest.mkdir()
    sections=[]
    follow=[]
    edits=[]
    for code in CODES:
        for b in 'SBT':
            g,info,r,x,s,geo,cap,y=load(code,b)
            work=g['work_ratio']
            with np.load(previous/'states'/f'{code}_{b}.npz') as old:
                ref=contour_lengths(sew_paths(g,info),old['cloth'][g['labels']])
            stem=f'{code}_{b}'
            with np.load(fit/(stem+'_none.npz')) as z:
                base=z['skin_mm']
                baseline=z['return_xyz_mm'] if 'return_xyz_mm' in z else None
            with np.load(fit/(stem+'_press.npz')) as z:
                skin=z['skin_mm']
                current=z['return_xyz_mm'] if 'return_xyz_mm' in z else None
            if code in ('W44','W49'):
                belt=contour_lengths(sew_paths(g,info),g['uv'])['belt']
                axis=1 if code=='W44' else 0
                for level,dz in [('waist',0.),('band',np.median(y[s,2])-float(r['waist_z'])*10)]:
                    plane=np.array([0.,r['bone_heads_cm'][0,1]*10,float(r['waist_z'])*10+dz])
                    cuts=[chain(v,geo.f,plane,np.array([0.,0.,1.]))[1]['hull_mm'] for v in (base,skin)]
                    sections.append(dict(code=code,body=b,level=level,dz_mm=dz,belt_mm=belt,
                               direction=['warp','weft'][axis],max_mm=belt*cap[0,axis],
                               hull_mm=cuts[0],compressed_hull_mm=cuts[1],
                               margin2_mm=belt*1.02-cuts[0]-4*np.pi,
                               compressed_margin2_mm=belt*1.02-cuts[1]-4*np.pi))
            if baseline is not None and current is not None and code in ('W44','W09','W21'):
                pos=Binding(geo,base,baseline).apply(skin)['bary']
                # Fade out before free regions. No permanent pins.
                prox=np.clip((15-abs(geo.closest(base,baseline)[0]))/10,0,1)
                target=baseline+(pos-baseline)*prox[:,None]
                q=geo.correct(skin,target,work)
                trace=[]
                matched=constrain(geo,skin,q,cap,trace)
                for method,v,body in [('bare',baseline,base),('press',current,skin),('follow',matched,skin)]:
                    row,payload=describe(g,info,geo,body,s,v,work,cap,ref)
                    follow.append(dict(code=code,body=b,method=method,move_mm=norm(v-baseline).mean(),**row))
                    if method=='follow':
                        np.savez_compressed(dest/(stem+'.npz'),**payload)
                print(stem,trace,flush=True)
            for name in ['none','press']:
                path=fit/(stem+'_'+name)
                with path.with_suffix('.csv').open() as stream:
                    first=next(csv.DictReader(stream))
                if first['ok']=='1' or float(first['peak_cap'])>1 or int(first['contact'])==0:
                    continue
                with np.load(path.with_suffix('.npz')) as z:
                    body=z['skin_mm']
                    q=repair(geo,body,z['open_xyz_mm'])
                    trace=[]
                    for step,v in [('repair',q),('bound',constrain(geo,body,q,cap,trace))]:
                        row,payload=describe(g,info,geo,body,s,v,work,cap,ref)
                        edits.append(dict(code=code,body=b,case=name,step=step,**row))
                        np.savez_compressed(dest/f'{stem}_{name}_{step}.npz',**payload)
                    print(stem,name,trace,flush=True)
    save(dest/'rings.csv',sections)
    save(dest/'follow.csv',follow)
    save(dest/'repair.csv',edits)


if __name__=='__main__':
    review(*map(Path,sys.argv[1:]))
