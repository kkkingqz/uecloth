"""Geometry on matched traces, cm. Keep the existing stage-two diagnostic equations."""
import csv
import sys
import hashlib
from pathlib import Path
import numpy as np
from mathutils.bvhtree import BVHTree

case,mode,out=map(Path,sys.argv[sys.argv.index('--')+1:])
label,size,track,src,folder=(case/'source.txt').read_text().splitlines()
folder=Path(folder)
run=case/mode
out.mkdir()
sk=np.load(folder/'skeleton.npz')
g=np.load(Path(src)/(size+'.npz'))
poses=sk['poses']
arm,wrist=[sk['labels'].tolist().index(k) for k in ('lowerarm01.L','wrist.L')]
axis=sk['heads'][wrist]-sk['heads'][arm]
axis/=np.linalg.norm(axis)
rigid=np.load(folder/'body.npy',mmap_mode='r')
old=list(csv.DictReader((folder/'body.csv').open()))
def trace(d,name):
    return np.memmap(d/(name+'_1.bin'),'f','r').reshape(961,-1,3)
skin=trace(run,'body')
x=trace(run,'trace')
guide=trace(case/'T0','trace')
assert np.isfinite(skin).all() and np.isfinite(x).all()
if mode.name=='T0':assert np.array_equal(skin[:721],rigid)
tri=g['tri']
faces=sk['faces']
base=g['x']
ref=base if size=='30' else np.load(case.parent.parent/'StockCloth/2026-12-15_17-36-30-064308051Z_Anny_A_Teagan_32_34_scenario'/f'{size}.npz')['x']
uv=g['uv'][g['panels']]
duv=uv[:,1:]-uv[:,0,None]
inv=np.linalg.inv(duv)
area=abs(np.linalg.det(duv))*.5
edges=np.concatenate([tri[:,[k,k-1]] for k in range(3)])
adj={(a,b):i%len(tri) for i,(a,b) in enumerate(edges)}
l,r=np.array([(j,adj[b,a]) for (a,b),j in adj.items() if a<b and (b,a) in adj]).T
rim=np.unique([(a,b) for a,b in edges if (b,a) not in adj])
cuff=rim[ref[rim,0]>30]
hem=rim[ref[rim,2]<14]
neck=rim[ref[rim,2]>54]
print(len(rim),len(cuff),len(hem),len(neck),flush=True)
assert len(rim)==2*len(cuff)+len(hem)+len(neck)
bary=np.array([(a,b,24-a-b) for a in range(25) for b in range(25-a)])/24
active=faces[(np.load(case/'cap.npy')[faces]>0).any(1)]
cloth=tri.tolist()
body=faces.tolist()
tags=np.repeat(['front','back','left','right'],g['parts'][:,1])
def norm(z):return np.linalg.norm(z,axis=-1)
def unit(z):return z/np.maximum(1.e-12,norm(z)[:,None])
def tree(v,f):return BVHTree.FromPolygons(v.tolist(),f,all_triangles=True)
def crossed(t,f):return {(a,b) for a,b in t.overlap(t) if a<b and not set(f[a])&set(f[b])}
def volume_normals(v):
    a,b,c=v[active].astype(float).transpose(1,0,2)
    n=np.cross(b-a,c-a)
    return (a*n).sum()/6,unit(n)
def q(a):return np.percentile(a,95)
def observe(i):
    v=x[i]
    t=tree(v,cloth)
    soft=tree(skin[i],body)
    hard=soft if mode.name=='T0' else tree(rigid[i],body)
    pairs=soft.overlap(t)
    ids=np.unique(np.asarray([b for a,b in pairs],int))
    oldids=set(b for a,b in hard.overlap(t))
    depth=0.
    worst=-1
    for j in ids:
        for p in bary@v[tri[j]]:
            pt,n,_,dist=soft.find_nearest(tuple(p))
            if dist*10>depth and (p-pt)@np.asarray(n)<0:
                depth=dist*10
                worst=j
    fixed=set(map(tuple,np.load(folder/('skin_'+old[i]['first']+'.npy'))))
    now=crossed(soft,body)
    if mode.name=='T0':assert fixed==now
    loss0,n0=volume_normals(rigid[i])
    loss1,n1=volume_normals(skin[i])
    dp=(n0*n1).sum(1)
    d=v[tri[:,1:]]-v[tri[:,0,None]]
    normals=unit(np.cross(d[:,0],d[:,1]))
    fold=np.degrees(np.arccos(np.clip((normals[l]*normals[r]).sum(1),-1,1)))
    a,b=(inv@d).transpose(1,0,2)
    weft,warp=norm(a),norm(b)
    wt=(a*b).sum(1)
    shear=np.degrees(np.arcsin(np.clip(abs(wt)/np.maximum(weft*warp,1e-12),0,1)))
    major=np.sqrt(.5*(weft**2+warp**2+np.sqrt((weft**2-warp**2)**2+4*wt**2)))
    local=(v[cuff]-poses[i,wrist,:3,3])@poses[i,wrist,:3,:3]
    move=10*(v-poses[i,0,:3,3]-base)
    skin_new=now-fixed
    if skin_new and not (out/'new_skin.npz').exists():np.savez(out/'new_skin.npz',frame=i,pairs=sorted(skin_new))
    selfhit=crossed(t,cloth)
    if selfhit and not (out/'self.npz').exists():np.savez(out/'self.npz',frame=i,pairs=sorted(selfhit))
    return dict(body=len(pairs),hit_faces=len(ids),hit_cm2=area[ids].sum(),depth_mm=depth,worst=worst,
        zone=tags[worst] if worst>=0 else '-',rigid_faces=len(oldids),freed_faces=len(oldids-set(ids)),
        self=len(selfhit),skin_new=len(skin_new),skin_removed=len(fixed-now),loss_ml=loss0-loss1,
        reversed=(dp<0).sum(),rotation=np.degrees(np.arccos(np.clip(dp.min(),-1,1))),
        fold95=q(fold),fold_max=fold.max(),warp95=q(warp),weft95=q(weft),shear95=q(shear),
        major95=q(major),major_max=major.max(),cuff_mm=10*((base[cuff]-local)@axis).mean(),
        hem_mm=move[hem,2].mean(),neck_mm=move[neck,2].mean(),cloth_diff_mm=10*norm(v-guide[i]).max(),
        cloth_rms_mm=10*np.sqrt(np.mean(norm(v-guide[i])**2)))

seen={}
with (out/'geometry.csv').open('w') as f:
    for i in range(721):
        key=hashlib.sha256(skin[i]).digest()+hashlib.sha256(x[i]).digest()+old[i]['first'].encode()
        if key not in seen:seen[key]=observe(i)
        row=dict(frame=i,**seen[key],speed_mm_s=600*norm(x[i]-x[max(0,i-1)]).max(),
                 skin_speed_mm_s=600*norm(skin[i]-skin[max(0,i-1)]).max())
        if i==0:
            writer=csv.DictWriter(f,list(row),lineterminator='\n')
            writer.writeheader()
        writer.writerow({k:round(float(v),7) if isinstance(v,(float,np.floating)) else v for k,v in row.items()})
        if i%120==0:
            f.flush()
            print(i,len(seen),flush=True)
