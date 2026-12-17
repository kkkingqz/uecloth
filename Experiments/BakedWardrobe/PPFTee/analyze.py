"""Compare native PPF accepted steps and output frames against both P1 and PPF."""
import ctypes as ct
from pathlib import Path
import sys
import tomllib
import numpy as np
from model import Model, norm, table


class Checker:
    def __init__(self,v,g,tri):
        lib=self.lib=ct.CDLL(str(v/'check.so'))
        I,P=ct.c_int,ct.c_void_p
        lib.init_check.argtypes=[I,P,I,P]
        lib.init_check.restype=P
        lib.check_frame.argtypes=[P]*5
        lib.check_frame.restype=None
        lib.end_check.argtypes=[P]
        lib.end_check.restype=None
        tri=np.ascontiguousarray(tri,'i')
        cloth=np.ascontiguousarray(g.tri,'i')
        self.ptr=lib.init_check(len(cloth),cloth.ctypes.data,len(tri),tri.ctypes.data)
    def check(self,*arrays):
        assert len(arrays)==3 and all(a.dtype=='d' and a.flags.c_contiguous for a in arrays)
        out=np.empty(3,dtype='i')
        self.lib.check_frame(self.ptr,*(a.ctypes.data for a in arrays),out.ctypes.data)
        return out
    def close(self):
        self.lib.end_check(self.ptr)


def audit(folder,k,case,data):
    src=folder/'session'
    b=src/'bin'
    n=len(data['start'])
    pts=np.vstack([data['start'],data['body'][0]])
    lookup={tuple(v):j for j,v in enumerate(pts)}
    packed=np.fromfile(b/'vert.bin','<f8').reshape(-1,3)
    order=np.array([lookup[tuple(v)] for v in packed])
    np.testing.assert_array_equal(np.sort(order),np.arange(len(pts)))
    tri=np.fromfile(b/'tri.bin','<u8').reshape(-1,3)
    np.testing.assert_array_equal(order[tri],np.vstack([data['tri'],data['faces']+n]))
    np.testing.assert_array_equal(np.fromfile(b/'rest_vert_mask.bin','u1'),order<n)
    rest=np.fromfile(b/'rest_vert.bin','<f8').reshape(-1,3)
    np.testing.assert_array_equal(rest[np.argsort(order)[:n]],data['rest'])
    cap=np.fromfile(b/'param/tri-strain-limit.bin','<f4')
    np.testing.assert_allclose(cap[:len(data['tri'])],0 if case in ('open','stiff') else .30)
    np.testing.assert_allclose(cap[len(data['tri']):],0)
    for key,value in [('young-mod',600 if case=='stiff' else 60),('friction',0 if case=='slide' else .30),
                      ('contact-gap',.001),('contact-offset',.00075)]:
        field=np.fromfile(b/'param'/f'tri-{key}.bin','<f4')
        np.testing.assert_allclose(field[:len(data['tri'])] if key=='young-mod' else field,value)
    param=tomllib.loads((src/'param.toml').read_text())['param']
    np.testing.assert_allclose(param['dt'],1/(480 if case=='fine' else 120))
    assert param['fps']==60 and param['gravity']==[0.,0.,-9.81]
    pin=order[np.fromfile(b/'pin-ind-0.bin','<u8')]-n
    np.testing.assert_array_equal(np.sort(pin),np.arange(len(pts)-n))
    info=tomllib.loads((src/'info.toml').read_text())
    body=data['body']
    indices=np.flatnonzero((body[1:]!=body[:-1]).any(axis=(1,2)))+1
    assert len(indices)==info['pin-0']['operation_count']
    for i,j in enumerate(indices):
        op=info[f'pin-0-op-{i}']
        assert op['type']=='move_to' and op['transition']=='linear'
        np.testing.assert_allclose([op['t_start'],op['t_end']],[(29+j)/60,(30+j)/60])
        np.testing.assert_array_equal(np.fromfile(b/f'pin-0-op-{i}.bin','<f8').reshape(-1,3),body[j,pin])
    return np.argsort(order)


