"""Cross-check the reference with V01 on full positions and the synthetic joint sweeps."""
import sys
from pathlib import Path
import numpy as np
from poses import load, column, bank, read_tracks, table, JOINTS, N
from motion import correction
from review import samples_for, length


def verify(src,root,body):
    m,h,skin,p,parent,terms=load(src,body)
    rig=dict(bone_heads_cm=h,labels=np.array((src/'input/bones.txt').read_text().splitlines()))
    reference=correction(p*10,rig,True)
    tracks=read_tracks(src)
    indices=[k for _,_,k in samples_for(tracks)]
    check=[]
    for k in indices:
        raw=skin@column(m[k])*10
        full=reference(raw.copy(),m[k])
        check.append(full-raw)
    for j,(ids,a,b,t,mix) in enumerate(terms):
        with np.load(root/(body+'_'+JOINTS[j]+'.npz')) as z:
            stats=z['stats']
        ref=np.stack([r[ids] for r in check])
        observed=length(ref)
        np.testing.assert_allclose(observed.max(1),stats[indices,0,1],atol=1.e-4)
        keys,rot=bank(m,h,terms,j,tracks)
        # Evaluate the same signed-angle correction on a full local rotation,
        # without assuming all movements share a fixed hinge.
        descendants=np.zeros(len(parent),bool)
        for i,par in enumerate(parent):
            descendants[i]=i==b or (par>=0 and descendants[par])
        patch=skin[ids]
        influence=patch[:,3::4]@descendants.astype(float)
        factor=(mix*(t-influence))[:,None]*(p[ids]-h[b])*10
        pred=(factor@(rot[indices]-np.eye(3)).transpose(0,2,1))@m[indices,a,:,:3].transpose(0,2,1)
        # Recover the missing influences at the worst real vertex directly
        # from all LBS weights. Compare to a two-link approximation at that point.
        maximum=length(ref-pred)
        u,v=np.unravel_index(np.argmax(maximum),maximum.shape)
        vertex=ids[v]
        k=indices[u]
        clip=next(c for c,s in tracks.items() if s.start<=k<s.stop)
        mass=skin[vertex][:,3::4].toarray().ravel()
        x=np.r_[p[vertex]*10,10.]
        full_skin=(m[k]@x).T@mass
        simple_skin=(1-influence[v])*(m[k,a]@x)+influence[v]*(m[k,b]@x)
        extra=length((simple_skin-full_skin)*mix[v])
        if abs(m[k,a]-m[k,b]).max()>1.e-6:
            assert abs(extra-maximum[u,v])<.001
        # Build all isolated probes by explicitly rotating the full subtree around the joint.
        probe=np.tile(np.eye(4)[:3],(len(rot)-N,len(h),1,1))
        probe[:,descendants,:,:3]=rot[N:,None]
        probe[...,3][:,descendants,:]=(h[b]-rot[N:]@h[b])[:,None]
        q=np.stack([patch@column(x) for x in probe])
        lo=(p[ids]-h[b])@rot[N:].transpose(0,2,1)+h[b]
        true=(p[ids]+(lo-p[ids])*t[:,None]-q)*mix[:,None]*10
        synthetic=factor@(rot[N:]-np.eye(3)).transpose(0,2,1)
        err=length(true-synthetic).max()
        assert err<1.e-7
        yield dict(body=body,joint=JOINTS[j],samples=len(indices),probes=len(probe),
                   isolated_max_mm=round(float(err),10),xyz_rotation_max_mm=round(float(length(ref-pred).max()),7),
                   vertex=vertex,clip=clip,k=k-tracks[clip].start,
                   other_bone_mm=round(float(extra),6),
                   weights=' '.join(f'{rig["labels"][z]}={mass[z]:.6f}' for z in np.flatnonzero(mass)),
                   raw_max_mm=round(float(observed.max()),6))


if __name__=='__main__':
    src,folder=map(Path,sys.argv[1:])
    rows=[r for name in (src/'input/profiles.txt').read_text().splitlines() for r in verify(src,folder,name)]
    table(folder/'verify.csv',rows)
