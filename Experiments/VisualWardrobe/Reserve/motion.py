"""Compare original SF7 targets with UE-weighted dense skin and one joint correction."""
import ctypes as ct
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'BodyVariants'))
from compare import CLIPS, ORDER, read_mesh, skin_matrix, column, compose, drive, table
from scipy.sparse import csr_matrix

MODES=('sf7','ue','ue_knees','ue_all','ue_skin','combined')
COUNTS=('reserve_self','skin_reserve','core_reserve','core_self','skin_self','knee_self',
        'forearm_self','bad_shell_winding','bad_core_winding','ambiguous')


def read_body_mesh(ue,b):
    # V01.4 profiles use native independent meshes. V01.3 keeps the shared morph control.
    if (ue/'profiles.txt').is_file():
        if b not in (ue/'profiles.txt').read_text().splitlines():
            raise ValueError('unknown editor input')
        pts,ref,weights,pick=read_mesh(ue/b/'mesh.bin')
        index=0
    else:
        pts,ref,weights,pick=read_mesh(ue/'shared.bin',True)
        index=ORDER.index(b)
    return pts[index],ref[index],weights,pick


def regions(points,rig):
    j=dict(zip(rig['labels'],rig['bone_heads_cm']*10))
    masks={}
    for side in ('.L','.R'):
        knee=j['lowerleg01'+side]
        masks['knee'+side]=np.linalg.norm(points-knee,axis=1)<115
        a=j['lowerarm01'+side]
        arm=j['wrist'+side]-a
        u=(points-a)@arm/(arm@arm)
        masks['forearm'+side]=(np.linalg.norm(points-a-u[:,None]*arm,axis=1)<85)&(u>=0)&(u<=1)
    return masks


def knee_weights(points,rig):
    # Same posterior blend as SF7 RepeatedMotion/joints.py, in rest mm.
    def ease(x):
        t=x.clip(0,1)
        return t*t*(3-2*t)
    for sign,side in [(1,'.L'),(-1,'.R')]:
        lower=list(rig['labels']).index('lowerleg01'+side)
        upper=list(rig['labels']).index('upperleg02'+side)
        _,y,h=(points-rig['bone_heads_cm'][lower]*10).T
        ids=np.flatnonzero((points[:,0]*sign>0)&(abs(h)<145)&(y>0))
        w=ease((1-h[ids]/110)*.5)
        mix=ease(y[ids]/50)*ease((145-abs(h[ids]))/30)
        yield ids,upper,lower,w,mix


def elbow_weights(x,rig):
    def unit(v):
        return v/np.linalg.norm(v)
    def ease(t):
        x=t.clip(0,1)
        return x*x*(3-2*x)
    for side in ('.L','.R'):
        ids=[list(rig['labels']).index(k+side) for k in ('upperarm01','lowerarm01','wrist')]
        shoulder,elbow,wrist=rig['bone_heads_cm'][ids]*10
        a,b=unit(elbow-shoulder),unit(wrist-elbow)
        length=min(np.linalg.norm(shoulder-elbow),np.linalg.norm(wrist-elbow))
        rel=x-elbow
        axial=rel@unit(a+b)
        inner=rel@unit(b-a)
        radius=np.linalg.norm(rel,axis=1)
        blend=ease((.61*length-radius)/(.18*length))*ease((inner+8)/33)
        active=np.flatnonzero(blend>0)
        amount=ease(.5+.5*axial[active]/(.46*length))
        yield active,list(rig['labels']).index('upperarm02'+side),ids[1],amount,blend[active]


def correction(points,rig,arm=False):
    terms=list(knee_weights(points,rig))
    if arm:
        terms.extend((ids,upper,lower,w,mix*.94)
                     for ids,upper,lower,w,mix in elbow_weights(points,rig))
    def apply(v,t):
        for ids,upper,lower,w,mix in terms:
            if np.abs(t[upper]-t[lower]).max()<=1e-6:
                continue
            p=np.c_[points[ids],np.ones(len(ids))*10]
            target=(p@t[upper].T)*(1-w[:,None])+(p@t[lower].T)*w[:,None]
            v[ids]+=(target-v[ids])*mix[:,None]
        return v
    return apply


