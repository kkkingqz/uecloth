"""Local diagnostic records. Input poses and surface depths are in centimetres."""
import multiprocessing as mp
import sys,time,ctypes as ct,csv,hashlib,os,json
from pathlib import Path
import numpy as np
from concurrent.futures import ProcessPoolExecutor
from validate import rows,trace

def norm(x):return np.linalg.norm(x,axis=-1)
def unit(x):return x/np.maximum(norm(x)[...,None],1e-14)
def q(x):return np.percentile(x,95)
def load(d,key,r):
    g=dict(np.load(r['fixed_file']))
    av=Path(r['avatar'])
    top=np.load(av/'topology.npz')
    shape=np.load(av/'A.npz')
    body=np.ascontiguousarray(shape['vertices_cm'],'f')
    faces=np.ascontiguousarray(top['faces'],'i')
    with (d/(key+'.skin')).open('rb') as s:
        m,n,_,_=np.fromfile(s,'i',4)
        g['caps']=np.fromfile(s,'f',m*2).reshape(2,m)
        active=np.fromfile(s,'i',n*3).reshape(-1,3)
    p,b,c=body[active].transpose(1,0,2)
    normal=np.zeros_like(body)
    np.add.at(normal,active.ravel(),np.repeat(np.cross(b-p,c-p),3,axis=0))
    g['normal']=unit(normal)
    g['body']=body
    g['faces']=faces
    g['joints']=dict(zip(top['labels'],shape['bone_heads_cm']))
    return g

def skin(g,z):
    return g['body']-z[:,None]*g['normal'] if len(z) else g['body']

def metrics(g,x):
    t=g['tri']
    edges=np.vstack([t[:,[k,k-1]] for k in range(3)])
    adj={(i,j):k%len(t) for k,(i,j) in enumerate(edges)}
    l,r=np.array([(k,adj[j,i]) for (i,j),k in adj.items() if i<j and (j,i) in adj]).T
    uv=g['uv'][g['panels']]
    uv=uv[:,1:]-uv[:,:1]
    u,v,w=x[t].astype(float).transpose(1,0,2)
    normals=unit(np.cross(v-u,w-u))
    angles=np.degrees(np.arccos(np.clip((normals[l]*normals[r]).sum(1),-1,1)))
    a,b=(np.linalg.inv(uv)@np.stack([v-u,w-u],axis=1)).transpose(1,0,2)
    weft,warp=norm(a),norm(b)
    shear=np.degrees(np.arcsin(np.clip(abs((unit(a)*unit(b)).sum(1)),0,1)))
    e=g['edges']
    peak=norm(x[e[:,1]].astype(float)-x[e[:,0]])/g['cap']
    ratios=np.maximum(weft/g['scale'][0],warp/g['scale'][1])
    over=np.maximum(ratios,peak[np.unique(np.sort(edges,axis=1),axis=0,return_inverse=True)[1].reshape(3,-1)].max(0))
    assert np.array_equal(e,np.unique(np.sort(edges,axis=1),axis=0))
    area=np.abs(np.linalg.det(uv))
    return dict(peak=over.max(),weft95=q(weft),warp95=q(warp),weft_max=max(weft),warp_max=max(warp),
                seam_peak=peak[g['seam']].max(),over_pct=100*area[over>1].sum()/area.sum(),
                fold95=q(angles),fold_max=max(angles),shear95=q(shear),fold90=int(sum(angles>90)))

