"""V01.1 invariants and compact results. No experiment thresholds or verdicts."""
import csv
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'BakedWardrobe'))
from motions import CLIPS, table
from SideFX.BodyTuning.surface import edges


def read(path):
    with path.open() as stream:
        return list(csv.DictReader(stream))


def same_file(a,b):
    def digest(path):
        with path.open('rb') as f:
            return hashlib.file_digest(f,'sha256').hexdigest()
    if digest(a)!=digest(b):
        raise ValueError((a,b))


def geometry(name,level,mesh,ref,joints):
    v,f = mesh['vertices_cm'],mesh['faces']
    uv,tu = mesh['uv'],mesh['uv_faces']
    ids,w = mesh['indices'],mesh['weights'].astype(float)
    for key in ('faces','indices','weights','uv','uv_faces'):
        np.testing.assert_array_equal(mesh[key],ref[key])
    assert np.isfinite(v).all() and np.isfinite(uv).all() and np.isfinite(w).all()
    assert np.array_equal(np.unique(f),np.arange(len(v)))
    assert tu.shape==f.shape and tu.min()>=0 and tu.max()<len(uv)
    assert ids.shape==w.shape and len(w)==len(v) and ids.min()>=0 and ids.max()<joints and w.min()>=0
    np.testing.assert_allclose(w.sum(1),1,atol=1.e-6,rtol=0)
    # edges() checks two opposite directed sides on every undirected edge.
    edge,_,_ = edges(f)
    a,b,c = v[f].transpose(1,0,2)
    area = np.cross(b-a,c-a)
    volume = np.einsum('ij,ij->',a,area)/6
    assert volume>0 and np.linalg.norm(area,axis=1).min()>0
    a,b,c = uv[tu].astype(float).transpose(1,0,2)
    det = np.linalg.det(np.stack([b-a,c-a],axis=1))
    assert np.all(det!=0)
    weld = np.unique(np.stack([f.ravel(),tu.ravel()],axis=1),axis=0)
    return dict(body=name,mesh=level,vertices=len(v),triangles=len(f),edges=len(edge),
                render_vertex_uv_pairs=len(weld),uv_entries=len(uv),unused_uv=len(uv)-len(np.unique(tu)),
                max_influences=int((w>0).sum(1).max()),above_8=int(((w>0).sum(1)>8).sum()),
                max_weight_sum_error=f'{abs(w.sum(1)-1).max():.4g}',signed_volume_cm3=round(volume,4),
                height_cm=round(float(np.ptp(v[:,2])),5))


def rig(body,top,neutral,ends,folder):
    names,parents=top['labels'],top['parents']
    head=neutral['bone_heads_cm']
    matrices=neutral['rest_bone_poses_m'].astype(float)
    matrices[:,:3,3]*=100
    assert len(set(names))==len(names) in (104,163) and parents[0]==-1 and np.all(parents[1:]>=0)
    assert np.all(parents<np.arange(len(names)))
    np.testing.assert_array_equal(head,matrices[:,:3,3])
    rot=matrices[:,:3,:3]
    np.testing.assert_allclose(np.linalg.det(rot),1,atol=1.e-6,rtol=0)
    ortho=abs(rot.transpose(0,2,1)@rot-np.eye(3)).max()
    assert ortho<1.e-6
    inv=np.linalg.inv(matrices)
    local=matrices.copy()
    local[1:]=inv[parents[1:]]@matrices[1:]
    world=local.copy()
    for i,parent in enumerate(parents[1:],1):
        world[i]=world[parent]@local[i]
    np.testing.assert_allclose(world@inv,np.broadcast_to(np.eye(4),world.shape),atol=1.e-10,rtol=0)
    # Same physical point in the V00 player: (Y,X,Z) in cm. This change of basis
    # has negative determinant. It is not an additional rotation of the skeleton.
    basis=np.eye(4)[[1,0,2,3]]
    mapped=basis@world@basis
    np.testing.assert_allclose(mapped[:,:3,3],head[:,[1,0,2]],atol=1.e-10,rtol=0)
    np.savez_compressed(folder/'bind_cm.npz',world=world,local=local,inverse=inv,labels=names,
                        parents=parents,heads=head)
    lengths=np.linalg.norm(ends['tails']-ends['heads'],axis=1)*10
    shift=np.linalg.norm(ends['heads']-head,axis=1)*10
    assert np.isfinite(lengths).all()
    rows=[]
    for i,(name,parent) in enumerate(zip(names,parents)):
        h=head[i]
        rows.append(dict(body=body,id=i,name=name,parent_id=parent,parent=names[parent] if parent>=0 else '',
                         head_x_cm=round(h[0],7),head_y_cm=round(h[1],7),head_z_cm=round(h[2],7),
                         blender_length_mm=round(lengths[i],6),blender_head_shift_mm=round(shift[i],7),
                         parent_head_distance_mm=round(np.linalg.norm(h-head[parent])*10,6) if parent>=0 else ''))
    return rows,dict(body=body,orthogonality_error=f'{ortho:.5g}',
                     bind_round_trip_mm=f'{10*abs(world[:,:3,3]-head).max():.5g}',
                     root_shift_mm=round(shift[0],5),nonroot_shift_max_mm=round(max(shift[1:]),7),
                     min_nonroot_length_mm=round(min(lengths[1:]),6),max_nonroot_length_mm=round(max(lengths[1:]),6))