class Audit:
    def __init__(self,root,dense,reserve,core,rig):
        lib=ct.CDLL(str((root/'check.so').resolve()))
        self.lib=lib
        ptr=ct.c_void_p
        lib.setup.argtypes=[ct.c_int,ptr]*3
        lib.setup.restype=ptr
        lib.destroy.argtypes=[ptr]
        lib.destroy.restype=lib.measure.restype=None
        lib.measure.argtypes=[ptr,ptr,ct.c_int,ptr,ct.c_int,ptr,ptr,ptr,ptr,ptr]
        args=[]
        for f in (dense['faces'],reserve['f'],core['minimum_faces']):
            a=np.ascontiguousarray(f,dtype='i')
            args.extend([len(a),ct.c_void_p(a.ctypes.data)])
            args[-1].owner=a
        self.ctx=lib.setup(*args)
        self.zones=np.zeros(len(dense['vertices_cm']),'i')
        for key,mask in regions(dense['vertices_cm']*10,rig).items():
            self.zones[mask]|=1 if key.startswith('knee') else 2
        self.masks=regions(reserve['v'],rig)
        self.gap=np.empty(len(reserve['v'])+len(core['minimum_mm']))

    def test(self,skin,shell,core):
        counts=np.zeros(len(COUNTS),'i')
        quality=np.zeros(2)
        assert all(x.flags.c_contiguous and x.dtype==np.float64 for x in (skin,shell,core))
        self.lib.measure(self.ctx,skin.ctypes.data,len(shell),shell.ctypes.data,len(core),core.ctypes.data,
                         self.zones.ctypes.data,self.gap.ctypes.data,counts.ctypes.data,quality.ctypes.data)
        assert np.isfinite(self.gap).all() and np.isfinite(quality).all() and not counts[-1]
        v=self.gap[:len(shell)]
        return dict(zip(COUNTS,counts),skin_gap_mm=v.min(),shell_vertex=v.argmin(),
                    core_gap_mm=self.gap[len(shell):].min(),min_area_mm2=quality[0],litres=quality[1],
                    **{k+'_mm':v[mask].min() for k,mask in self.masks.items()})


def run(src,ue,root,b,mode,limit=0):
    assert mode in MODES
    start=time.monotonic()
    folder=src/b
    rig=dict(np.load(folder/'topology.npz'),**dict(np.load(folder/'neutral.npz')))
    dense=dict(np.load(folder/'dense.npz'))
    reserve=dict(np.load(root/b/'Reserve.npz'))
    core=dict(np.load(root/b/'bound.npz'))
    np.testing.assert_array_equal(reserve['labels'],rig['labels'])
    def transform(v,w):
        return skin_matrix(dict(vertices_cm=v,indices=w['indices'],weights=w['weights'],labels=rig['labels']))
    body=transform(rig['vertices_cm'],rig)
    shell=transform(reserve['v']/10,reserve)
    inner=transform(core['minimum_mm']/10,dict(indices=core['minimum_indices'],weights=core['minimum_weights']))
    s=np.load(src/'stencil.npz')
    refine=csr_matrix((s['weight'],s['ids'],s['start']),shape=(len(dense['vertices_cm']),len(rig['vertices_cm'])))
    rest=rig['vertices_cm']*10
    if mode!='sf7':
        pts,ref,weights,_=read_body_mesh(ue,b)
        rest=pts.astype(float)*10
        binding=compose(ref,rig['parents'])
        body=transform(rest/10,weights)
    correct=correction(rest,rig,mode=='combined')
    guard=correction(reserve['v'],rig)
    center=correction(core['minimum_mm'],rig)
    audit=Audit(root,dense,reserve,core,rig)
    cache={}
    rows=[]
    for key in CLIPS:
        track=np.load(folder/f'{key}.npz')['transform_cm']
        motion=track if mode=='sf7' else drive(track,rig['parents'],binding)[0]
        for frame,t in enumerate(motion):
            token=t.tobytes()
            if token not in cache:
                p=column(t)
                skin=(body@p)*10
                r=(shell@p)*10
                c=(inner@p)*10
                if mode!='ue':
                    skin=correct(skin,t)
                    if mode!='ue_skin':
                        r=guard(r,t)
                    if mode in ('ue_all','combined'):
                        c=center(c,t)
                if mode=='sf7':
                    skin=refine@skin
                cache[token]=audit.test(skin,r,c)
            rows.append(dict(body=b,mode=mode,clip=key,frame=frame,**cache[token]))
            if limit and len(cache)>=limit:
                break
        print(b,mode,key,len(cache),len(rows),round(time.monotonic()-start,2),flush=True)
        if limit and len(cache)>=limit:
            break
    audit.lib.destroy(audit.ctx)
    if not limit:
        assert len(rows)==1931
        table(root/b/f'{mode}.csv',rows)
    else:
        print(rows[0],rows[-1])


if __name__=='__main__':
    run(*map(Path,sys.argv[1:4]),*sys.argv[4:6],int(sys.argv[6]) if len(sys.argv)>6 else 0)
