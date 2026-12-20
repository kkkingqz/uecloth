"""Measure sewn material markers in world and transported body frames."""
from tracks import Path, sys, np, source, unit, dot, save, rigs, KEYS, CLIPS, ProcessPoolExecutor
from axial_room import garment, item, patterns, previous, Geometry
from inputs import strain
from tracks import SimpleNamespace, column, cap, follow_skin

SAMPLES={'raise':[0,45,90,135,180],'bend':[0,45,90,135,180],
             'reach':[0,117,167,212,248,293],'squat':[0,34,41,44,60,95],
             'flex':[0,45,90,135,180],'pull':[0,60,75,90,120,150]}


class Track:
    def __init__(self,out,code,b,clip):
        self.code=code
        folder=out/'tracks'/f'{code}_{b}_{clip}'
        def read(name):
            return np.load(folder/(name+'.npy'),mmap_mode='r')
        self.body,self.y,self.t=map(read,['skin','guide','matrices'])
        g,pin=garment(out,code,b)
        self.g,self.pin=g,pin
        self.zones=z={}
        rig=np.load(rigs/b/'rig.npz')
        self.geo=Geometry(previous/'geometry.so',rig['faces'],g)
        if code=='W22':
            a=np.load(folder/'arm.npz')
            d,e,w=a['stations'],a['elbow'],a['wrist']
            self.j=a['joints'][:2]
            self.ax=unit(-np.diff(rig['bone_heads_cm'][a['joints']],axis=0))
            self.alpha=np.clip(.5+(d-e)/90,0.,1.)[:,None]
            z['cap']=np.flatnonzero(pin)
            for name,h in [('upper',(d>e-85)&(d<e-45)),('elbow',abs(d-e)<20),
                           ('forearm',abs(d-(e+w)/2)<20),('wrist',abs(d-w)<18)]:
                z[name]=np.flatnonzero(h)
            for k,s in [('outer',1),('inner',-1)]:
                z[k]=np.flatnonzero((abs(d-e)<24)&(s*np.cos(a['phi'])>.5))
            z['cuff']=np.unique(g['hem'])
        else:
            self.m,_,_=source(out,code,b,clip)
            self.slide=read('slide')
            _,info=item(patterns,code)
            for p in ['front','back']:
                hem=g['labels'][info['contours'][p+'.hem']]
                z[p]=hem
                for side,s in [('L',1),('R',-1)]:
                    z[p+side]=hem[s*self.y[0,hem,0]>0]
                for label,h in zip(('high','mid'),(185,355) if code=='W21' else (85,220)):
                    z[p+'_'+label]=np.unique(g['labels'][(g['panel']==p)&(abs(g['uv'][:,1]-h)<22)])
            if code=='W21':
                for side,s in [('L',1),('R',-1)]:
                    z['strap'+side]=np.flatnonzero(pin&(s*self.y[0,:,0]>0))
                    z['armhole'+side]=np.unique(np.concatenate([g['labels'][info['contours'][p+'.armhole_'+side]] for p in ('front','back')]))
            else:
                z['belt']=np.flatnonzero(pin)
        assert all(len(indices)>0 for indices in z.values())
        self.tris={k:np.flatnonzero(np.isin(g['f'],v).any(1)) for k,v in z.items()}

    def axis(self,i):
        m=self.t[i,:,:,:3].astype(float)
        if self.code=='W22':
            u,v=np.einsum('nij,nj->ni',m[self.j],self.ax)
            return unit(u+(v-u)*self.alpha)
        return unit(self.m.cloth@m[:,:,2])

    def lower(self,i,y,reference,ids):
        if self.code!='W44':
            return dict(pelvis_mm='',thigh_mm='')
        def height(t,pose,indices):
            mat=t[indices].astype(float)
            return dot(pose[ids]-10.*mat[:,:,3],mat[:,:,2])
        sides=self.y[0,ids,0]>0
        def difference(left,right):
            indices=np.where(sides,left,right)
            return (height(self.t[i],y,indices)-height(self.t[0],reference,indices)).mean()
        return dict(pelvis_mm=difference(1,21),thigh_mm=difference(2,22))

    def unloaded(self,i,clip):
        # Match V08.1 free. Keep bounded inertia, turn off the compression and carry layer.
        m=self.m
        pose=SimpleNamespace(matrix_cm=self.t[i],step=CLIPS[clip][1]+i,reset=False)
        x,d,_=m.reader.at(pose)
        mat=self.t[i].astype(float)
        m.ins.v=np.ascontiguousarray(m.fix(m.shell@column(mat)*10,mat))
        ix=np.flatnonzero(np.any(d!=0,axis=1))
        x[ix]+=cap(d[ix],m.ins.distance(x[ix]))
        y=m.geo.correct(x,follow_skin(m,pose,x,0.),m.warp)
        return x,y

    def quality(self,i,y):
        x=self.body[i].astype(float)
        a,b=self.geo.pairs(x,[y])[0,:2]
        gap=self.geo.closest(x,y)[0]
        return dict(body_pairs=a,self_pairs=b,min_gap_mm=gap.min(),inside=(gap<0).sum(),
                    near_pct=100*(abs(gap)<5).mean(),p95_gap_mm=np.percentile(abs(gap),95))


def compare(job):
    out,code,b,key=job
    m=Track(out,code,b,key)
    rows=[]
    for i in SAMPLES[key]:
        y=m.y[i].astype(float)
        x=m.body[i].astype(float)
        control=m.geo.correct(x,y,m.g['work_ratio'])
        follow=m.geo.correct(x,y+m.slide[i],m.g['work_ratio'])
        free,cloth=m.unloaded(i,key)
        fa,fb=m.geo.pairs(free,[cloth])[0,:2]
        local=m.axis(i)
        if i==0:
            start=dot(control-y,local)
            first=follow
            bias=dot(control-cloth,local)
        quality=m.quality(i,follow)
        for zone,ids in m.zones.items():
            rows.append(dict(item=code,body=b,clip=key,frame=i,zone=zone,n=len(ids),
                             guide_z_mm=(y-m.y[0])[ids,2].mean(),
                             command_mm=dot(m.slide[i],local)[ids].mean(),
                             correction_mm=(dot(control-y,local)-start)[ids].mean(),
                             slide_mm=dot(follow-control,local)[ids].mean(),pressure_mm=(dot(control-cloth,local)-bias)[ids].mean(),
                             free_body_pairs=fa,free_self_pairs=fb,**m.lower(i,follow,first,ids),**quality))
    print(code,b,key,len(rows),flush=True)
    return rows


if __name__=='__main__':
    out=Path(sys.argv[1])
    jobs=[(out,k,b,c) for b in 'SBT' for k in ['W21','W44'] for c in KEYS[k]]
    with ProcessPoolExecutor(max_workers=5) as pool:
        save(out/'metrics/follow.csv',[r for rows in pool.map(compare,jobs) for r in rows])
