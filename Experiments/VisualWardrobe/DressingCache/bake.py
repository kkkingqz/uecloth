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
    def __init__(self,folder,code,rig,guard,body='B',resources=patterns):
        self.key=code+'_'+body
        self.b=body
        self.g,self.info=item(resources,code)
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

def export(writer,m,code,rig,prepared=None):
    # Pattern metric and material never come from the dressed coordinates.
    info=m.info
    fabric,=info['materials'].values()
    props=dict(fabric['chaos'])
    if code!='W09':
        props.update(damping=.08,friction=.35,thickness_mm=2.2)
    writer.add('item_'+code,dict(**m.g,material=json.dumps(props,sort_keys=True),
                supports=json.dumps(info['supports'],sort_keys=True),hard_ratio=m.envelope))
    pin,blend=masks(m,code)
    if code=='W09' and m.b!='B':
        # Entirely kinematic. S and T never supplied an unused W09 collider.
        ids,faces=np.empty(0,'i'),np.empty(0,'i')
    elif prepared is not None:
        # UE1.3 search radius, evaluated only in the neutral placement.
        from scipy.spatial import cKDTree
        with np.load(prepared/m.b/'topology.npz') as top:
            tri=top['faces']
        dist=cKDTree(m.guide).query(rig['vertices_cm'][:13718]*10)[0]
        tri=tri[(dist[tri]<=115).any(axis=1)]
        ids,faces=np.unique(tri.ravel(),return_inverse=True)
        if len(ids)==0:
            raise ValueError('empty neutral collider '+code)
    else:
        ids,faces=collider(code,m.b,rig)
    fit=dict(pin=pin,blend=blend,collider=ids,collider_faces=faces,
             loaded=m.p['return_xyz_mm'],unloaded=m.guide,load_ids=m.ids,load=m.w,
             delta_mm=m.p['delta_mm'],room_mm=m.depth,inward_mm=m.press,
             held=m.held,dist=m.dist,fade=m.fade,rel=m.rel,ax=m.ax,t0=m.t0)
    store_maps(m,fit)
    writer.add('fit_'+code,fit)
    return ids

class InterfaceError(ValueError):
    pass


def separate(uid,m,geo,env,y):
    # Fitting the second garment can change the skin under the first. Audit
    # both interfaces in order. A bad intermediate cannot become a collider.
    v=project(geo,env,y,m.envelope,[])
    for attempt in range(4):
        before=geo.pairs(env,[v])[0]
        if not before[0]:
            break
        fixed=project(geo,env,repair(geo,env,v),m.envelope,[])
        print('layer repair',uid,m.key,attempt+1,'pairs',int(before[0]),'peak_mm',
              float(np.linalg.norm(fixed-v,axis=1).max()),flush=True)
        v=fixed
    pairs=geo.pairs(env,[v])[0]
    ratio=(strain(m.g,v)/m.envelope).max()
    print('interface',uid,m.key,pairs,ratio,flush=True)
    if pairs[:2].any() or not ratio<=1.:
        raise InterfaceError('unresolved contact or stretch '+uid+'/'+m.key)
    return v


def outfit(models,uid,rig,prepared_ids=None):
    codes=uid.split('_')
    outer=models[codes[-1]]
    base=outer.rest
    parts={}
    if len(codes)==1:
        x=outer.p['skin_mm']
        parts[uid]=outer.p['return_xyz_mm']
    else:
        top=models['W09']
        assert np.array_equal(base,top.rest)
        x,_=combine(outer,top,base,outer.p['skin_mm'],top.p['skin_mm'])
        q=top.p['return_xyz_mm']+top.bind@(x-top.p['skin_mm'])
        q=top.geo.correct(x,q,top.warp)
        parts['W09']=separate(uid,top,top.geo,x,q)
        env=np.vstack([x,parts['W09']])
        geo=Geometry(previous/'geometry.so',np.vstack([outer.f,top.geo.t+len(x)]),outer.g)
        y=outer.p['return_xyz_mm']+outer.bind@(x-outer.p['skin_mm'])
        start=y
        y=geo.correct(env,y,outer.warp)
        if codes[-1]=='W44':
            cover=Cover(rig,parts['W09'])(x,parts['W09'])
            y=outer.geo.correct(cover,y,outer.warp)
        try:
            parts[codes[-1]]=separate(uid,outer,geo,env,y)
        except InterfaceError:
            if prepared_ids is None:
                raise
            # The nearest triangle of two overlapping interfaces can point into
            # the gap. Restart on the closed cover and recheck BOTH real layers.
            print('retry closed cover',uid,outer.b,flush=True)
            cover=Cover(rig,parts['W09'])(x,parts['W09'])
            candidate=outer.geo.correct(cover,start,outer.warp)
            candidate=project(outer.geo,cover,candidate,outer.envelope,[])
            parts[codes[-1]]=separate(uid,outer,geo,env,candidate)
    ids=np.flatnonzero(np.any(x!=base,axis=1))
    data=dict(ids=ids,delta_mm=x[ids]-base[ids])
    if uid=='W09_W44':
        ids=collider('W44',outer.b,rig)[0] if prepared_ids is None else prepared_ids['W44']
        data['collider_mm']=cover[ids]
    for k in codes:
        data[k+'_offset_mm']=parts[k]-models[k].bind@x
    return x,parts,data

def bake(folder,target,recipe,body='B',prepared=None):
    # The legacy S rig also carries trajectories of 1,027 frames. Never read
    # these arrays, even when loading the raw rig for static fitting.
    fields=('faces indices weights labels parents uv uv_faces vertices_cm bone_heads_cm '
            'rest_bone_poses_m arm_center_cm arm_basis arm_radius_cm arm_perimeter_cm '
            'waist_z bust_z hips_z body_id zones region_weights mobility target_mm '
            'clearance_mm mass_scale fps').split()
    with np.load((rigs if prepared is None else prepared)/body/'rig.npz') as src:
        rig={k:src[k] for k in fields if k in src.files}
    guard=dict(np.load((rigs if prepared is None else prepared)/body/'Reserve.npz'))
    gravity=dict(np.load((basis if prepared is None else prepared)/body/'basis.npz'))
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        path=Path(tmp)/'cache'
        path.mkdir()
        writer=Writer(path)
        models={}
        selected={}
        for code in CODES:
            t=time.monotonic()
            m=models[code]=Static(folder,code,rig,guard,body)
            selected[code]=export(writer,m,code,rig,prepared)
            print('bind',code,len(m.guide),round(time.monotonic()-t,3),flush=True)
        writer.add('body',dict(**rig,**{'guard_'+k:v for k,v in guard.items()},
                     **{'gravity_'+k:v for k,v in gravity.items()},stand_mm=m.rest))
        for uid in SETS:
            t=time.monotonic()
            x,parts,data=outfit(models,uid,rig,selected if prepared is not None else None)
            writer.add('set_'+uid,data)
            for k,y in parts.items():
                m=models[k]
                pairs=m.geo.pairs(x,[y])[0]
                ratio=np.max(strain(m.g,y)/m.envelope)
                if pairs[:2].any() or not ratio<=1.:
                    raise ValueError('invalid static placement '+uid+'/'+k)
                print(uid,k,'pairs',pairs,'ratio',ratio,
                      'seconds',round(time.monotonic()-t,3),flush=True)
        writer.finish(recipe,body)
        path.rename(target)

if __name__=='__main__':
    bake(Path(sys.argv[1]),Path(sys.argv[2]),*sys.argv[3:])
