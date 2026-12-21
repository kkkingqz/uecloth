"""Support and movement audit on all V06.1 profiles. No source clip for individual targets."""
import sys
from pathlib import Path
import numpy as np
from author import animate, AXES, table
from stream import guided, slices
from Retarget.measure import norm, heads, angle, rounded
from compare import read_mesh, compose, column, skin_matrix


def intervals(mask):
    return np.flatnonzero(np.diff(np.r_[False,mask,False])).reshape(-1,2)


def audit(src,out,dest):
    dest.mkdir()
    rig=dict(np.load(src/'S/bind_cm.npz'))
    local,root,support,parts=animate(rig)
    np.testing.assert_array_equal(support,np.load(out/'stance.npy'))
    parent,labels,h0=rig['parents'],rig['labels'],rig['heads']
    n=len(root)
    p0=np.empty((n,len(h0),3))
    p0[:,0]=h0[0]+root
    for j,pa in enumerate(parent[1:],1):
        p0[:,j]=p0[:,pa]+local[:,pa]@(h0[j]-h0[pa])
        local[:,j]=local[:,pa]@local[:,j]
    seq=list(slices(out))
    spans={k:x for k,x,_ in seq}
    walk=slice(spans['load'].start,spans['still'].stop)
    cut=np.array([x.start for _,x,r in seq if r])
    mask=~np.isin(np.arange(1,n),cut)
    feet=[]
    bodies=[]
    details=[]
    for name in (out/'check/profiles.txt').read_text().splitlines():
        path=out/'check'/name
        coords,bind,w,pick=read_mesh(path/'mesh.bin')
        h=compose(bind[0],parent)[0][:,:3,3]
        skin=skin_matrix(dict(vertices_cm=coords[0],labels=labels,**w))
        own=labels[w['indices'][np.arange(len(coords[0])),w['weights'].argmax(1)]]
        x=guided(out,name,n).astype(float)
        p=heads(x,h)
        ratio=np.mean(h[[2,22],2]-h[[6,26],2])/np.mean(h0[[2,22],2]-h0[[6,26],2])
        attach=norm(heads(x[:,parent[1:]],h[1:])-p[:,1:])
        native=np.memmap(path/'mesh.bin.skinned','<f4','r',shape=(len(seq),4,70989,3))
        err=[]
        for k,(_,s,_) in enumerate(seq):
            i=(s.start+s.stop)//2
            err.append(norm(skin@column(x[i])-native[k,3,pick][:,AXES]).max())
        mat=x.transpose(1,3,0,2).reshape(x.shape[1]*4,-1)
        flex=[]
        for side,suffix in enumerate(('.L','.R')):
            ankle=list(labels).index('foot'+suffix)
            knee=ankle-2
            wrist=list(labels).index('wrist'+suffix)
            flex.append(angle(p[:,knee]-p[:,knee-2],p[:,ankle]-p[:,knee]))
            ids=np.flatnonzero((np.char.startswith(own,'foot.')|np.char.startswith(own,'toe')) &
                               np.char.endswith(own,suffix))
            sole=(skin[ids]@mat).reshape(len(ids),n,3)
            floor=coords[0][ids,2].min()
            lowest=sole[coords[0][ids,2].argmin()]
            down=support[walk,side]
            goal=h[ankle]+ratio*(p0[:,ankle]-h0[ankle])
            def drift(q):
                return 10*max(norm(q[walk][i:j,:2]-q[walk][i,:2]).max() for i,j in intervals(down))
            v=sole[:,:,2].min(0)-floor
            hand=p[walk,wrist,1]-p[walk,0,1]
            foot=p[walk,ankle,1]-p[walk,0,1]
            feet.append(rounded(dict(body=name,side=suffix[1],swing_count=len(intervals(~down)),
                stance=int(down.sum()),input_mm=drift(p0[:,ankle]),ankle_mm=drift(p[:,ankle]),
                sole_mm=drift(lowest),floor_min_mm=10*v[walk][down].min(),floor_max_mm=10*v[walk][down].max(),
                lift_mm=10*v[walk].max(),target_mm=10*norm(p[walk,ankle]-goal[walk]).max(),
                all_support_floor_mm=10*abs(v[support[:,side]]).max(),
                hand_swing_mm=10*np.ptp(hand),hand_foot_corr=np.corrcoef(hand,foot)[0,1])))
        flex=np.stack(flex,1)
        delta=np.abs(np.diff(flex,axis=0)).max(1)
        wrists=[list(labels).index('wrist'+s) for s in ('.L','.R')]
        for key,s,r in seq:
            z=p[s][:,wrists,2]-p[s,0,2,None]
            details.append(rounded(dict(body=name,key=key,last=s.stop-1,
                left_relative_mm=(z[-1,0]-(h[wrists[0],2]-h[0,2]))*10,
                right_relative_mm=(z[-1,1]-(h[wrists[1],2]-h[0,2]))*10,
                drop_mm=(h[0,2]-p[s,0,2].min())*10,
                max_knee_deg=flex[s].max(),knee_step_deg=delta[s.start if r else s.start-1:s.stop-1].max())))
        bodies.append(rounded(dict(body=name,frames=n,scale=ratio,travel_mm=-10*np.diff(p[walk,0,1]).sum(),
            root_mm=10*norm(p[:,0]-h[0]-ratio*root).max(),attach_mm=attach.max()*10,
            native_mm=max(err)*10,knee_step_deg=delta[mask].max(),walk_knee_deg=flex[walk].max(),
            walk_step_deg=delta[walk].max(),max_joint_step_mm=norm(np.diff(p,axis=0))[mask].max()*10,
            teleport_mm=(p[cut[-1],0,0]-p[cut[-1]-1,0,0])*10)))
        print(bodies[-1],flush=True)
    table(dest/'skeleton.csv',bodies)
    table(dest/'support.csv',feet)
    table(dest/'motion.csv',details)


if __name__=='__main__':
    audit(*map(Path,sys.argv[1:]))
