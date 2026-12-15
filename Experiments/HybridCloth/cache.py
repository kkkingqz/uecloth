"""Offline, centimetres. No samples from the validation traces in the corrective basis."""
import csv
from pathlib import Path
import sys
import time
import numpy as np
from mathutils.bvhtree import BVHTree

args=sys.argv[sys.argv.index("--")+1:]
source,avatar,out=map(Path,args[:3])
continuation=args[3:]==["pose"]
sk=np.load(source/'skeleton.npz')
names=sk['labels'].tolist()
heads=sk['heads']
parents=np.load(avatar/'topology.npz')['parents']
assert np.array_equal(names,np.load(avatar/'topology.npz')['labels'])
upper,lower,wrist=[names.index(k) for k in ('upperarm01.L','lowerarm01.L','wrist.L')]
pivot=heads[lower]
def norm(x):return np.linalg.norm(x,axis=-1)
def unit(x):return x/np.maximum(norm(x)[...,None],1e-10)
def sat(x):return np.clip(x,0,1)
def smooth(x):
    u=sat(x)
    return u*u*(3-2*u)
a,b=unit(pivot-heads[upper]),unit(heads[wrist]-pivot)
axis=unit(np.cross(a,b))
forward=unit(a+b)
def rotation(v,angle,p):
    x,y,z=v
    k=np.array([[0,-z,y],[z,0,-x],[-y,x,0]])
    h=np.deg2rad(angle)
    m=np.eye(4)
    m[:3,:3]+=np.sin(h)*k+(1-np.cos(h))*k@k
    m[:3,3]=p-m[:3,:3]@p
    return m

def pose(elbow,lean,turn):
    mats=[]
    for j,name in enumerate(names):
        m=np.eye(4) if j==0 else mats[parents[j]].copy()
        if name in ('spine05','spine04','spine03','spine02','spine01'):
            m=m@rotation((1,0,0),lean/5,heads[j])@rotation((0,0,1),turn/5,heads[j])
        if j==lower:m=m@rotation(axis,elbow,pivot)
        mats.append(m)
    return np.array(mats)

def skin(x,ids,weights,m):
    return np.einsum('nij,nj->ni',np.einsum('nkij,nk->nij',m[ids,:3],weights),np.c_[x,np.ones(len(x))])

