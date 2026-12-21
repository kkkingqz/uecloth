"""V05 Vellum measurements. Frame indices are zero-based, distances are millimetres."""
import ctypes as ct
import csv, json, sys, time
from pathlib import Path
import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from setup_case import matrix, repo

CONTACT='body_skirt body_strap body_loop skirt_self skirt_strap skirt_loop strap_self strap_loop loop_self'.split()
basis=repo/'Artifacts/VisualWardrobe/2026-12-20_11-44-14Z_V02_2_Orientation_Response_Analysis'


def table(path,rows):
    with path.open('w') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def norm(x):
    return np.linalg.norm(x,axis=-1)


def dot(a,b):
    return np.sum(a*b,axis=-1)


def sew_paths(g,m):
    # Close each guide along the skirt's own waistband triangles.
    seg=g['edges']
    mask=np.isin(seg,m['band']).all(1)
    graph=csr_matrix((g['rest'][mask],seg[mask].T),shape=(int(m['n']),)*2)
    paths=[]
    for i in m['centers']:
        a,b=m['top'][i],m['bottom'][i]
        _,pred=dijkstra(graph,directed=False,indices=a,return_predecessors=True)
        chain=[b]
        while chain[-1]!=a:
            j=pred[chain[-1]]
            assert j>=0
            chain.append(j)
        paths.append(chain)
    return paths


def threading(p,m,paths):
    # Signed crossings of the belt centre line with an oriented fan inside
    # each closed guide. Track the material coordinate, including seam wrap.
    loop=p[m['rings'][1]]
    delta=np.roll(loop,-1,axis=0)-loop
    lengths=m['delta']
    u=np.cumsum(lengths)-lengths
    crossings=[]
    positions=[]
    for strip,path in zip(m['guides'],paths):
        outline=np.vstack((p[strip].mean(1),p[path]))
        o=outline.mean(0)
        a=outline-o
        b=np.roll(a,-1,axis=0)
        h=np.cross(delta[:,None],b)
        det=dot(a,h)
        keep=abs(det)>1.e-10
        div=np.where(keep,det,1)
        s=loop[:,None]-o
        q=np.cross(s,a)
        r=dot(s,h)/div
        t=dot(delta[:,None],q)/div
        w=dot(b,q)/div
        hit=keep&(r>=0)&(t>=0)&(r+t<1)&(w>=0)&(w<1)
        crossings.append(int(np.sign(det[hit]).sum()))
        k=np.nonzero(hit)[0]
        positions.append(float(u[k[0]]+lengths[k[0]]*w[hit][0]) if len(k)==1 else np.nan)
    return np.array(crossings),np.array(positions)


def contacts(lib,faces,tri,m,skin,p):
    f=ct.CDLL(str(lib)).inspect
    f.restype=None
    a=[np.ascontiguousarray(x,'i') for x in (faces,tri,m['band'])]
    faces,tri,s=a
    out=np.zeros((len(p),9),'i')
    gap=np.empty((len(p),len(s)))
    index=np.empty(gap.shape,'i')
    weights=np.empty(gap.shape+(3,))
    def ptr(z):
        assert z.flags.c_contiguous and z.dtype in [np.float64,np.int32]
        return ct.c_void_p(z.ctypes.data)
    f(len(skin[0]),len(faces),ptr(faces),len(p[0]),len(tri),ptr(tri),int(m['nf']),
      4*m['rings'].shape[1] if 'rings' in m else 0,len(p),len(s),ptr(s),ptr(skin),ptr(p),
      ptr(out),ptr(gap),ptr(index),ptr(weights))
    assert np.isfinite(gap).all() and np.isfinite(weights).all()
    return out,gap,index,weights


def points(body,faces,idx,weights):
    return np.einsum('ij,ijk->ik',weights,body[faces[idx]])


