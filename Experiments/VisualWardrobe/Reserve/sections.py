"""Oriented support sections with stable endpoint IDs on two neutral surfaces."""
import numpy as np
from scipy.spatial import ConvexHull


def planes(rig):
    j=dict(zip(rig['labels'],rig['bone_heads_cm']*10))
    for key in ['bust','waist','hips']:
        yield key,np.array([0.,j['pelvis.L'][1],rig[key+'_z']*10]),np.array([0.,0.,1.])
    for side in ['.L','.R']:
        for name,first,last,u in [
            ('upperarm','upperarm01','lowerarm01',.46), ('forearm','lowerarm01','wrist',.48),
            ('wrist','lowerarm01','wrist',.84), ('thigh','upperleg01','lowerleg01',.43),
            ('knee','lowerleg01','foot',0), ('calf','lowerleg01','foot',.36)]:
            a=j[first+side]
            axis=j[last+side]-a
            yield name+side,a+u*axis,axis/np.linalg.norm(axis)


def chain(v,f,origin,normal):
    # Interpolate across original edges. Keep disconnected arms out of torso girths.
    d=(v-origin)@normal
    s=d[f]>0
    ids=f[s.any(1)&~s.all(1)]
    edges=ids[:,[[0,1],[1,2],[2,0]]]
    pairs=np.sort(edges[(d[edges[:,:,0]]>0)!=(d[edges[:,:,1]]>0)],axis=-1)
    unique,links=np.unique(pairs,axis=0,return_inverse=True)
    graph=[[] for _ in unique]
    for i,j in links.reshape(-1,2):
        graph[i].append(j)
        graph[j].append(i)
    if not all(len(g)==2 for g in graph):
        raise ValueError('Сечение не распадается на замкнутые контуры')
    a,b=unique.T
    t=d[a]/(d[a]-d[b])
    points=v[a]+t[:,None]*(v[b]-v[a])
    axis=np.eye(3)[np.argmin(abs(normal))]
    x=np.cross(axis,normal)
    x/=np.linalg.norm(x)
    y=np.cross(normal,x)
    uv=(points-origin)@np.stack([x,y]).T
    loops=[]
    seen=set()
    for seed in range(len(unique)):
        if seed in seen:
            continue
        indices=[]
        k=seed
        while k not in seen:
            indices.append(k)
            seen.add(k)
            left,right=graph[k]
            k=right if left in seen else left
        if seed not in graph[indices[-1]]:
            raise ValueError('Контур сечения не замкнулся')
        p=uv[indices]
        a,b=p.T
        c,e=np.roll(p,-1,axis=0).T
        select=(b>0)!=(e>0)
        hits=a[select]-b[select]*(c-a)[select]/(e-b)[select]
        if np.count_nonzero(hits>0)%2:
            area=(a@e-b@c)*.5
            loops.append((abs(area),indices if area>0 else indices[::-1]))
    if not loops:
        return None
    area,idx=max(loops)
    p=points[idx]
    if np.max(abs((p-origin)@normal))>=1.e-6:
        raise ValueError('Точки сечения не лежат в плоскости')
    length=np.linalg.norm(p-np.roll(p,1,axis=0),axis=1).sum()
    return dict(edges=unique[idx],fraction=t[idx],xyz=p),dict(points=len(idx),area_mm2=area,
        length_mm=length,hull_mm=ConvexHull(uv[idx]).area,loops=len(loops))


def measure(body,folder,rig,dense,reserve):
    records=[]
    landmarks=[]
    arrays={}
    for i,key in enumerate(rig['labels']):
        if key.split('.')[0] in ('root','neck01','upperarm01','lowerarm01','wrist','upperleg01','lowerleg01','foot'):
            x,y,z=rig['bone_heads_cm'][i]*10
            landmarks.append(dict(body=body,name=key,origin='skeleton',id=i,x_mm=x,y_mm=y,z_mm=z))
    for name,p,n in planes(rig):
        arrays[name+'_plane']=np.r_[p,n]
        for source,v,f in [('skin',dense['vertices_cm']*10,dense['faces']),('reserve',reserve['v'],reserve['f'])]:
            result=chain(v,f,p,n)
            if result is None:
                records.append(dict(body=body,section=name,surface=source,points=0,area_mm2='',length_mm='',hull_mm='',loops=0))
                continue
            data,stats=result
            prefix=name+'_'+source
            arrays.update({prefix+'_'+k:z for k,z in data.items()})
            records.append(dict(body=body,section=name,surface=source,**stats))
            if source=='skin' and name in ('bust','waist','hips'):
                xyz=data['xyz']
                for code,axis,sign in [('front',1,-1),('back',1,1),('left',0,1),('right',0,-1)]:
                    k=int(np.argmax(sign*xyz[:,axis]))
                    x,y,z=xyz[k]
                    landmarks.append(dict(body=body,name=name+'.'+code,origin=prefix,id=k,x_mm=x,y_mm=y,z_mm=z))
    np.savez_compressed(folder/'sections.npz',**arrays)
    return records,landmarks