def audit(out,reference):
    for key in ('motion.csv','measures_cm.csv','surfaces.csv'):
        same_file(out/key,reference/key)
    summary=out/'summary'
    summary.mkdir(exist_ok=True)
    meshes, skeletons, bones, contacts = [],[],[],[]
    coarse = read(out/'surfaces.csv')
    subdiv = json.loads((out/'subdivision.json').read_text())
    for body in 'BST':
        src=out/body
        for key in ['neutral.npz','profile.json','topology.npz','pairs.csv',*[n+'.npz' for n in CLIPS]]:
            same_file(src/key,reference/body/key)
        neutral=dict(np.load(src/'neutral.npz'))
        top=dict(np.load(src/'topology.npz'))
        dense=dict(np.load(src/'dense.npz'))
        for key in ('labels','parents'):
            np.testing.assert_array_equal(top[key],np.load(out/'S/topology.npz')[key])
        meshes.append(geometry(body,'P0',{**neutral,**top},np.load(out/'S/topology.npz'),len(top["labels"])))
        meshes.append(geometry(body,'SF7',dense,np.load(out/'S/dense.npz'),len(top["labels"])))
        rows,skel=rig(body,top,neutral,np.load(src/'bone_ends_cm.npz'),src)
        bones.extend(rows)
        skeletons.append({**skel,**subdiv[body]})
        frames=read(src/'dense_frames.csv')
        for name in CLIPS:
            a=[r for r in coarse if r['body']==body and r['clip']==name]
            b=[r for r in frames if r['clip']==name]
            n=len(np.load(src/(name+'.npz'))['seconds'])
            assert [int(r['frame']) for r in a]==[int(r['frame']) for r in b]==list(range(n))
            worst=max(b,key=lambda r:float(r['direct_delta_max_mm']))
            item=dict(body=body,clip=name,frames=n)
            for label,series in [('coarse',a),('dense',b)]:
                item[label+'_rest']=series[0]['rest']
                item[label+'_affected']=sum(int(r['new'])>0 for r in series)
                item[label+'_peak_pairs']=max(int(r['new']) for r in series)
                item[label+'_lost_peak']=max(int(r['lost']) for r in series)
            vertex=int(worst['vertex'])
            dominant=dense['indices'][vertex,dense['weights'][vertex].argmax()]
            contacts.append(dict(**item,direct_lbs_max_mm=worst['direct_delta_max_mm'],
                worst_frame=worst['frame'],vertex=vertex,dominant=top['labels'][dominant]))
    table(summary/'geometry.csv',meshes)
    table(summary/'skeletons.csv',skeletons)
    table(summary/'bones.csv',bones)
    table(summary/'motion.csv',contacts)
    print(len(bones),'bone records,',len(contacts),'clips,',sum(r['frames'] for r in contacts),'frames per surface')


if __name__=='__main__':
    audit(Path(sys.argv[1]),Path(sys.argv[2]))
