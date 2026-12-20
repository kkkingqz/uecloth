"""Prepare independent poses, fitted skin and anchors for the length transfer study."""
from pathlib import Path
import sys,time
import numpy as np
from types import SimpleNamespace
from concurrent.futures import ProcessPoolExecutor
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent/'CloseFit'))
import model
from model import Model, fit, rigs, save, cap, column, unit, dot
from fit_surface import snapshot
from offsets import follow_skin
from feed import unpack

CLIPS={'raise':('arms_up',0,181),'bend':('bend',181,181),'flex':('elbow',362,181),
       'squat':('v06',543,96),'reach':('v06',0,294)}
KEYS={'W21':['raise','bend','reach'],'W44':['squat'],'W22':['flex']}


def fits(out):
    # V04.4 S/W21 has a repaired local return. Retain the original indexing.
    folder=out/'fit'
    folder.mkdir()
    for code in ['W21','W44']:
        for b in 'SBT':
            for name in ['press','none']:
                stem=f'{code}_{b}_{name}'
                src=fit/'fit'/(stem+'.npz')
                target=folder/src.name
                if stem.startswith('W21_S'):
                    z=dict(np.load(src))
                    with np.load(fit/'local'/(stem+'_return.npz')) as local:
                        for key in ('xyz_mm','held','free'):
                            z['return_'+key]=local[key]
                    np.savez(target,**z)
                else:
                    target.symlink_to(src.resolve())


def source(out,code,b,clip):
    model.fit=out
    m=Model('W44' if code=='W22' else code,b)
    key,start,n=CLIPS[clip]
    if key!='v06':
        _,ids,clips=unpack(out/'source',b)
        np.testing.assert_array_equal(m.reader.ids,ids)
        m.reader.folder=out/'stream'
        m.reader.data=m.reader.read('stream')
        np.testing.assert_array_equal(m.reader.data['m'][start:start+n],clips[key])
    return m,start,n


def calculate(job):
    out,code,b,clip=job
    ts=time.monotonic()
    folder=out/'tracks'/f'{code}_{b}_{clip}'
    folder.mkdir()
    m,start,n=source(out,code,b,clip)
    skin=np.lib.format.open_memmap(folder/'skin.npy','w+','<f4',(n,len(m.rest),3))
    matrices=m.reader.data['m'][start:start+n].copy()
    np.save(folder/'matrices.npy',matrices)
    if code!='W22':
        poses=np.lib.format.open_memmap(folder/'guide.npy','w+','<f4',(n,len(m.guide),3))
        added=np.empty_like(poses,subok=False)
    records=[]
    # Read the continuous V06 history also before the isolated quick squat.
    if clip=='squat':
        for step in range(start):
            shot=m.reader.data[step]
            x,d,_=m.reader.layers(shot)
            m.drive(SimpleNamespace(matrix_cm=shot['m'],step=step,reset=not step),x,d)
    for i,t in enumerate(matrices):
        pose=SimpleNamespace(matrix_cm=t,step=start+i,reset=not i and clip!='squat')
        x,d,_=m.reader.at(pose)
        if code=='W22':
            mat=t.astype(float)
            m.ins.v=np.ascontiguousarray(m.fix(m.shell@column(mat)*10,mat))
            ix=np.flatnonzero(np.any(d!=0,axis=1))
            x[ix]+=cap(d[ix],m.ins.distance(x[ix]))
            skin[i]=x
        else:
            k=m.drive(pose,x,d)
            body,_,row=snapshot(m,pose,x,d,k)[3]
            skin[i]=body
            poses[i]=follow_skin(m,pose,body,0.)
            added[i]=row["used"]*k["gain"]*(k['travel']-k['held'])*m.fade[:,None]*(m.follow@(k['up']*m.w[:,None]))
            records.append(dict(step=i,stream=pose.step,load=k['load'],travel=k['travel'],
                                carry=row['carry_mm'],rms_mm=row['core_dyn_mm'],volume=row['total_cc']))
    if records:
        save(folder/'history.csv',records)
        np.save(folder/'slide.npy',added)
    print(folder.name,n,round(time.monotonic()-ts,2),flush=True)


if __name__=='__main__':
    out=Path(sys.argv[1])
    fits(out)
    jobs=[(out,code,b,clip) for b in 'SBT' for code in KEYS for clip in KEYS[code]]
    with ProcessPoolExecutor(max_workers=6) as pool:
        list(pool.map(calculate,jobs))
