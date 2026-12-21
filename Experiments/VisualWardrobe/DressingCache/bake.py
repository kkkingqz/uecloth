"""Build pose-independent data from the unloaded and loaded static L placements."""
import sys
import time
import json
import tempfile
from pathlib import Path
import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from package_io import Writer,store_maps,CODES,SETS
from model import Model,rigs,patterns,item,lab,smooth,Geometry,previous
sys.path.insert(0,str(lab))
from OutfitContact.prepare import combine
from OutfitContact.cover import Cover
from inputs import basis,strain
from axial_room import collider
from envelope import project
from FitCapacity.support import repair

class Static(Model):
    def __init__(self,folder,code,rig,guard):
        self.key=code+'_B'
        self.b='B'
        self.g,self.info=item(patterns,code)
        self.n,self.p=[dict(np.load(folder/f'{self.key}_{s}.npz')) for s in ('none','press')]
        self.attach_geometry(rig,guard)
        self.bind_static(rig)

def masks(m,code):
    g=m.g
    n=len(m.guide)
    if code=='W09':
        return np.ones(n,bool),np.zeros(n,'f')
    shirt=code=='W21'
    anchor=g['support_distance_mm']<=25 if shirt else np.isin(np.arange(n),m.info['supports']['waistband'])
    pin=anchor|(m.held&(g['height_mm']<=(260. if shirt else 40.)))
    graph=csr_matrix((g['rest']*1000,g['edges'].T),shape=(n,n))
    path=dijkstra(graph,directed=False,indices=np.flatnonzero(pin),min_only=True)
    assert np.isfinite(path).all()
    return pin,smooth(path/(18. if shirt else 40.)).astype('f')

def export(writer,m,code,rig):
    # Pattern metric and material never come from the dressed coordinates.
    info=m.info
    fabric,=info['materials'].values()
    props=dict(fabric['chaos'])
    if code!='W09':
        props.update(damping=.08,friction=.35,thickness_mm=2.2)
    writer.add('item_'+code,dict(**m.g,material=json.dumps(props,sort_keys=True),
                supports=json.dumps(info['supports'],sort_keys=True),hard_ratio=m.envelope))
    pin,blend=masks(m,code)
    ids,faces=collider(code,'B',rig)
    fit=dict(pin=pin,blend=blend,collider=ids,collider_faces=faces,
             loaded=m.p['return_xyz_mm'],unloaded=m.guide,load_ids=m.ids,load=m.w,
             delta_mm=m.p['delta_mm'],room_mm=m.depth,inward_mm=m.press,
             held=m.held,dist=m.dist,fade=m.fade,rel=m.rel,ax=m.ax,t0=m.t0)
    store_maps(m,fit)
    writer.add('fit_'+code,fit)

def outfit(models,uid,rig):
    codes=uid.split('_')
    outer=models[codes[-1]]
    base=outer.rest
    top=models['W09']
    parts={}
    if len(codes)==1:
        x=outer.p['skin_mm']
        parts[uid]=outer.p['return_xyz_mm']
    else:
        assert np.array_equal(base,top.rest)
        x,_=combine(outer,top,base,outer.p['skin_mm'],top.p['skin_mm'])
        q=top.p['return_xyz_mm']+top.bind@(x-top.p['skin_mm'])
        q=top.geo.correct(x,q,top.warp)
        parts['W09']=project(top.geo,x,q,top.envelope,[])
        env=np.vstack([x,parts['W09']])
        geo=Geometry(previous/'geometry.so',np.vstack([outer.f,top.geo.t+len(x)]),outer.g)
        y=outer.p['return_xyz_mm']+outer.bind@(x-outer.p['skin_mm'])
        y=geo.correct(env,y,outer.warp)
        if codes[-1]=='W44':
            cover=Cover(rig,parts['W09'])(x,parts['W09'])
            y=outer.geo.correct(cover,y,outer.warp)
        v=project(geo,env,y,outer.envelope,[])
        # Positive gaps at particles can hide a triangle crossing the inner layer.
        before=geo.pairs(env,[v])[0]
        if before[0]:
            moved=repair(geo,env,v)
            fixed=project(geo,env,moved,outer.envelope,[])
            print('layer repair',uid,'pairs',int(before[0]),'peak_mm',
                  float(np.linalg.norm(fixed-v,axis=1).max()),flush=True)
            v=fixed
        if geo.pairs(env,[v])[0,:2].any():
            raise ValueError('unresolved layer contact '+uid)
        parts[codes[-1]]=v
    ids=np.flatnonzero(np.any(x!=base,axis=1))
    data=dict(ids=ids,delta_mm=x[ids]-base[ids])
    if uid=='W09_W44':
        data['collider_mm']=cover[collider('W44','B',rig)[0]]
    for k in codes:
        data[k+'_offset_mm']=parts[k]-models[k].bind@x
    return x,parts,data

def bake(folder,target,recipe):
    rig=dict(np.load(rigs/'B/rig.npz'))
    guard=dict(np.load(rigs/'B/Reserve.npz'))
    gravity=dict(np.load(basis/'B/basis.npz'))
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        path=Path(tmp)/'cache'
        path.mkdir()
        writer=Writer(path)
        models={}
        for code in CODES:
            t=time.monotonic()
            m=models[code]=Static(folder,code,rig,guard)
            export(writer,m,code,rig)
            print('bind',code,len(m.guide),round(time.monotonic()-t,3),flush=True)
        writer.add('body',dict(**rig,**{'guard_'+k:v for k,v in guard.items()},
                     **{'gravity_'+k:v for k,v in gravity.items()},stand_mm=m.rest))
        for uid in SETS:
            t=time.monotonic()
            x,parts,data=outfit(models,uid,rig)
            writer.add('set_'+uid,data)
            for k,y in parts.items():
                m=models[k]
                pairs=m.geo.pairs(x,[y])[0]
                ratio=np.max(strain(m.g,y)/m.envelope)
                if pairs[:2].any() or not ratio<=1.:
                    raise ValueError('invalid static placement '+uid+'/'+k)
                print(uid,k,'pairs',pairs,'ratio',ratio,
                      'seconds',round(time.monotonic()-t,3),flush=True)
        writer.finish(recipe)
        path.rename(target)

if __name__=='__main__':
    bake(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3])
