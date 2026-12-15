"""Run in Blender background mode. Separate panels, flat rest key and sewing springs."""
import json
import sys
from pathlib import Path
import bpy
import numpy as np
from mathutils.bvhtree import BVHTree
sys.path.insert(0,str(Path(__file__).resolve().parent))
from panels import cut


def mesh(name,v,f,edges=()):
    m=bpy.data.meshes.new(name)
    m.from_pydata(v.tolist(),list(edges),f.tolist())
    m.update()
    o=bpy.data.objects.new(name,m)
    bpy.context.collection.objects.link(o)
    return o


def tree(p,f):
    return BVHTree.FromPolygons(p.tolist(),f.tolist(),all_triangles=True)


def run(source,folder,out,size,step,frames,mode,shift,contact,mass_scale,bend,damping,cache=None):
    pattern=folder/f'teagan{size}.json'
    if cache:
        from fit_cache import load
        assert (mode,shift,contact,mass_scale,bend,damping)==('self_contact',0,'reference',1000,'ANGULAR',None)
        rest,start,tri,seams,regions,dims=load(cache,source,pattern,step,size)
    else:
        rest,start,tri,seams,regions,dims=cut(json.loads(pattern.read_text()),step)
    if shift:
        # Move only the interior of the front panel away from the chest.
        front=start[slice(*regions['front'])]
        x,y,z=front.T
        weight=np.clip((155-abs(x))/45,0,1)*np.clip((145-abs(z-410))/80,0,1)
        y-=shift*weight**2*(3-2*weight)
    out.mkdir(parents=True,exist_ok=False)
    u,v,w=start[tri].transpose(1,0,2)
    assert np.linalg.norm(np.cross(v-u,w-u),axis=1).min()>1e-4
    np.savez_compressed(out/'cut.npz',rest_mm=rest,start_mm=start,tri=tri,**seams)
    pairs=np.vstack(list(seams.values()))
    # Classify neighbour pairs without changing the solver mesh.
    group=np.arange(len(rest))
    for left,right in pairs:
        group[group==group[right]]=group[left]
    joined=group[tri]
    boundary,counts=np.unique(np.sort(np.concatenate(
        [joined[:,[k,k-1]] for k in range(3)]),axis=1),axis=0,return_counts=True)
    assert counts.max()==2 and len(np.unique(group))-len(boundary)+len(tri)==-2
    assert np.all(np.unique(boundary[counts==1],return_counts=True)[1]==2)
    a,b,c=rest[tri].transpose(1,0,2)
    area=np.abs(np.linalg.det(np.stack([b-a,c-a],axis=1)))*.5e-6
    assert area.min()>0
    edges=np.unique(np.sort(np.concatenate([tri[:,[k,k-1]] for k in range(3)]),axis=1),axis=0)
    i,j=edges.T
    lengths=np.linalg.norm(rest[i]-rest[j],axis=1)
    uv=rest[tri[:,1:]]-rest[tri[:,0,None]]
    matrix=np.linalg.inv(uv)
    body=np.load(source/'A.npz')['vertices_cm']*.01
    faces=np.load(source/'topology.npz')['faces']
    collider=tree(body,faces)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene=bpy.context.scene
    scene.render.fps=60
    scene.gravity=(0,0,-9.81)
    avatar=mesh('Anny A',body,faces)
    avatar.modifiers.new('Body','COLLISION')
    avatar.collision.thickness_outer=.002
    avatar.collision.thickness_inner=.002
    shirt=mesh('Teagan long',start*.001,tri,pairs.tolist())
    shirt.shape_key_add(name='Basis')
    key=shirt.shape_key_add(name='Rest2D')
    flat=np.column_stack([rest*.001,np.zeros(len(rest))])
    for index,(l,h) in enumerate(regions.values()):
        flat[l:h,0]+=index*.75
    key.data.foreach_set('co',flat.astype('f').ravel())
    key.value=0
    shirt.active_shape_key_index=0
    # Retain Rest2D in the evaluated mesh. Verify topology below.
    pre=shirt.modifiers.new('Keep rest data','WELD')
    pre.merge_threshold=1e-9
    cloth=shirt.modifiers.new('Blender Cloth','CLOTH')
    s=cloth.settings
    s.rest_shape_key=key
    s.use_sewing_springs=True
    s.sewing_force_max=0
    s.quality=8
    s.time_scale=.15
    s.bending_model=bend
    s.mass=mass_scale*.17*area.sum()/len(rest)
    s.tension_stiffness=3
    s.compression_stiffness=3
    s.shear_stiffness=1
    s.bending_stiffness=.015
    if damping is not None:
        s.bending_damping=damping
    s.air_damping=1
    cs=cloth.collision_settings
    cs.distance_min=.002
    cs.collision_quality=4
    cs.use_collision=mode!="no_body"
    cs.use_self_collision=mode=="self_contact"
    if cs.use_self_collision:
        cs.self_distance_min=.002
    if contact=='frictionless':
        avatar.collision.cloth_friction=0
    if contact=='thin':
        avatar.collision.thickness_outer=.001
        avatar.collision.thickness_inner=.001
        cs.distance_min=.001
    assert s.rest_shape_key==key
    meta=dict(cached=bool(cache),mode=mode,shift_mm=shift,contact=contact,outer_m=avatar.collision.thickness_outer,
              distance_m=cs.distance_min,size=size,blender=bpy.app.version_string,pieces=regions,dims_mm=dims,
              vertices=len(rest),faces=len(tri),sewing_edges=len(pairs),area_m2=area.sum(),
              fps=scene.render.fps,time_scale=s.time_scale,friction=avatar.collision.cloth_friction,
              mass_setting=float(s.mass),mass_scale=mass_scale,bending_model=bend,bending_damping=s.bending_damping,
              nominal_kg_m2=.17,step_mm=step)
    print(meta,flush=True)
    (out/'input.json').write_text(json.dumps(meta,indent=2)+'\n')
    cloth.point_cache.frame_end=max(250,frames)
    prev=None
    history=[]
    for frame in range(1,frames+1):
        scene.frame_set(frame)
        obj=shirt.evaluated_get(bpy.context.evaluated_depsgraph_get())
        if len(obj.data.vertices)!=len(rest):
            raise ValueError(f"Topology changed at {frame}: {len(rest)} -> {len(obj.data.vertices)}")
        p=np.empty((len(rest),3),'f')
        obj.data.vertices.foreach_get('co',p.ravel())
        assert np.isfinite(p).all() and abs(p).max()<2
        if frame==1:
            np.testing.assert_allclose(p,start*.001,atol=1e-6)
            assert len(obj.data.vertices)==len(rest) and len(obj.data.polygons)==len(tri)
            assert len(obj.data.edges)==len(edges)+len(pairs)
        history.append(p)
        t=tree(p,tri)
        hits=np.array(collider.overlap(t),int).reshape(-1,2)
        crossing=[(a,b) for a,b in t.overlap(t) if a<b and not set(tri[a])&set(tri[b])]
        remote=[(a,b) for a,b in crossing if not set(joined[a])&set(joined[b])]
        ids=tri[hits[:,1],0]
        counts={name:int(((ids>=l)&(ids<h)).sum()) for name,(l,h) in regions.items()}
        ratio=np.linalg.norm(p[i]-p[j],axis=1)*1000/lengths
        gap=np.linalg.norm(p[pairs[:,0]]-p[pairs[:,1]],axis=1)*1000
        grad=matrix@((p[tri[:,1:]]-p[tri[:,0,None]])*1000)
        q=lambda x:np.percentile(x,[5,50,95,100]).round(4).tolist()
        row=dict(frame=frame,body=len(hits),regions=counts,self_pairs=len(crossing),non_neighbor=len(remote),
                 seam_mm=q(gap),edge=q(ratio),warp=q(np.linalg.norm(grad[:,1],axis=1)),
                 weft=q(np.linalg.norm(grad[:,0],axis=1)),
                 speed_mm_s=None if prev is None else q(np.linalg.norm(p-prev,axis=1)*60000))
        if frame in [1,2,10,30,60,120,250,300,frames]:
            print(json.dumps(row),flush=True)
        with (out/'measurements.jsonl').open('a') as f:
            print(json.dumps(row),file=f)
        if len(hits) or len(crossing):
            np.savez_compressed(out/f'pairs-{frame}.npz',body=hits,self_pairs=crossing,non_neighbor=remote)
        prev=p
    np.save(out/'motion_m.npy',np.array(history))


source,folder,out,size,step,frames,*args=sys.argv[sys.argv.index('--')+1:]
mode=args[0] if args else "baseline"
assert mode in ("baseline","no_body","self_contact")
shift=float(args[1]) if len(args)>1 else 0.
contact=args[2] if len(args)>2 else 'reference'
assert contact in ('reference','frictionless','thin')
mass_scale=float(args[3]) if len(args)>3 else 1.
bend=args[4] if len(args)>4 else 'ANGULAR'
damping=float(args[5]) if len(args)>5 and args[5]!='default' else None
cache=Path(args[6]) if len(args)>6 else None
run(Path(source),Path(folder),Path(out),size,float(step),int(frames),mode,shift,contact,mass_scale,bend,damping,cache)