def run(p,a,v,k,case):
    m=Model(p,a,k)
    g=m.g
    folder=v/case/k
    data=dict(np.load(v/k/'input.npz'))
    if case in ('direct','relaxed'):
        data['start']=np.load(v/k/(case+'.npy'))
    ids=audit(folder,k,case,data)
    n=len(m.shirt)
    check=Checker(v,g,m.tri)
    rest=data['rest']*100
    e=rest[g.tri[:,1:]]-rest[g.tri[:,:1]]
    inv=np.linalg.inv(np.linalg.cholesky(e@e.transpose(0,2,1)))
    body=data['body']*100
    motion=np.load(p/k/'arms_up.npz')
    run=folder/'run'
    dtype=np.dtype([('time','<f8'),('v','<f4',(len(ids),3))])
    rec=np.memmap(run/'accepted.bin',dtype,mode='r') if (run/'accepted.bin').stat().st_size else np.empty(0,dtype=dtype)
    assert np.all(np.diff(rec['time'])>0)
    stream=np.loadtxt(run/'data/frame_to_time.out',ndmin=2)
    all_rows=[]
    def measure(src,i,time,raw):
        phase=np.clip(time*60-30,0.,180.)
        j=min(int(phase),179)
        u=phase-j
        target=(1-u)*body[j]+u*body[j+1]
        packed=raw[ids].astype(float)*100
        x,y=packed[:n],packed[n:]
        assert np.isfinite(packed).all()
        hits,folds,nominal=check.check(x,y,target)
        d=x[g.tri[:,1:]]-x[g.tri[:,:1]]
        grad=g.inv@d
        lengths=norm(grad)
        ratio,faces,edges=g.limits(x)
        shear=(grad[:,0]*grad[:,1]).sum(1)/np.maximum(lengths.prod(1),1e-12)
        gram=inv@d
        aa,bb=(gram**2).sum(2).T
        cc=(gram[:,0]*gram[:,1]).sum(1)
        sig=np.sqrt(.5*(aa+bb+np.sqrt((aa-bb)**2+4*cc**2)))
        angle=np.interp(phase,np.arange(181),motion['envelope'])*113
        row=dict(stream=src,index=i,time=round(time,9),phase=round(phase,6),angle=round(angle,4),
                 hits=hits,folds=folds,target_hits=nominal,body_error_mm=round(norm(y-target).max()*10,6),
                 sigma=round(sig.max(),8),principal_over=int(sig.max()>1.30),
                 ratio=round(float(ratio),7),over=int(ratio>1),faces=faces,edges=edges,
                 across=round(lengths[:,0].max(),6),along=round(lengths[:,1].max(),6),
                 shear95=round(np.percentile(np.rad2deg(np.arcsin(abs(shear).clip(0,1))),95),5))
        if src=='video':
            pose=motion['transform_cm'][int(round(phase))]
            cuff,side,hem=m.shifts(pose,target,x)
            row.update(cuff=round(cuff,3),side=round(side,3),hem=round(hem,3))
        else:
            row.update(cuff='',side='',hem='')
        all_rows.append(row)
        return x

    frames=[]
    for i,(index,time) in enumerate(stream):
        assert index==i and abs(time-i/60)<1e-7
        frames.append(measure('video',i,time,np.fromfile(run/f'vert_{i}.bin','<f4').reshape(-1,3)))
    np.save(folder/'shirt_cm.npy',frames)
    np.testing.assert_allclose(frames[0],data['start']*100,atol=1e-5)
    for i,r in enumerate(rec):
        measure('accepted',i,r['time'],r['v'])
    check.close()
    table(folder/'detail.csv',all_rows)
    for src in ('video','accepted'):
        rows=[r for r in all_rows if r['stream']==src]
        if not rows:
            continue
        print(k,case,src,len(rows),rows[-1]['time'],max(r['angle'] for r in rows),
              {f:max(r[f] for r in rows) for f in ('ratio','sigma','hits','folds','target_hits','body_error_mm')},flush=True)

if __name__=='__main__':
    run(*map(Path,sys.argv[1:4]),*sys.argv[4:])
