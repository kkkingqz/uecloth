"""Aggregate one deterministic geometry trace and all timing repeats. No pass/fail gates."""
import csv
import sys
from pathlib import Path
import numpy as np

modes=['T0','S2_T1','B3_T1','B3_T1x2','S2_T2','B3_T2','LOD_T2']
def trace(path,stem):
    return np.memmap(path/(stem+'_1.bin'),'f','r').reshape(961,-1,3)
def norm(x):return np.linalg.norm(x,axis=-1)
def table(out,name,rows):
    with (out/(name+'.csv')).open('w') as f:
        w=csv.DictWriter(f,list(rows[0]),lineterminator='\n')
        w.writeheader()
        for row in rows:
            w.writerow({k:round(float(v),6) if isinstance(v,(float,np.floating)) else v for k,v in row.items()})
def profile(path):
    p=np.genfromtxt(path/'profile.csv',names=True,delimiter=',',encoding='utf8',dtype=None).reshape(6,961)
    assert (p['crc']==p[0]['crc']).all()
    return p

def geometry(path):
    g=np.genfromtxt(path/'check/geometry.csv',names=True,delimiter=',',encoding='utf8',dtype=None)
    assert len(g)==721
    return g
def longest(mask):
    padded=np.r_[False,mask,False].astype(int)
    lengths=np.flatnonzero(np.diff(padded)==-1)-np.flatnonzero(np.diff(padded)==1)
    return lengths.max(initial=0)
def duration(z):
    return dict(hit=(z['body']>0).sum(),first=z['frame'][z['body']>0].min(initial=999) if z['body'].any() else '',
        longest=longest(z['body']>0),depth_mm=z['depth_mm'].max(),
        worst_frame=z['frame'][z['depth_mm'].argmax()] if z['depth_mm'].max() else '',hit_cm2=z['hit_cm2'].max(),
        hit_cm2_s=z['hit_cm2'][1:].sum()/60,cloth_self=(z['self']>0).sum(),
        skin_new_frames=(z['skin_new']>0).sum(),new_pairs=z['skin_new'].max(),
        reversed_frames=(z['reversed']>0).sum(),reversed_max=z['reversed'].max(),
        rotation=z['rotation'].max(),rotation_frame=z['frame'][z['rotation'].argmax()])
