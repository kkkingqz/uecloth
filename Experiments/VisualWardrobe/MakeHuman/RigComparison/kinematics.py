"""Track identical chest patches in the local spine frame on both skeletons."""
from pathlib import Path
import sys
import numpy as np
from DressedMotion import audit
from costs import save
from package_io import Package, mapping
from TissueLab.layout import layout

PANELS = ('base','gravity','free','skin','inner','outer','shown')
PHASES = {'arms':(36,90),'bend':(90,144),'back':(144,198),'squat':(198,252),
          'rise':(252,270),'turn':(270,300),'stop':(300,390)}


def weight(rig, side, prefix=''):
    bone = list(rig[prefix+'labels']).index('breast.'+side)
    return (rig[prefix+'weights']*(rig[prefix+'indices']==bone)).sum(1)


def track(root, archive, variant):
    profile = variant[-1] if variant.startswith('old') else variant[0]
    old = variant.startswith('old')
    folder = (archive/profile if old else root/variant)
    live = folder/'live'
    dst = live/'W09_W21_fast0'
    ref = Package(root/profile/'fit/package')
    pkg = Package((archive if old else root)/profile/'fit/package')
    ref_rig, rig = ref.get('body'),pkg.get('body')
    version,slots = layout(rig['labels'])
    assert version == (2401 if old else 2403)
    names = list(rig['labels'])
    spine = names.index('spine02')
    ids = rig['gravity_ids']
    nv = len(rig['vertices_cm'])
    np.testing.assert_array_equal(ref_rig['vertices_cm'],rig['vertices_cm'])
    t = np.load(live/'joined.npy').astype(float)
    src = np.memmap(dst/'source.bin','<f4','r',shape=(390,1248+3*nv+6*len(ids)))
    np.testing.assert_array_equal(src[:,:1248].reshape(t.shape),t)
    data = [np.load(dst/(k+'.npy'),mmap_mode='r') for k in ['skin','guide','shown']]
    audit.init(pkg.path)
    patches = {}
    influence = {}
    active = np.full(nv,-1,int)
    active[ids] = np.arange(len(ids))
    for side in 'LR':
        w = weight(ref_rig,side)
        mask = np.flatnonzero(w>=.50)
        j = active[mask]
        assert j.min()>=0
        np.testing.assert_array_equal(ids[j],mask)
        garment = []
        for code in ['W21','W09']:
            fit = ref.get('fit_'+code)
            np.testing.assert_array_equal(fit['pin'],pkg.get('fit_'+code)['pin'])
            bind = mapping(fit,'bind')
            assert (bind!=mapping(pkg.get('fit_'+code),'bind')).nnz==0
            garment.append(np.flatnonzero(bind@w>=.50))
        outer,inner = garment
        inner += len(ref.get('fit_W21')['pin'])
        assert len(mask)==254 and len(inner)>0 and len(outer)>0
        patches[side] = (mask,j,inner,outer)
        if not old:
            breast = names.index('breast.'+side)
            wt = rig['weights'][:,:slots].astype(float)
            ix = rig['indices'][:,:slots]
            keep = np.where(ix==breast)[0]
            bw = (wt[keep]*(ix[keep]==breast)).sum(1)/wt[keep].sum(1)
            influence[side] = (rig['vertices_cm'][keep],bw,weight(ref_rig,side,'guard_').max())
    rows = []
    for i in range(390):
        base = src[i,1248:1248+3*nv].reshape(nv,3)
        g,s = src[i,1248+3*nv:].reshape(2,len(ids),3)
        mat = t[i]
        trunk = mat[spine]
        rot, tr = trunk[:,:3],trunk[:,3]*10
        audit.ins.v = np.ascontiguousarray(audit.fix(audit.shell@audit.column(mat)*10,mat))
        for side,(mask,j,inner,outer) in patches.items():
            origin = base[mask].astype(float)*10
            gravity = origin+g[j].astype(float)*10
            free = gravity+audit.cap((s[j].astype(float)-g[j])*10,audit.ins.distance(gravity))
            skin,guide,shown = data
            values = (origin,gravity,free,skin[i,mask]*1000.,
                      guide[i,inner]*1000.,guide[i,outer]*1000.,shown[i,outer]*1000.)
            arm = names.index('upperarm01.'+side)
            p = np.r_[rig['bone_heads_cm'][arm],1.]
            row = dict(variant=variant,body=profile,side=side,tick=i,
                       shoulder=((mat[arm]-trunk)@p*10)@rot[:,2])
            if not old:
                breast = names.index('breast.'+side)
                d = mat[breast]-trunk
                row['drive'] = d[:,3]@rot[:,2]*10
                # Exact effect on skinned positions of replacing this bone by its parent.
                pts,bw,guard = influence[side]
                shift = (pts@d[:,:3].T+d[:,3])*bw[:,None]*10
                row['bone_peak'] = audit.peak(shift)
                row['guard_peak'] = guard*np.linalg.norm(d[:,3])*10
            else:
                row.update(drive=0.,bone_peak=0.,guard_peak=0.)
            for name,points in zip(PANELS,values,strict=True):
                local = (points.astype(float).mean(0)-tr)@rot
                for axis,x in zip('xyz',local):
                    row[name+'_'+axis] = x
            rows.append(row)
    for side in 'LR':
        samples = [row for row in rows if row['side']==side]
        zero = samples[35].copy()
        for row in samples:
            for k in PANELS:
                for a in 'xyz':
                    row[k+'_'+a] -= zero[k+'_'+a]
    save(root/('track_'+variant+'.csv'),rows)
    print('tracked',variant,flush=True)


if __name__=='__main__':
    for name in sys.argv[3:]:
        track(Path(sys.argv[1]),Path(sys.argv[2]),name)
