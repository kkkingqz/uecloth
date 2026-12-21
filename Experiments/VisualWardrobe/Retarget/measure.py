"""Read back UE poses in V01's rest axes. Archive target clips are validation only."""
from pathlib import Path
import sys

import numpy as np
from prepare_tracks import clips, table, AXES
from compare import read_mesh, compose, skin_matrix, column

MODES=('copy','scale','ik','guided')


def norm(x):
    return np.linalg.norm(x,axis=-1)


def heads(m,h):
    return (m[...,:3]@h[...,None])[...,0]+m[...,3]


def angle(x,y):
    return np.degrees(np.arctan2(norm(np.cross(x,y)),(x*y).sum(-1)))


def max_row(v):
    return float(np.max(v))


def assess(src,profiles,out,name,tracks):
    run=out/'check'/name
    ref=(src if name in ('B','S','T') else profiles)/name
    source=np.load(src/'S/bind_cm.npz')
    rig=np.load(ref/'bind_cm.npz')
    labels=source['labels']
    parent=source['parents']
    for key in ('parents','labels'):
        np.testing.assert_array_equal(source[key],rig[key])
    coords,bind,w,pick=read_mesh(run/'mesh.bin')
    h=compose(bind[0],parent)[0][:,:3,3]
    h0=source['heads']
    skin=skin_matrix(dict(vertices_cm=coords[0],labels=labels,**w))
    owner=labels[w['indices'][np.arange(len(coords[0])),w['weights'].argmax(1)]]
    legs=[]
    for side in ('L','R'):
        foot=np.flatnonzero((np.char.startswith(owner,'foot.')|np.char.startswith(owner,'toe')) &
                            np.char.endswith(owner,'.'+side))
        ankle=list(labels).index('foot.'+side)
        legs.append((ankle,skin[foot],coords[0][foot,2].min(),int(foot[np.argmin(coords[0][foot,2])])))
    def height(q):
        return np.mean([q[j-4,2]-q[j,2] for j,*_ in legs])
    ratio=height(h)/height(h0)
    frames=sum(len(m) for _,m,_ in tracks)
    path=run/'mesh.bin.motion'
    assert path.stat().st_size==frames*len(MODES)*len(labels)*4*4*4
    ue=np.memmap(path,dtype='<f4',mode='r',shape=(frames,len(MODES),len(labels),4,4))
    native=np.memmap(run/'mesh.bin.skinned',dtype='<f4',mode='r',shape=(len(tracks),len(MODES),70989,3))
    offset=0
    for c,(clip,m,peak) in enumerate(tracks):
        # FMatrix44f row vectors and UE X/Y axis swap.
        a=ue[offset:offset+len(m)].astype(float).swapaxes(-1,-2)
        a=a[...,AXES,:][...,AXES+[3]]
        offset+=len(m)
        assert np.isfinite(a).all()
        original=heads(m,h0)
        root=h[0]+ratio*(original[:,0]-h0[0])
        if clip!='travel':
            with np.load(ref/(clip+'.npz')) as z:
                target=heads(z['transform_cm'],rig['heads'])
        else:
            target=None
        for k,mode in enumerate(MODES):
            x=a[:,k]
            p=heads(x,h)
            # Validate the parent attachment independently of segment length.
            child=heads(x[:,parent[1:]],h[1:])
            attach=norm(p[:,1:]-child)*10
            length=norm(p[:,1:]-p[:,parent[1:]])
            reference=norm(h[1:]-h[parent[1:]])
            err=norm(p-target)*10 if target is not None else None
            gap=norm(p[:,0]-root)*10
            mat=x.transpose(1,3,0,2).reshape(len(labels)*4,-1)
            skin_peak=skin@column(x[peak])
            native_err=norm(skin_peak-native[c,k,pick][:,AXES])*10
            angles=[]
            for joint in ('lowerarm01.L','lowerarm01.R','lowerleg01.L','lowerleg01.R'):
                j=list(labels).index(joint)
                end=j+2
                assert labels[end].startswith(('wrist','foot'))
                angles.append(angle(p[:,j]-p[:,j-2],p[:,end]-p[:,j]))
            flex=np.stack(angles,1)
            def compare(ids):
                return max_row(err[:,ids]) if target is not None else ''
            row=dict(body=name,clip=clip,mode=mode,frames=len(x),scale=ratio,
                     root_mm=max_row(gap),root_end_mm=norm(p[-1,0]-p[0,0])*10,
                     root_axis_error=max_row(abs(x[:,0,:,:3]-m[:,0,:,:3])),
                     bone_mm=max_row(abs(length-reference))*10,attachment_mm=max_row(attach),
                     native_mm=max_row(native_err),ref_joint_mm=compare(slice(None)),
                     ref_knee_mm=compare([j-2 for j,*_ in legs]),
                     ref_wrist_mm=compare([list(labels).index('wrist.'+s) for s in 'LR']),
                     peak_elbow_deg=max_row(flex[:,:2]),peak_knee_deg=max_row(flex[:,2:]),
                     knee_step_deg=max_row(abs(np.diff(flex[:,2:],axis=0))))
            feet=[]
            for side,(j,weights,floor,lowest) in zip('LR',legs):
                goal=h[j]+ratio*(original[:,j]-h0[j])
                goal_error=norm(p[:,j]-goal)*10
                low=(weights@mat).reshape(weights.shape[0],len(x),3)[:,:,2].min(0)
                down=abs(original[:,j,2]-h0[j,2])<1.e-6
                sole=(low-floor)*10
                expected=original[:,j,2]-h0[j,2]
                moving=norm(np.diff(original[:,j],axis=0))>1.e-6
                stance=down[:-1]&down[1:]
                fixed=stance&~moving
                # Drift over whole stationary support intervals, not one-frame velocity.
                def drift(q):
                    bounds=np.flatnonzero(np.diff(np.r_[False,fixed,False]))
                    return max((max_row(norm(q[i:t+1,:2]-q[i,:2]))*10
                                for i,t in bounds.reshape(-1,2)),default=0.)
                actual=(skin[lowest]@mat).reshape(len(x),3)
                span=norm(p[:,j-4]-goal)
                limit=norm(h[j-2]-h[j-4])+norm(h[j]-h[j-2])
                feet.append(dict(body=name,clip=clip,mode=mode,side=side,
                    down=int(down.sum()),fixed=int(fixed.sum()),
                    input_slide_mm=norm(np.diff(original[:,j,:2],axis=0))[stance].sum()*10,
                    output_slide_mm=norm(np.diff(p[:,j,:2],axis=0))[stance].sum()*10,
                    ankle_mm=max_row(goal_error),ankle_frame=int(np.argmax(goal_error)),
                    goal_beyond_mm=max(0.,max_row(span-limit)*10),
                    planted_mm=drift(p[:,j]),sole_drift_mm=drift(actual),
                    min_floor_mm=sole[down].min(),max_floor_mm=sole[down].max(),
                    sole_error_mm=max_row(abs(sole-ratio*expected*10)),
                    knee_step_mm=max_row(norm(np.diff(p[:,j-2],axis=0)))*10))
            for key in ('ankle_mm','planted_mm','sole_drift_mm','goal_beyond_mm','sole_error_mm'):
                row[key]=max(f[key] for f in feet)
            row['floor_mm']=max(max(abs(f['min_floor_mm']),abs(f['max_floor_mm'])) for f in feet)
            yield row,feet


def rounded(row):
    return {k:round(float(v),6) if isinstance(v,(float,np.floating)) else v for k,v in row.items()}


def summarize(rows,by):
    groups={}
    for r in rows:
        groups.setdefault((r[by],r['mode']),[]).append(r)
    for (group,mode),items in groups.items():
        row={by:group,'mode':mode,'frames':sum(r['frames'] for r in items)}
        for k in items[0]:
            if k in ('mode','clip','body','frames','scale'): continue
            values=[r[k] for r in items if r[k]!='']
            row[k]=max(values,default='')
        yield rounded(row)


if __name__=='__main__':
    src,profiles,out,dest=map(Path,sys.argv[1:])
    dest.mkdir()
    tracks=list(clips(src))
    rows=[]
    support=[]
    for name in (out/'input/profiles.txt').read_text().splitlines():
        for row,feet in assess(src,profiles,out,name,tracks):
            rows.append(row)
            support.extend(feet)
        print(name,len(rows),flush=True)
    table(dest/'results.csv',[rounded(r) for r in rows])
    table(dest/'feet.csv',[rounded(r) for r in support])
    for key in ('body','clip'):
        table(dest/(key+'.csv'),list(summarize(rows,key)))
