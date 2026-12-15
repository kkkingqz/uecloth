"""Geometry diagnostics on saved positions. No changes to solver output."""
import csv
import sys
from pathlib import Path
import numpy as np
from mathutils.bvhtree import BVHTree

source,body_dir,run,out=map(Path,sys.argv[sys.argv.index('--')+1:])
size=run.name.split('_')[-3]
sk=np.load(source/'skeleton.npz')
g=np.load(source/(size+'.npz'))
base=g['x']
tri=g['tri']
tlist=tri.tolist()
faces=sk['faces'].tolist()
poses=sk['poses']
body=np.load(body_dir/'body.npy',mmap_mode='r')
schedule=list(csv.DictReader((source/'scenario.csv').open()))
skin=list(csv.DictReader((body_dir/'body.csv').open()))
uv=g['uv'][g['panels']]
duv=uv[:,1:]-uv[:,0,None]
inv=np.linalg.inv(duv)
area=np.abs(np.linalg.det(duv))*.5
edges=np.concatenate([tri[:,[k,k-1]] for k in range(3)])
adj={(a,b):i%len(tri) for i,(a,b) in enumerate(edges)}
l,r=np.array([(j,adj[b,a]) for (a,b),j in adj.items() if a<b and (b,a) in adj]).T
rim=np.unique([(a,b) for a,b in edges if (b,a) not in adj])
cuff=rim[base[rim,0]>30]
hem=rim[base[rim,2]<14]
neck=rim[base[rim,2]>54]
assert len(rim)==2*len(cuff)+len(hem)+len(neck)
elbow=(base[:,0]>28)&(base[:,0]<38)
arm=sk['labels'].tolist().index('lowerarm01.L')
wrist=sk['labels'].tolist().index('wrist.L')
w=sk['heads'][wrist]
axis=w-sk['heads'][arm]
axis/=np.linalg.norm(axis)
tags=np.repeat(['front','back','left','right'],g['parts'][:,1])
trees={}
def collider(i):
    j=int(skin[i]['first'])
    if j not in trees:
        if len(trees)>9:
            trees.pop(next(iter(trees)))
        trees[j]=BVHTree.FromPolygons(body[j].tolist(),faces,all_triangles=True)
    return trees[j]


def q(a,p=95):
    return round(float(np.percentile(a,p)),5)


def distances(bvh,x,ids):
    # Signed by nearest triangle normal. Intersections use BVH overlap independently.
    max_depth=0.
    for k in ids:
        pt,n,_,d=bvh.find_nearest(tuple(x[k]))
        if (n[0]*(x[k,0]-pt[0])+n[1]*(x[k,1]-pt[1])+n[2]*(x[k,2]-pt[2]))<0:
            max_depth=max(max_depth,d)
    return round(max_depth*10,4)


def observe(history,i,rep,first):
    x=history[i]
    bvh=collider(i)
    fabric=BVHTree.FromPolygons(x.tolist(),tlist,all_triangles=True)
    pairs=bvh.overlap(fabric)
    crossed=[(a,b) for a,b in fabric.overlap(fabric) if a<b and not set(tlist[a])&set(tlist[b])]
    hit=np.unique(np.array([b for _,b in pairs],dtype=int))
    ids=np.unique(tri[hit])
    depth=distances(bvh,x,ids)
    broad=distances(bvh,x,range(len(x))) if i in (0,1,30,120,300,360,420,435,450,480,540,600,630,720) else ''
    for key,data in [('body',pairs),('self',crossed)]:
        if data and key not in first:
            first.add(key)
            np.savez_compressed(out/f'{rep}_first_{key}.npz',frame=i,pairs=data,
                                cloth_cm=x,previous_cm=history[max(0,i-1)],body_cm=body[i])
    d=x[tri[:,1:]]-x[tri[:,0,None]]
    normal=np.cross(d[:,0],d[:,1])
    normal/=np.maximum(np.linalg.norm(normal,axis=1)[:,None],1e-12)
    dot=(normal[l]*normal[r]).sum(1)
    angle=np.degrees(np.arccos(np.clip(dot,-1,1)))
    a,b=(inv@d).transpose(1,0,2)
    weft,warp=np.linalg.norm(a,axis=1),np.linalg.norm(b,axis=1)
    shear=np.degrees(np.arcsin(np.clip(abs((a*b).sum(1))/np.maximum(weft*warp,1e-12),0,1)))
    wt=(a*b).sum(1)
    major=np.sqrt(.5*(weft**2+warp**2+np.sqrt((weft**2-warp**2)**2+4*wt**2)))
    rot=poses[i,wrist,:3,:3]
    shift=poses[i,wrist,:3,3]
    local=(x[cuff]-shift)@rot
    rise=10*((base[cuff]-local)@axis).mean()
    offset=10*np.linalg.norm((base[cuff]-local).mean(0))
    move=10*(x-poses[i,0,:3,3]-base)
    speed=600*np.linalg.norm(x-history[max(0,i-1)],axis=1)
    cloth_area=round(float(area[hit].sum()),4)
    result=dict(repeat=rep,frame=i,phase=schedule[i]['phase'],body=len(pairs),self=len(crossed),
                skin=int(skin[i]['self_pairs']),hit_faces=len(hit),hit_cm2=cloth_area,
                local_depth_mm=depth,sampled_depth_mm=broad,fold95=q(angle),fold_max=q(angle,100),
                warp95=q(warp),weft95=q(weft),shear95=q(shear),stretch95=q(major),stretch_max=q(major,100),
                cuff_up_mm=round(float(rise),4),cuff_center_mm=round(float(offset),4),
                hem_z_mm=round(float(move[hem,2].mean()),4),neck_z_mm=round(float(move[neck,2].mean()),4),
                speed95=q(speed),speed_max=q(speed,100),elbow_speed95=q(speed[elbow]))
    for tag in ['front','back','left','right']:
        result[tag+'_cm2']=round(float(area[hit[tags[hit]==tag]].sum()),4)
    return result


with (out/'geometry.csv').open('w') as f:
    writer=None
    for rep in (1,2,3):
        path=run/f'trace_{rep}.bin'
        history=np.memmap(path,mode='r',dtype='f').reshape(-1,len(base),3)
        assert len(history)==721 and np.isfinite(history).all()
        first=set()
        for i in range(len(history)):
            row=observe(history,i,rep,first)
            if writer is None:
                writer=csv.DictWriter(f,fieldnames=list(row),lineterminator='\n')
                writer.writeheader()
            writer.writerow(row)
            if not i%120:f.flush()
        print(rep,len(history),first,flush=True)
