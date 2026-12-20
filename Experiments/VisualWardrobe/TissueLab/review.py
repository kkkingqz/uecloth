"""Independent readback of V02.4 controller ranges, skinning and sampled contacts."""
import csv
import ctypes as ct
from pathlib import Path
import sys
import numpy as np

root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/'TissueMotion'),str(root/'Reserve')]
from observations import save, norm, rms, masks
from check_contacts import groups
from motion import read_body_mesh, compose, drive, skin_matrix, column, correction

methods=['spring','boost_direct','boost_shape']
presets=['off','quiet','base','strong','cap5']
sample=np.dtype([('frame','<i4'),('base','<f4',(68558,3)),('delta','<f4',(3,2,26767,3))])


def read(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def inspect(tests,src,editor,basis,previous,b,clip,lib):
    rig=dict(np.load(src/b/'rig.npz'))
    ids=np.load(basis/b/'basis.npz')['ids']
    guard=dict(np.load(src/b/'Reserve.npz'))
    w=dict(vertices_cm=guard['v']/10,indices=guard['indices'],weights=guard['weights'],labels=rig['labels'])
    shell=skin_matrix(w)
    fix=correction(guard['v'],rig)
    pts,bind,weights,_=read_body_mesh(editor,b)
    body=skin_matrix(dict(vertices_cm=pts,labels=rig['labels'],**weights))
    correct=correction(pts.astype(float)*10,rig,True)
    m=drive(np.load(src/b/'targets.npz')['m'],rig['parents'],compose(bind,rig['parents']))[0]
    old=np.load(previous/b/clip/'displacements.npy',mmap_mode='r')
    faces=np.ascontiguousarray(rig['faces'],'i')
    inner=np.ascontiguousarray(guard['f'],'i')
    group=groups(rig,faces)
    path=tests/f'{b}_{clip}.bin'
    samples=np.fromfile(path,dtype=sample)
    assert len(samples)==(6 if clip=='motion' else 5) and samples.nbytes==path.stat().st_size
    contacts=[]; pairs=[]
    for snap in samples:
        i=snap['frame']
        t=m[i]
        p=column(t)
        expected=correct(body@p*10,t)
        base=snap['base'].astype(float)*10
        skin_error=norm(base-expected)
        # Track both the full precision comparison and an independent read of the
        # same float32 input as UE. A straight elbow can cross V01.4's 1e-6 gate.
        packed=t.astype('<f4').astype(float)
        packed_base=correct(body@column(packed)*10,packed)
        packed_error=norm(base-packed_base)
        assert np.isfinite(base).all() and packed_error.max()<.01,packed_error.max()
        targets=np.repeat(base[None],6,axis=0)
        core=np.repeat(fix(shell@p*10,t)[None],6,axis=0)
        surface=targets.copy()
        surface[:,ids]+=snap['delta'].reshape(6,len(ids),3)*10
        totals=np.zeros((6,9),'i')
        ptr=ct.c_void_p
        f=lib.inspect
        f.argtypes=[ct.c_int]*3+[ptr,ptr,ct.c_int,ct.c_int,ptr,ptr,ptr,ptr,ptr]
        f.restype=None
        assert all(x.flags.c_contiguous for x in (faces,targets,inner,core,surface,group,totals))
        f(6,len(base),len(faces),faces.ctypes.data,targets.ctypes.data,core.shape[1],len(inner),
          inner.ctypes.data,core.ctypes.data,surface.ctypes.data,group.ctypes.data,totals.ctypes.data)
        for j,row in enumerate(totals):
            key=j//2
            match=snap['delta'][key,0]*10-old[i,[1,8,7][key]]
            contacts.append(dict(body=b,clip=clip,frame=i,method=methods[key],preset=['base','strong'][j%2],
                base_max_mm=skin_error.max(),packed_max_mm=packed_error.max(),replay_rms_mm=rms(match) if j%2==0 else '',
                replay_peak_mm=norm(match).max() if j%2==0 else '',
                target_self=row[0],skin_self=row[1],target_core=row[2],skin_core=row[3],
                new_self=row[6],new_hip=row[7],new_arm=row[8]))
    if clip=='motion':
        k,l=(165,186) if b=='S' else (172,193)
        np.testing.assert_allclose(m[k],m[l],atol=1.e-8)
        def at(frame):
            s,=samples[samples['frame']==frame]
            return s['delta']*10
        first,second=at(k),at(l)
        for zone,mask in masks(rig,ids).items():
            for j,name in enumerate(methods):
                for q,level in enumerate(['base','strong']):
                    a=first[j,q,mask,2].mean()
                    c=second[j,q,mask,2].mean()
                    pairs.append(dict(body=b,method=name,preset=level,zone=zone,frame_down=k,frame_up=l,
                                      down_z_mm=a,up_z_mm=c,swing_mm=a-c))
    return contacts,pairs


def ranges(folder,b,clip):
    rows=read(folder/f'{b}_{clip}.csv')
    n=531 if clip=='roll' else (437 if b=='S' else 318)
    assert len(rows)==n*15
    result=[]
    for j,method in enumerate(methods):
        for k,name in enumerate(presets):
            part=rows[j*5+k::15]
            assert all((int(r['frame']),int(r['mode']),int(r['preset']))==(i,j,k) for i,r in enumerate(part))
            peaks=np.array([float(r['peak_mm']) for r in part])
            assert np.isfinite(peaks).all() and peaks.max()<=(0 if not k else 5.001 if k==4 else 100.001)
            result.append(dict(body=b,clip=clip,method=method,preset=name,frames=n,
                max_mm=peaks.max(),frame=peaks.argmax(),capped_frames=sum(peaks>=(4.999 if k==4 else 99.999)),
                **{key:max(float(r[key]) for r in part) for key in list(part[0])[5:]}))
    return result


if __name__=='__main__':
    tests,out,editor,motion,roll,basis,previous=map(Path,sys.argv[1:])
    lib=ct.CDLL(str(out/'contacts.so'))
    controls=read(tests/'independence.csv')
    assert len(set((r['control'],r['zone']) for r in controls))==81
    assert all(float(r['change_mm'])>0 and float(r['other_mm'])==0 for r in controls)
    save(out/'independence.csv',controls)
    stats=[]; contacts=[]; pairs=[]
    for b in 'SBT':
        for clip,source in [('motion',motion),('roll',roll)]:
            stats.extend(ranges(tests,b,clip))
            g,p=inspect(tests,source,editor,basis,previous,b,clip,lib)
            contacts.extend(g)
            pairs.extend(p)
            print(b,clip,len(g),flush=True)
    save(out/'ranges.csv',stats)
    save(out/'contacts.csv',contacts)
    save(out/'pairs.csv',pairs)
