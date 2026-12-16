"""Local edge profiles and garment metrics at shared instants and recorded extrema."""
from records import *
import time,multiprocessing as mp
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'GarmentRelease'))
from analyze import metrics

def edge(meta,z,area,coord):
    up=np.maximum(-z,0)*area
    inward=np.maximum(z,0)*area
    return dict(**meta,points=len(z),rise_mm=-10*z.min(initial=0),depth_mm=10*z.max(initial=0),
                inward_ml=inward.sum(),outward_ml=up.sum(),
                centre_mm=(coord@up)*10/up.sum() if up.sum()>0 else '')

def run(arg):
    d,label=arg
    key,mode,rep=label.rsplit('_',2)
    k=key[-1]
    band=mode!='moving'
    s=baseline(d,k)
    raw,x,z,p,q,y=buffers(d,label)
    m=y.shape[1]
    meta=dict(label=label,figure=k,variant=mode if band else key[6:8],rep=int(rep))
    result=[];records=[];extremes=[]
    vertices=s['rest']
    tri=s['faces']
    a,b,c=vertices[tri].transpose(1,0,2)
    area=np.bincount(tri.ravel(),np.repeat(norm(np.cross(b-a,c-a))/6,3),minlength=m)
    if band:
        file=d/(key+'.band')
        zones=np.fromfile(file,'i',m)
        co=np.fromfile(file,'f',m,offset=m*4)
        for frame in [300,1104,1116,1122,1130,1139,1140,1146,1157,1259]:
            u=np.clip((frame-1104)/35,0,1)
            centre=4*u*u*(3-2*u)
            relative=co-centre
            for j,name in enumerate(['chest','abdomen','arm.L','arm.R','thigh.L','thigh.R'],1):
                for side,sel in [('lower',relative<-3),('under',abs(relative)<=3),('upper',relative>3)]:
                    v=(zones==j)&sel
                    result.append(edge(dict(**meta,zone=name,frame=frame,centre_shift_mm=10*centre,side=side),
                                       z[frame,v],area[v],co[v]))
    else:
        r=info(d)[key]
        g=dict(np.load(r['fixed_file']))
        mat=np.load(d/'observed'/(label+'.npy'))
        hem=np.unique(g['idx'][np.isclose(g['uv'][:,1],g['uv'][:,1].max())])
        labels=list(s['labels'])
        bone=s['indices'][np.arange(m),s['weights'].argmax(1)]
        names=s['labels'][bone]
        trunk=np.flatnonzero(np.array([name.startswith(('spine','pelvis','root','upperleg')) for name in names]))
        def point(name):
            i=labels.index(name)
            return s['matrices'][:,i]@np.r_[s['heads'][i],1]
        wrist=point('wrist.L')
        elbow=point('lowerarm01.L')
        axis=wrist-elbow
        cuff=((x[:,g['left']].mean(1)-wrist)*axis).sum(1)/norm(axis)*10
        centre=point('root')
        level=(x[:,hem,2].mean(1)-centre[:,2])*10
        frames={0,30,300,390,480,558,576,720,840,990,1104,1116,1140,1170,1260}
        frames.update(int(mat[:,i].argmax()) for i in (0,2,3,4,5))
        frames.update([int(level[300:].argmax()+300),int(level[300:].argmin()+300)])
        for f in sorted(frames):
            xx=x[f]
            # Map to the actual hem by nearest angular direction in a horizontal section.
            h=xx[hem]-centre[f]
            v=y[f,trunk]-centre[f]
            angles=np.arctan2(h[:,1],h[:,0])
            a=np.arctan2(v[:,1],v[:,0])
            order=np.argsort(angles)
            near=np.searchsorted(angles[order],a)
            left=order[near-1];right=order[near%len(order)]
            idx=np.where(np.cos(a-angles[left])>=np.cos(a-angles[right]),left,right)
            dz=v[:,2]-h[idx,2]
            common=dict(**meta,frame=f,hem_mm=level[f]-level[300],cuff_mm=cuff[f]-cuff[300])
            for side,sel in [('below',(dz<0)&(dz>=-7)),('above',(dz>=0)&(dz<=7))]:
                I=trunk[sel]
                result.append(edge(dict(**common,side=side),z[f,I],area[I],dz[sel]))
            j=int(mat[f,11] if mat[f,11]>=0 else mat[f,12])
            closest=''
            if j>=0:
                middle=xx[g['tri'][j]].mean(0)
                closest=names[norm(y[f]-middle).argmin()]
            records.append(dict(**common,pairs=int(mat[f,0]),self_pairs=int(mat[f,3]),depth_mm=mat[f,2],
                                triangle=j,bone=closest,**metrics(g,xx)))
        worst=int(mat[:,2].argmax())
        extremes.append(dict(**meta,peak_frame=worst,peak_mm=mat[worst,2],bone=next(
            r['bone'] for r in records if r['frame']==worst),
            hem_up_mm=level[300:].max()-level[300],hem_down_mm=level[300:].min()-level[300],
            cuff_up_mm=cuff[300]-cuff[300:].min(),cuff_end_mm=cuff[300]-cuff[-1]))
    return result,records,extremes

if __name__=='__main__':
    d,out=map(Path,sys.argv[1:])
    out.mkdir(exist_ok=True,parents=True)
    with ProcessPoolExecutor(3,mp_context=mp.get_context('fork')) as pool:
        records=list(pool.map(run,[(d,label) for key,m,label,mode in jobs(d) if mode=='moving' or (mode=='sliding' and label.endswith('_1'))]))
    for name,rows in zip(['edges','material','excursions'],zip(*records)):
        values=[r for seq in rows for r in seq]
        if values:table(out/(name+'.csv'),values)
