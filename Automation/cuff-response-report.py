"""Local diagnostics for paired moving cuffs, independent of the UE display."""
from pathlib import Path
import numpy as np
import subprocess,sys,re
out=Path(sys.argv[1]).resolve()
for source,target in (('cuff-gap','gap'),('skin-intersections','inspect')):
    subprocess.run(['g++','-std=c++17','-O3','-fopenmp',str(Path(__file__).with_name(source+'.cpp')),'-o',str(out/target)],check=True)

def check(d):
    subprocess.run(['sha256sum','--quiet','-c','SHA256SUMS'],cwd=d,check=True)

def rings(rows,sides):
    a=np.arange(rows*sides).reshape(rows,sides)[:-1].ravel()
    b=a-a%sides+(a+1)%sides
    return np.stack([a,b,b+sides,a,b+sides,a+sides],1).reshape(-1,3)

def gap(d,key,x,skin,cloth):
    ids,inv=np.unique(np.r_[skin,cloth].ravel(),return_inverse=True)
    tmp=d/(key+'.mesh')
    with tmp.open('wb') as f:
        np.array([len(ids),len(skin),len(cloth),len(x)],'<i4').tofile(f)
        inv.astype('<i4').tofile(f)
        x[:,ids].astype('<f4').tofile(f)
    csv=d/(key+'-gap.csv')
    with csv.open('w') as f:subprocess.run([out/'gap',tmp],stdout=f,check=True)
    tmp.unlink()
    data=np.loadtxt(csv,delimiter=',')
    assert len(data)==len(x)
    return data[:,1],data[:,2]

def sparse():
    d=out/'ArmResolution'
    check(d)
    times=dict(re.findall(r'TRP_SLEEVE_CASE (\S+) ([.\d]+)s',(d/'run.log').read_text()))
    def load(kind,rep):
        x=np.fromfile(d/f'{kind}-{rep}.f32','<f4').reshape(356,-1,3)
        assert np.isfinite(x).all()
        return x[:,:-504].reshape(356,29,-1,3),x[:,-504:]
    ref=load('full',0)[0]
    coarse=load('sparse',0)[0]
    for i in range(1,4):
        full,garment=load('full',i)
        low,other=load('sparse',i)
        # Interpolate contact displacement over the detailed unloaded motion.
        delta=low-coarse
        lifted=ref.copy()
        lifted[:,:,::2]+=delta
        lifted[:,:,1::2]+=.5*(delta+np.roll(delta,-1,axis=2))
        error=np.linalg.norm(lifted[60:]-full[60:],axis=-1)*10
        print('repeat',i,'error mm mean p95 max',np.round([error.mean(),np.percentile(error,95),error.max()],4),
              'peak (frame, row, col)',np.add(np.unravel_index(error.argmax(),error.shape),[60,0,0]))
        for label,y,cloth in [('full',full,garment),('sparse',low,other),('transferred',lifted,other)]:
            cols=y.shape[2]
            g,h=gap(d,f'{label}-{i}',np.concatenate((y.reshape(356,-1,3),cloth),1),rings(29,cols),rings(21,24)+29*cols)
            print(label,'min gap mm',round(g.min(),4),'hits fit/moving',*(np.count_nonzero(z) for z in (h[:60],h[60:])))
    for label in ('full','sparse'):
        values=[float(times[f'{label}-{i}']) for i in range(1,4)]
        print(label,'seconds',values,'median',np.median(values))

def whole(d):
    check(d)
    def load(key):
        return np.memmap(d/(key+'.raw'),dtype='<f4',mode='r').reshape(721,13988,3)
    ref,x=load('control'),load('belt')
    data=np.loadtxt(d/'recovery.csv',delimiter=',',skiprows=1)
    rig=np.load(d/'rig.npz')
    top=np.load(Path((d/'input.txt').read_text().strip())/'topology.npz')
    assert list(top['labels']).index('lowerarm01.L')==50
    center=x[0,13668:13828].reshape(5,32,3).mean(1)
    axis=center[4]-center[0]
    axis/=np.linalg.norm(axis)
    r=x[0,:13348]-center[2]
    z=r@axis
    r-=z[:,None]*axis
    radius=np.linalg.norm(r,axis=1)
    mid=(abs(z)<1.6)&(radius<5)
    near=(abs(z)<10)&(radius<5)
    faces=np.fromfile(d/'whole.bin','<i4',26692*3,offset=8+16*13348).reshape(-1,3)
    patch=faces[near[faces].any(1)]
    normals=np.einsum('fij,nj->fni',rig['pose'][:,50,:3,:3],r[mid]/radius[mid,None])
    delta=(ref[:,:13348][:,mid]-x[:,:13348][:,mid])*10
    depth=(delta*normals).sum(-1)
    tangent=np.linalg.norm(delta-depth[:,:,None]*normals,axis=2)
    print(d.name,'depth/slide at 90 and 540 mm',np.round(np.c_[depth.mean(1),tangent.mean(1)][[90,540]],3),
          'peaks',np.round([depth.max(),tangent.max()],3),'loss ml at 90,540,720',data[[90,540,720],1].round(3))
    # Check the change of signed volume on all affected faces, relative to
    # the actually recorded mesh. Unchanged triangles cancel identically.
    ids,idx=np.unique(patch.ravel(),return_inverse=True)
    def volume(y):
        a,b,c=y[:,ids].astype(float)[:,idx.reshape(-1,3)].transpose(2,0,1,3)
        return np.einsum('ijk,ijk->i',a,np.cross(b,c))/6
    baseline=volume(x)
    for j,key in enumerate(('belt','rim25','rim50')):
        y=load(key)
        assert np.isfinite(y).all() and np.array_equal(y[:,13348:],x[:,13348:])
        g,h=gap(d,key,y,patch,rings(5,32)+13668)
        with (d/(key+'-all.csv')).open('w') as f:
            subprocess.run([out/'inspect',key+'.raw'],cwd=d,stdout=f,check=True)
        hits=np.loadtxt(d/(key+'-all.csv'),delimiter=',')
        # A detached or collapsed band can leave the forearm patch.
        # Keep the complete body test authoritative for every frame.
        assert np.all(h<=hits[:,1])
        if np.any(h!=hits[:,1]):
            print(key,'frames with contacts outside measured patch',np.count_nonzero(h!=hits[:,1]))
        h=hits[:,1]
        g[h>0]=0.
        gain=abs(volume(y)-baseline)
        target=data[:,1]*j*.25
        print(key,'gap min mm',round(g.min(),4),'frames with crossings',np.count_nonzero(hits,axis=0),
              'gain ml at 90',round(gain[90],3),'max volume deviation ml',round(abs(gain-target).max(),4),
              'peak rim mm',round(data[:,j+1].max()*10,3) if j else 0)
        np.savetxt(d/(key+'-profile.csv'),np.c_[data[:,0],depth.mean(1),tangent.mean(1),data[:,1],gain,g,h],
                   header='frame,depth_mm,slide_mm,lost_ml,recovered_ml,gap_mm,hits',delimiter=',',fmt='%.7f')

if len(sys.argv)<3 or sys.argv[2]=='arm':sparse()
if len(sys.argv)<3 or sys.argv[2]!='arm':
    for d in sorted(out.glob(sys.argv[2] if len(sys.argv)>2 else 'Depth*')):
        whole(d)
