"""Isolate the first crossing and distinguish solver output from two external corrections."""
import sys,runpy,re
from pathlib import Path
import numpy as np
root=Path(sys.argv[1])
audit=runpy.run_path(str(Path(__file__).with_name('garment-check-report.py')))
rows=[]
for mode in ('All','Mid'):
    for p in sorted(Path((root/(mode+'.path')).read_text().strip()).glob('Hold-*')):
        name=mode+'-'+p.name
        x=audit['trace'](p,'neck')
        h,f,_=audit['check'](p,'neck',len(x))
        log=(p/'run.log').read_text()
        failed=re.search(r'TRP_STOP contact=1 step=(\d+)',log)
        assert bool(failed)!=('TRP_WHOLE_COMPLETE' in log)
        n=len(x)//3-int(bool(failed))
        y=x.reshape(-1,3,18608,3)[:n]
        post=audit['trace'](p,'partial' if failed else 'belt')
        np.testing.assert_allclose(y[3::4,2],post[61:],atol=.0001)
        h=h.reshape(-1,3)[:n]
        f=f.reshape(-1,3)[:n]
        lines=np.loadtxt(p/'neck-hits.csv',delimiter=',',dtype=int)
        lines=lines[(lines[:,1]<26692)&(lines[:,2]>=26692)]
        mesh=np.load(p/'shirt.npz')
        tri=mesh['faces']
        body=np.fromfile(p/'whole.bin','<i4',26692*3,offset=8+16*13348).reshape(-1,3)
        mat=np.fromfile(p/'grain.bin','<f4').reshape(-1,2,2)
        q=y[:,:,13348:][:,:,tri]
        ratio=np.linalg.norm(mat@(q[:,:,:,1:]-q[:,:,:,:1]),axis=-1).max(axis=(2,3))
        for stage,key in enumerate(('chaos','virtual','final')):
            hit=h[:,stage]>0
            prev=np.r_[False,h[:-1,-1]>0] if not stage else h[:,stage-1]>0
            first=np.flatnonzero(hit)
            desc={}
            if first.size:
                t=first[0]
                pairs=lines[lines[:,0]==3*t+stage,1:].copy()
                pairs[:,1]-=26692
                faces=tri[np.unique(pairs[:,1])]
                desc=dict(first_frame=61+t//4,substep=t%4+1,panels='+'.join(np.unique(mesh['pieces'][mesh['part'][pairs[:,1]]])))
                if stage==2:
                    pts=np.column_stack((body[pairs[:,0]],13348+tri[pairs[:,1]]))
                    frames=np.stack([y[t-1,2] if t else post[60],*y[t]])
                    np.savez(root/(name+'-first.npz'),pairs=pairs,ids=pts,xyz_mm=frames[:,pts]*10,states=['previous','chaos','virtual','final'],
                             ratio=ratio[t],hits=h[t])
            row=dict(name=name,stage=key,accepted=n,cross_steps=hit.sum(),introduced=(~prev&hit).sum(),cleared=(prev&~hit).sum(),
                     peak_pairs=h[:,stage].max(),fold_steps=np.count_nonzero(f[:,stage]),peak_ratio=round(float(ratio[:,stage].max()),6),
                     stop=failed[1] if failed else '',**desc)
            print(*row.values(),flush=True)
            rows.append(row)
        np.savetxt(root/(name+'-phases.csv'),np.column_stack((np.arange(n)//4+61,np.arange(n)%4+1,h,ratio)),
                   delimiter=',',fmt=['%d']*5+['%.7f']*3,header='frame,substep,chaos,virtual,final,ratio_chaos,ratio_virtual,ratio_final',comments='')
audit['table'](root/'neck.csv',rows)