def examine(check):
    case=Path((check/'source.txt').read_text())
    label,size,track,src,folder=(case/'source.txt').read_text().splitlines()
    key=label+size
    rigid=trace(case/'T0','body')
    bare=trace(case/'T0','trace')
    sk=np.load(Path(folder)/'skeleton.npz')
    faces=sk['faces']
    tags=sk['labels'][sk['bi'][:,0]]
    phases=np.array([r['phase'] for r in csv.DictReader(open(Path(folder)/'scenario.csv'))])
    garment=np.load(Path(src)/(size+'.npz'))
    gtri=garment['tri']
    # One fixed set of material points near any opening in the reference pose.
    edges=np.sort(np.concatenate([gtri[:,[j,j-1]] for j in range(3)]),axis=1)
    edge,count=np.unique(edges,axis=0,return_counts=True)
    rim=np.unique(edge[count==1])
    edge_dist=np.full(rigid.shape[1],np.inf)
    for a,b in edge[count==1]:
        v=bare[0,b]-bare[0,a]
        x=rigid[0]-bare[0,a]
        edge_dist=np.minimum(edge_dist,norm(x-np.clip((x@v)/(v@v),0,1)[:,None]*v))
    near=edge_dist<2
    for mode in modes:
        d=case/mode
        p=profile(d)
        z=geometry(check/mode)
        y=trace(d,'body')
        x=trace(d,'trace')
        header=dict(case=key,mode=mode)
        if mode.startswith('S2'):assert np.array_equal(bare,x)
        if mode in ('B3_T1','B3_T2'):assert np.array_equal(y,trace(case/mode.replace('B3','S2'),'body'))
        entries.append(dict(header,**duration(z),rigid_hit=(z['rigid_faces']>0).sum(),
            freed_frames=(z['freed_faces']>0).sum(),freed_faces_total=z['freed_faces'].sum(),
            max_delta=z['cloth_diff_mm'].max(),max_rms=z['cloth_rms_mm'].max()))
        cloth.append(dict(header,**{k:z[k].max() for k in ['warp95','weft95','shear95','major95','major_max','fold95','fold_max',
            'cuff_mm','hem_mm']},neck_mm=abs(z['neck_mm']).max(),rest_mm_s=z['speed_mm_s'][691:].max(),
            skin_rest_mm_s=z['skin_speed_mm_s'][691:].max()))
        for phase in dict.fromkeys(phases):
            h=z[phases==phase]
            parts.append(dict(header,phase=phase,frames=len(h),**duration(h)))
        cost=p['cpu_ms'][3:,61:721]
        for rep,t in enumerate(cost,1):
            perf.append(dict(header,rep=rep,ms50=np.median(t),ms95=np.percentile(t,95),ms99=np.percentile(t,99),
                rss_mib=p['rss_mb'][rep+2,0],load_ms=p['load_ms'][rep+2,0],init_ms=p['init_ms'][rep+2,0],
                bend_ms50=np.median(t[240:390]),bend_ms95=np.percentile(t[240:390],95)))
        u=p[0]
        peak=int(z['rotation'].argmax())
        def normals(v):
            a,b,c=v[faces].transpose(1,0,2)
            n=np.cross(b-a,c-a)
            return n/np.maximum(1.e-12,norm(n)[:,None])
        abc=faces[(normals(rigid[peak])*normals(y[peak])).sum(1).argmin()]
        first=check/mode/'check/new_skin.npz'
        joints=''
        if first.exists():
            with np.load(first) as fault:
                joints='/'.join(np.unique(tags[faces[fault['pairs']]]))
        # The displacement sign is retained by the normal of the original posed surface.
        n=near.nonzero()[0]
        local=faces[near[faces].any(1)]
        edge_peak=0.
        for i in range(0,721):
            a,b,c=rigid[i,local].transpose(1,0,2)
            area=np.cross(b-a,c-a)
            nn=np.stack([np.bincount(local.ravel(),weights=np.repeat(w,3),minlength=len(near))[n] for w in area.T],axis=1)
            rise=10*((y[i,n]-rigid[i,n])*nn).sum(1)/np.maximum(1e-10,norm(nn))
            edge_peak=max(edge_peak,rise.max(initial=0))
        layer.append(dict(header,depth_hold=u['depth_mm'][300],depth_max=u['depth_mm'][:721].max(),
            rise_max=u['rise_mm'][:721].max(),rim_rise_mm=edge_peak,hold_loss=z['loss_ml'][300],
            loss_ml=z['loss_ml'].max(),min_loss=z['loss_ml'].min(),first_new_skin=joints,
            rotation_bone=tags[abc[0]] if mode!='T0' else '-',rotation_face=int(np.argmin((normals(rigid[peak])*normals(y[peak])).sum(1)))))
        recovery.append(dict(header,**{'mm_'+str(i-720):u['depth_mm'][i] for i in (720,721,726,732,750,780,840)},
            off_position_mm=10*norm(y[840]-rigid[720]).max(),return_skin_mm=10*norm(y[960]-y[720]).max(),
            return_cloth_mm=10*norm(x[960]-x[720]).max(),reload_depth=u['depth_mm'][960]))
        if mode in ['B3_T2','LOD_T2']:
            ref=trace(case/'B3_T2','trace')
            ref_skin=trace(case/'B3_T2','body')
            for i in [300,301,330,360,420,435,450,451,452,460,480,720]:
                switches.append(dict(header,frame=i,load_ml=u['area_load_ml'][i],depth_mm=u['depth_mm'][i],
                    offset_mm=u['offset_mm'][i],cloth_vs_live_mm=10*norm(x[i]-ref[i]).max(),
                    skin_vs_live_mm=10*norm(y[i]-ref_skin[i]).max(),delta_cloth_mm=10*norm(x[i]-x[i-1]).max(),
                    delta_skin_mm=10*norm(y[i]-y[i-1]).max(),crossings=z['body'][i]))
        if key=='A30' and mode in ['S2_T1','B3_T2','LOD_T2']:
            for i in range(961):
                curves.append(dict(header,frame=i,depth_mm=u['depth_mm'][i],rise_mm=u['rise_mm'][i],
                    volume_ml=z['loss_ml'][i] if i<=720 else '',contact=z['body'][i] if i<=720 else ''))
    print(key,flush=True)
if __name__=='__main__':
    out=Path(sys.argv[1])
    out.mkdir()
    entries,cloth,parts,perf,layer,recovery,switches,curves=[[] for _ in range(8)]
    for argument in sys.argv[2:]:examine(Path(argument))
    for name,rows in [('contact',entries),('material',cloth),('phases',parts),('cpu',perf),('skin',layer),
                      ('release',recovery),('switch',switches),('time',curves)]:
        table(out,name,rows)