def paths():
    # Each 100-frame cycle reaches exactly the same combined pose at frame 40.
    for i in range(721):
        k,t=divmod(i,100)
        mid=[(66,4,6),(12,21,28)][k%2]
        keys=np.array([(0,0,0),mid,(41,14,17),(56,19,25),(0,0,0)])
        j=min(t//20,3)
        value=keys[j]+smooth((t-20*j)/20)*(keys[j+1]-keys[j]) if k<6 else np.zeros(3)
        yield [i,i/60,'path'+str(k%2) if k<6 else 'rest',*value,0]

def fixtures():
    rows=list(paths())
    common=list(csv.reader((source/'scenario.csv').open()))
    with open(out/'scenario.csv','w') as f:
        w=csv.writer(f,lineterminator='\n')
        w.writerow(common[0])
        w.writerows(rows)
    trial=np.array([pose(*row[3:6]) for row in rows],dtype='f')
    np.savez(out/'skeleton.npz',**{**dict(sk), 'poses':trial})
    for name,items,mats in [('common',common[1:],sk['poses']),('paths',rows,trial)]:
        angles=np.array([row[3:6] for row in items],dtype='f')
        with open(out/(name+'.bin'),'wb') as f:
            np.array([len(mats),len(names),upper,lower],dtype='i').tofile(f)
            angles.tofile(f)
            mats[:,:,:3].astype('f').tofile(f)
        for j,keys in enumerate(grid):
            assert not set(angles[:,j])&set(keys)
    assert np.all(trial[40]==trial[140])

grid=[[17.3,35.3,51.3,62.3,71.3],[13.3,25.3],[19.3,33.3]]
fixtures()
def bake(size):
    started=time.monotonic()
    g=np.load(source/f'{size}.npz')
    x=g['x']
    n=len(x)
    tri=g['tri']
    ij=np.concatenate([tri[:,[k,k-1]] for k in range(3)])
    u,v=np.unique(np.sort(ij,axis=1),axis=0,return_counts=True)
    rim=np.unique(u[v==1])
    i,j=np.vstack([u,u[:,::-1]]).T
    deg=np.bincount(i)[:,None]
    def avg(val):
        return np.array([np.bincount(i,q) for q in val[j].T]).T/deg
    distance=norm(x[i]-x[j])[:,None]
    arm=np.zeros(n)
    lo,hi=np.cumsum(g['parts'][:,1])[1:3]
    arm[tri[lo:hi]]=1
    s=(x-pivot)@forward
    # Smooth the rotation angle across a band wider than the inner bend.
    alpha=smooth((s+11)/22)*arm
    sleeve=arm*smooth((s+4)/22)
    hem=smooth((24-x[:,2])/12)*smooth((28-abs(x[:,0]))/8)
    loose=np.zeros(n)
    flat=g['uv'][g['panels']]
    lengths=norm(flat-np.roll(flat,1,axis=1)).ravel()
    strain=norm(x[ij[:,0]]-x[ij[:,1]])/lengths
    loose=np.bincount(ij[:,0],strain)/np.bincount(ij[:,0])
    # A tension proxy uses the original 2D pattern, independent of contact.
    ease=sat((1.09-avg(loose[:,None])[:,0])/.11)
    ease[g['pins']]=0
    def continue_arm(angle):
        # Follow the same rigid arm in small steps. Prevent the inner fold
        # from crossing the collider before resolving nearest points.
        z=x.copy()
        count=int(np.ceil(angle/4))
        weight=arm*smooth((20-abs(s))/7)
        free=np.flatnonzero(weight>0)
        theta=np.deg2rad(angle/count*alpha)[:,None]
        for h in range(1,count+1):
            m=pose(h*angle/count,0,0)
            body=skin(sk['body'],sk['bi'],sk['bw'],m)
            tree=BVHTree.FromPolygons(body.tolist(),sk['faces'].tolist(),all_triangles=True)
            r=z-pivot
            z+=np.sin(theta)*np.cross(axis,r)+(1-np.cos(theta))*np.cross(axis,np.cross(axis,r))
            for step in range(12):
                delta=z[j]-z[i]
                error=delta*(1-distance/np.maximum(.00001,norm(delta)[:,None]))
                # Favour fairing in compression. Resist elongation of the outer sleeve.
                error*=np.where(norm(delta)[:,None]<distance,.16,1.)
                relax=np.array([np.bincount(i,q) for q in error.T]).T/deg
                z+=weight[:,None]*(.84*relax+.22*(avg(z)-z))
                if step%3==2:
                    for t in free:
                        pt,normal,_,dist=tree.find_nearest(tuple(z[t]))
                        sign=np.sign(np.dot(z[t]-pt,normal))
                        z[t]+=np.asarray(normal)*max(.0,.46-dist*sign)*min(1,4*weight[t])
        return z
    def sample(d,k):
        angles=np.zeros(3)
        angles[d]=k
        m=pose(*angles)
        y=skin(x,g['bones'],g['weights'],m)
        body=skin(sk['body'],sk['bi'],sk['bw'],m)
        tree=BVHTree.FromPolygons(body.tolist(),sk['faces'].tolist(),all_triangles=True)
        z=y.copy()
        if d==0:
            r=x-pivot
            theta=np.deg2rad(k*alpha)[:,None]
            z=x+np.sin(theta)*np.cross(axis,r)+(1-np.cos(theta))*np.cross(axis,np.cross(axis,r))
            blend=arm*smooth((16-abs(s))/5)*min(1,k/44)
        else:
            blend=smooth((48-x[:,2])/14)*smooth((25-abs(x[:,0]))/7)*min(1,k/22)
        blend[g['pins']]=0
        free=np.flatnonzero(blend>0)
        if continuation and d==0 and k:
            z=continue_arm(k)
            free=np.array([],int)
        for step in range(32 if k and len(free) else 0):
            delta=z[j]-z[i]
            correction=delta*(1-distance/np.maximum(.00001,norm(delta)[:,None]))
            relax=np.array([np.bincount(i,q) for q in correction.T]).T/deg
            z+=blend[:,None]*(.8*relax+.065*(avg(z)-z))
            if step%4==3:
                for t in free:
                    pt,normal,_,dist=tree.find_nearest(tuple(z[t]))
                    sign=np.sign(np.dot(z[t]-pt,normal))
                    z[t]+=np.asarray(normal)*max(.0,.39-dist*sign)*min(1,4*blend[t])
        gap=[]
        for pt in z:
            q,normal,_,dist=tree.find_nearest(tuple(pt))
            gap.append(dist*np.sign(np.dot(pt-q,normal)))
        gap=np.array(gap)
        fabric=BVHTree.FromPolygons(z.tolist(),tri.tolist(),all_triangles=True)
        crossed=sum(1 for t,h in fabric.overlap(fabric) if t<h and not set(tri[t])&set(tri[h]))
        print(size,d,k,'contact',len(fabric.overlap(tree)),'self',crossed,'gap',round(gap.min(),4),flush=True)
        return np.c_[z-y,gap]
    zero=sample(0,0)
    keys=[sample(d,k) for d,group in enumerate(grid) for k in group]
    with open(out/f'{size}.bin','wb') as f:
        def put(q,dtype='f'):np.asarray(q,dtype=dtype).tofile(f)
        put([n,len(i),len(g['idx']),*map(len,grid)],'i')
        put(np.concatenate(grid))
        put(b)
        put(x)
        put(g['bones'],'i')
        put(g['weights'])
        put(g['idx'],'i')
        put(np.c_[i,j],'i')
        put(np.c_[sleeve,hem,ease,zero[:,3]])
        put(np.cross(b,x-pivot))
        put(keys)
    np.savez(out/f'{size}.npz',**dict(g),sleeve=sleeve,hem=hem,ease=ease,gap=zero[:,3],axis=b)
    print('cache',size,time.monotonic()-started,flush=True)
for size in (32,34):bake(size)