def frame_data(folder,lib,dest):
    cfg=json.loads((folder/'case.json').read_text())
    b,code=cfg['body'],cfg['code']
    slug=folder.name
    src=matrix/b
    root=folder/'motion'
    path=root/code
    clips=json.loads((root/'clips.json').read_text())
    old=cfg['mode']=='archive'
    m=dict(np.load(folder/'meta.npz'))
    g=dict(np.load(folder/(code+'.npz')))
    rig=np.load(src/'rig.npz')
    faces=rig['faces']
    waist,hip=[float(rig[name+'_z'])*10 for name in ['waist','hips']]
    rest=rig['vertices_cm']*10
    static=rest.copy()
    with np.load(basis/b/'basis.npz') as z:
        static[z['ids']]+=z['stand']
    track=np.load(root/'targets.npz')
    index,poses,mat=track['index'],track['p'],track['m']
    if old:
        cloth=np.load(path/'cloth.npy',mmap_mode='r')
        original=np.load(path/'body.npy',mmap_mode='r')
        ids=np.flatnonzero(rig['mobility']>0)
    else:
        with np.load(path/'trajectory.npz') as z:
            ids=z['ids']
            v=z['x']
            cloth=v[:,len(z['mass']):]
            np.testing.assert_allclose(cloth[0],g['start'],atol=1.e-7)
        assert len(v)==len(index)
        if cfg['rigid']:
            assert abs(v[:,:len(ids)]-v[0,:len(ids)]).max()<1.e-6
        audit=json.loads((path/'audit.json').read_text())
        solver=audit['settings']['solve']
        assert solver['friction']==solver['selffriction']==int(cfg['friction'])
        assert solver['doselfcollisions']==1 and audit['counts']['pressure']==1
        assert 'rest delta mm 34 ' in (path/'solve.log').read_text()
    end=max(a+n for a,n in clips.values())
    labels=[None]*end
    for name,(a,n) in clips.items():
        labels[a:a+n]=[name]*n
    # Historical blocks include unrelated motions between settle and squat.
    top=m['top']
    band=m['band']
    cases=[]
    payload=[]
    has='rings' in m
    guides=sew_paths(g,m) if has else []
    keys=set([0,30,34,46,60,62,90,120])
    for a,n in clips.values():
        keys.update([a,a+n//2,a+n-1])
    anchors=None
    skin_ids=np.flatnonzero((rest[:,2]>hip-110)&(rest[:,2]<waist+110)&(rig['mobility']>0))
    t0=time.monotonic()
    for lo in range(0,end,18):
        sl=slice(lo,min(end,lo+18))
        if not any(labels[sl]):
            continue
        skin=np.ascontiguousarray(poses[index[sl]],float)*1000
        if old:
            skin[:]=original[sl]*1000.
        else:
            skin[:,ids]=v[sl,:len(ids)].astype(float)*1000
        p=np.ascontiguousarray(cloth[sl],float)*1000
        hits,gaps,idx,weights=contacts(lib,faces,g['f'],m,skin,p)
        for j,c in enumerate(p):
            k=lo+j
            if labels[k] is None:
                continue
            ref=static if k<=120 else poses[index[k]].astype(float)*1000
            local=(c-mat[k,0,:,3]*10)@mat[k,0,:,:3]
            z=local[band,2]
            q=c[top]
            d=norm(q-np.roll(q,-1,axis=0))
            # Length stored in short folds relative to a four-edge moving chord.
            chord=norm(q-np.roll(q,-4,axis=0))/4
            gather=d.sum()-chord.sum()
            arclength=np.add.reduceat(d,np.arange(8)*len(q)//8)
            current=points(skin[j],faces,idx[j],weights[j])
            before=points(ref,faces,idx[j],weights[j])
            tri=skin[j,faces[idx[j]]]
            axis=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])
            axis/=np.maximum(1.e-12,norm(axis)[:,None])
            inward=dot(before-current,axis)
            # Track drift relative to the same skin material locations from the start of motion.
            if k in (0,46,120):
                anchors=(idx[j].copy(),weights[j].copy())
            baseline=points(skin[j],faces,*anchors)
            near=abs(gaps[j])<=5
            dz=float(np.median(z)-waist)
            item=dict(case=slug,k=k,clip=labels[k],waist_mm=dz,hip_mm=dz+waist-hip,
                tilt_mm=np.ptp(z),left_right_mm=np.median(local[top[:3],2])-np.median(local[top[len(top)//2:len(top)//2+3],2]),
                edge_mm=d.sum(),fold_mm=gather,sector_span_mm=np.ptp(arclength),
                near_pct=100*np.mean(near),gap_mm=np.median(abs(gaps[j])),
                skin_drift_mm=np.median(norm(baseline-current)),
                inward_mm=np.average(inward[near]) if near.any() else '',
                inward_max_mm=np.max(inward[near]) if near.any() else '',
                skin_move_mm=np.median(norm(current-before)),
                belt_mm='',belt_peak='',takeup_mm='',belt_level_mm='',threaded='',slide_mm='',loop_stretch='',
                **dict(zip(CONTACT,hits[j])))
            cross,u=np.empty(0,'i'),np.empty(0)
            if has and not guides:
                loop=c[m['rings']]
                widths=norm(loop-np.roll(loop,-1,axis=1))
                item.update(belt_mm=widths[1].sum(),belt_peak=(widths/m['delta']).max(),
                    belt_level_mm=np.median(local[m['rings'][1],2])-waist)
            if guides:
                cross,u=threading(c,m,guides)
                if k==0:
                    assert (abs(cross)==1).all(),cross
                    first=u.copy()
                loop=c[m['rings']]
                widths=norm(loop-np.roll(loop,-1,axis=1))
                circumference=m['delta'].sum()
                du=(u-first+circumference*.5)%circumference-circumference*.5
                guide=c[m['guides']].mean(axis=2)
                strip=np.concatenate((c[m['top'][m['centers']],None],guide,c[m['bottom'][m['centers']],None]),axis=1)
                item.update(belt_mm=widths[1].sum(),belt_peak=(widths/m['delta']).max(),
                    takeup_mm=widths[1,m['buckle']].sum(),belt_level_mm=np.median(local[m['rings'][1],2])-waist,
                    threaded=int((abs(cross)==1).sum()),slide_mm=np.nanmedian(abs(du)) if np.isfinite(du).any() else '',
                    loop_stretch=norm(np.diff(strip,axis=1)).sum(axis=1).max()/50)
            cases.append(item)
            if k in keys:
                payload.append(dict(frame=k,garment_mm=c.astype('f'),root_cm=mat[k,0],
                    skin_delta_mm=(skin[j,skin_ids]-ref[skin_ids]).astype('f'),sector_mm=arclength,
                    support_tri=idx[j],support_weights=weights[j],gap_mm=gaps[j],
                    contact_mm=current.astype('f'),
                    pressure_proxy_mm=inward,thread=cross,belt_u_mm=u))
    table(dest/(slug+'.csv'),cases)
    np.savez_compressed(dest/(slug+'.npz'),**{key:np.stack([x[key] for x in payload]) for key in payload[0]},
        skin_ids=skin_ids,faces=g['f'],**m)
    print(slug,len(cases),round(time.monotonic()-t0,1),round(cases[-1]['waist_mm'],2),flush=True)


if __name__=='__main__':
    out=Path(sys.argv[1])
    dest=out/sys.argv[2]
    dest.mkdir(exist_ok=True)
    for slug in sys.argv[3:]:
        frame_data(out/slug,out/'contact.so',dest)