def analyze(args):
    d,out,lib,key,mode,label,r=args
    start=time.monotonic()
    g=load(d,key,r)
    x,z=trace(d,key,mode,label)
    times=np.genfromtxt(d/(label+'.csv'),delimiter=',',names=True)
    assert len(x)==len(times)==331 and np.isfinite(x).all() and np.isfinite(z).all()
    assert times['max_skin_error_cm'].max()<.0001 and (times['substeps'][1:]==2).all()
    assert np.array_equal(x[0],np.load(r['position_file'])['welded_m']*100)
    assert np.all(z[0]==0) and (not z.size or np.all((z>=0)&(z<=g['caps'][int(int(mode)>=2)])))
    t=g['tri']
    uv=g['uv'][g['panels']]
    area=.5*abs(np.linalg.det(uv[:,1:]-uv[:,:1]))
    mat=np.empty((331,9),float)
    body=np.ascontiguousarray(g['body'],float)
    normal=np.ascontiguousarray(g['normal'],float)
    faces=g['faces']
    observe=ct.CDLL(str(lib)).observe
    observe.argtypes=[ct.c_int]*6+[ct.c_void_p]*7
    observe.restype=None
    assert t.dtype==np.int32 and t.flags.c_contiguous
    observe(x.shape[1],len(body),len(t),len(faces),331,x.strides[0]//4,x.ctypes.data,t.ctypes.data,
            faces.ctypes.data,body.ctypes.data,normal.ctypes.data,area.ctypes.data,mat.ctypes.data)
    contact,patch,depth,fold,tissue,flip,baseline,worst,hard=mat.T
    assert not any(mat[0,:6])
    speed=norm(np.diff(x,axis=0))*600
    indent=z.max(axis=1,initial=0)*10
    last=x[-1]
    disp=norm(last-x[-61])*10
    j=g['joints']
    cuff=[]
    for side,name in [('L','left'),('R','right')]:
        p=j['wrist.'+side]
        cuff.append((x[:,g[name]].mean(1)-p)@unit(p-j['lowerarm01.'+side])*10)
    hem=g['idx'][np.isclose(g['uv'][:,1],g['uv'][:,1].max())]
    drop=(x[0,hem,2].mean()-x[:,hem,2].mean(axis=1))*10
    timer=times['skin_ms']+times['chaos_ms']
    summary=dict(case=r['case'],start=r['mode'],mode=int(mode),rep=int(label[-1]),
        sha256=hashlib.sha256((d/(label+'.bin')).read_bytes()).hexdigest(),
        body_frames=np.count_nonzero(contact),body_end=contact[-1],body_last60=np.count_nonzero(contact[-60:]),
        first_hit=int(np.argmax(contact>0)) if contact.any() else -1,
        area_max=patch.max(),depth_max=depth.max(),depth_end=depth[-1],self_frames=np.count_nonzero(fold),
        self_end=fold[-1],skin_frames=np.count_nonzero(tissue),skin_end=tissue[-1],flip_frames=np.count_nonzero(flip),
        flip_end=flip[-1],baseline=baseline[0],hard_end=hard[-1],peak_indent=indent.max(),
        indent=indent[-1],indent_med60=np.median(indent[-60:]),indent95=q(z[-1][z[-1]>0]*10) if z[-1].any() else 0.,
        drift95=q(disp),speed95=q(speed[-60:]),speed_med=np.median(speed[-60:]),
        hem=drop[-1],cuff=np.mean(cuff,axis=0)[-1],cuff_start=np.mean(cuff,axis=0)[0],
        prep_ms=times['prep_ms'][0]+times['init_ms'][0],step50=np.median(timer[30:]),
        step95=q(timer[30:]),step99=np.percentile(timer[30:],99),**metrics(g,last))
    np.savez(out/(label+'.npz'),frames=mat,speed=np.percentile(speed,95,axis=1),indent=indent,drop=drop,cuff=cuff)
    tmp=out/(label+'.tmp')
    tmp.write_text(json.dumps(summary,default=float))
    tmp.rename(out/(label+'.json'))
    return label,round(time.monotonic()-start,2),int(summary['body_frames']),round(summary['indent'],2)

def main(d,out,lib,workers):
    out.mkdir(exist_ok=True)
    selected={r['case']+'_'+r['mode']:r for r in csv.DictReader((d/'selected.csv').open())}
    pending=rows(d)
    with ProcessPoolExecutor(workers,mp_context=mp.get_context('fork')) as pool:
        while pending:
            ready=[]
            for key,m,l in pending[:workers*2]:
                if (out/(l+'.json')).exists():continue
                if (d/(l+'.csv')).exists() and (d/(l+'.csv')).stat().st_size>10000:
                    ready.append((d,out,lib,key,m,l,selected[key]))
            if ready:
                for result in pool.map(analyze,ready):print(*result,flush=True)
            else:time.sleep(2)
            pending=[r for r in pending if not (out/(r[2]+'.json')).exists()]
            if pending and 'TRP_RELEASE_FAILED' in (d/'console.log').read_text():raise RuntimeError('incomplete')
if __name__=='__main__':main(*map(Path,sys.argv[1:4]),int(sys.argv[4]))
