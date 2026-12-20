"""Edge collapse restricted to movable cloth. Keep the welded attachment and UV seams."""
import sys
from pathlib import Path
import numpy as np
from assets import Input,mesh,write,cKDTree


def area(uv):
    u,v=uv[:,1]-uv[:,0],uv[:,2]-uv[:,0]
    return u[:,0]*v[:,1]-u[:,1]*v[:,0]


def simplify(a,p):
    keep=~a.pin[a.f].all(1)
    f=a.f[keep].copy()
    uv=a.uv[keep].copy()
    orig=np.unique(f)
    pos=a.start
    tex=np.zeros((a.n,2))
    tex[f]=uv
    seam=np.zeros(a.n,bool)
    seam[f[np.any(tex[f]!=uv,axis=2)]]=True
    dynamic=(~a.pin).sum()
    anchors=orig[a.pin[orig]]
    for percent in (50,25,10):
        target=round(dynamic*percent/100)
        while (need:=len(np.unique(f))-len(anchors)-target)>0:
            e=np.sort(np.concatenate((f[:,[0,1]],f[:,[1,2]],f[:,[2,0]])),axis=1)
            e,cnt=np.unique(e,axis=0,return_counts=True)
            edge=np.zeros(a.n,bool)
            edge[e[cnt==1]]=True
            # Link condition rejects pinches. Protect the endpoints of every attachment edge.
            neigh=[set() for _ in range(a.n)]
            for i,j in e:
                neigh[i].add(j)
                neigh[j].add(i)
            incident=[[] for _ in range(a.n)]
            for k,tri in enumerate(f):
                for j in tri:
                    incident[j].append(k)
            index=np.flatnonzero(~a.pin[e].any(1)&~seam[e].any(1)&((cnt==1)|~edge[e].all(1)))
            dist=np.linalg.norm(pos[e[index,0]]-pos[e[index,1]],axis=1)
            order=index[np.argsort(dist,kind='stable')]
            remap=np.arange(a.n)
            busy=set()
            before=area(uv)
            changes=0
            for k in order:
                i,j=e[k]
                if i in busy or j in busy or len(neigh[i]&neigh[j])!=cnt[k]:
                    continue
                for u,v in [(i,j),(j,i)]:
                    if edge[u] and not edge[v]:
                        continue
                    ids=np.array([q for q in incident[u] if v not in f[q]],int)
                    if not len(ids):
                        continue
                    new=uv[ids].copy()
                    new[f[ids]==u]=tex[v]
                    if np.any(area(new)*before[ids]<=0):
                        continue
                    busy.update(neigh[u]|neigh[v])
                    remap[u]=v
                    changes+=1
                    break
                if changes==need:
                    break
            if changes==0:
                break
            mapped=remap[f]
            uv[f!=mapped]=tex[mapped[f!=mapped]]
            valid=(mapped!=np.roll(mapped,1,axis=1)).all(1)
            f,uv=mapped[valid],uv[valid]
        ids=np.unique(f)
        assert np.array_equal(anchors,ids[a.pin[ids]])
        assert len(np.unique(np.sort(f,axis=1),axis=0))==len(f) and np.all(abs(area(uv))>1.e-8)
        # Transfer displacement, not absolute positions. Retained vertices have identity weights.
        dist,links=cKDTree(pos[ids]).query(pos,k=3)
        w=1/np.maximum(dist,1.e-9)**2
        w/=w.sum(1)[:,None]
        w[ids]=[1,0,0]
        assert np.array_equal(ids[links[ids,0]],ids)
        mesh(p/f'q{percent}.mesh',a,f,uv,ids,links,w)
        print(p.name,percent,'dynamic',len(ids)-len(anchors),'target',target,'support',len(anchors),'tri',len(f),flush=True)


def shell(a,p):
    coords=a.skin[a.ids]
    _,ind,inv=np.unique(np.floor(coords/.035),axis=0,return_index=True,return_inverse=True)
    tri=inv[a.faces]
    tri=tri[(tri!=np.roll(tri,1,axis=1)).all(1)]
    tri=tri[np.unique(np.sort(tri,axis=1),axis=0,return_index=True)[1]]
    ids,idx=np.unique(tri,return_inverse=True)
    write(p/'shell.body',a.ids[ind[ids]],idx.ravel())
    print(p.name,'shell',len(ids),len(tri))


def unit(v):
    return v/np.linalg.norm(v,axis=-1,keepdims=True)


def capsules(a,p):
    # Round-ended triangulated proxies, fitted to Anny S only. Each centre follows
    # a fixed patch on the *body*. No use of the cloth trajectory for their motion.
    rings=12
    inputs=[([0,-.025,-.015],[0,-.045,.19],.117)]
    for sign in (-1,1):
        inputs.extend([([.1*sign,-.025,-.07],[.127*sign,-.045,-.31],.078),
                       ([.13*sign,-.045,-.32],[.157*sign,-.022,-.6],.057)])
    def patch(pt):
        centre=np.array(pt)
        z=abs(a.skin[:,2]-centre[2])<.021
        x=abs(a.skin[:,0]-centre[0])<(.10 if pt[0] else .145)
        ids=np.where(z&x&(abs(a.skin[:,1]-centre[1])<.17))[0]
        assert len(ids)>10
        return centre,ids
    inputs=[(patch(u),patch(v),r) for u,v,r in inputs]
    faces=[]
    # Rings at -60,-30,0 and 0,30,60 degrees plus the two poles.
    for i in range(len(inputs)):
        base=i*(rings*6+2)
        for u in range(rings):
            v=(u+1)%rings
            faces += [[base,base+1+v,base+1+u],[base+1+6*rings,base+1+5*rings+u,base+1+5*rings+v]]
            for j in range(5):
                k=base+1+j*rings
                faces+=[[k+u,k+v,k+u+rings],[k+v,k+v+rings,k+u+rings]]
    write(p/'caps.body',np.arange(len(inputs)*(6*rings+2)),np.array(faces).ravel())
    for key in ['rapid_squats','stand','reversals']:
        frames=a.clips[key]
        def sample(pair):
            centre,ids=pair
            return centre+frames[:,ids].astype(float).mean(1)-a.skin[ids].mean(0)
        pts=[]
        phi=np.arange(rings)*2*np.pi/rings
        for u,v,r in inputs:
            x,y=sample(u),sample(v)
            axis=unit(y-x)
            side=unit(np.cross(axis,[1,0,0]))
            circle=side[:,None,:]*np.cos(phi)[:,None]+np.cross(axis,side)[:,None,:]*np.sin(phi)[:,None]
            pts.append((x-axis*r)[:,None,:])
            for i,z in enumerate(np.deg2rad([-60,-30,0,0,30,60])):
                pts.append(((x if i<3 else y)+axis*r*np.sin(z))[:,None,:]+r*np.cos(z)*circle)
            pts.append((y+axis*r)[:,None,:])
        write(p/(key+'.caps'),np.concatenate(pts,axis=1).reshape(-1,3))


if __name__=='__main__':
    room,dst=map(Path,sys.argv[1:])
    for item in ['W30','W44']:
        model=Input(room,item)
        folder=dst/item
        shell(model,folder)
        capsules(model,folder)
        simplify(model,folder)
