"""Read UE1 assets without modifying the room. Physics proxies are generated separately."""
from pathlib import Path
import sys
import numpy as np
from scipy.spatial import cKDTree


def write(path,*arrays):
    with path.open('xb') as f:
        for a in arrays:
            assert np.isfinite(a).all()
            a=np.ascontiguousarray(a,'<i4' if a.dtype.kind in 'iu' else '<f4')
            np.int32(len(a)).tofile(f)
            a.tofile(f)


class Input:
    def __init__(self,room,key):
        p=room/'S'/key
        lines=(p/'clips.txt').read_text().splitlines()
        with (p/'sf7.bin').open('rb') as f:
            assert tuple(np.fromfile(f,'i',4))==(0x31504653,1,60,len(lines)-1)
            for n in range(2):
                m,v,k=np.fromfile(f,'i',3)
                w=np.fromfile(f,'i',v)
                tri=np.fromfile(f,'i',k).reshape(-1,3)
                uv=np.fromfile(f,'f',v*2).reshape(-1,2)
                f.seek(v*8,1)
                if not n:
                    self.nb=m
                    self.body_faces=w[tri]
            off=f.tell()
        self.n=m
        self.f=w[tri]
        self.uv=uv[tri]*100
        self.clips={}
        for line in lines[1:]:
            clip,_,count,*_=line.split('|')
            shape=(int(count),self.nb+m,3)
            x=np.memmap(p/'sf7.bin','<f4','r',offset=off,shape=shape)
            self.clips[clip]=x
            off+=x.nbytes
        assert off==(p/'sf7.bin').stat().st_size
        with (p/'support.bin').open('rb') as f:
            _,n,j,k=np.fromfile(f,'i',4)
            assert m==n
            self.pin=np.fromfile(f,'u1',m).astype(bool)
            self.weight=np.fromfile(f,'f4',n)
            self.ids=np.fromfile(f,'i4',j)
            self.faces=np.fromfile(f,'i4',k).reshape(-1,3)
        self.skin=self.clips['stand'][0,:self.nb].astype(float)
        self.start=self.clips['stand'][0,self.nb:].astype(float)


def mesh(path,a,f,uv,ids,links=None,w=None):
    back=np.zeros(a.n,'i')
    back[ids]=np.arange(len(ids))
    if links is None:
        links=np.repeat(back[:,None],3,axis=1)
        w=np.zeros_like(links,dtype=float)
        w[:,0]=1
    write(path,ids,back[f].ravel(),uv.reshape(-1,2),links.ravel(),w.ravel())


def initial(room,dst):
    dst.mkdir()
    for key in ('W30','W44'):
        a=Input(room,key)
        p=dst/key
        p.mkdir()
        mesh(p/'full.mesh',a,a.f,a.uv,np.arange(a.n))
        keep=~a.pin[a.f].all(1)
        mesh(p/'trim.mesh',a,a.f[keep],a.uv[keep],np.unique(a.f[keep]))
        write(p/'all.body',a.ids,a.faces.ravel())
        d=cKDTree(a.start[~a.pin]).query(a.skin[a.ids])[0]
        for radius in (60,100,150):
            f=a.faces[(d[a.faces]<=radius/1000).any(1)]
            ids,inv=np.unique(f,return_inverse=True)
            write(p/f'local{radius}.body',a.ids[ids],inv.ravel())
            print(key,radius,len(ids),len(f))


if __name__=='__main__':
    initial(*map(Path,sys.argv[1:]))
