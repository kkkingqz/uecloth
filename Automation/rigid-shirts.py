"""R1. Compare only accepted frame outputs. A solver stop is not a fit verdict."""
import json
import re
import runpy
import sys
from pathlib import Path

import numpy as np
from shirt_zones import regions

audit = runpy.run_path(str(Path(__file__).with_name('garment-check-report.py')))
check, trace, table, first = [audit[k] for k in ('check','trace','table','first')]
root = Path(sys.argv[1]).resolve()
grid = Path(sys.argv[2]).resolve()
rows = []
onsets = []
for link in sorted(root.glob('*.path')):
    if link.stem not in ('Chaos','Limited','LargerChaos','LargerLimited'):
        continue
    limited = link.stem.endswith('Limited')
    base = Path(link.read_text().strip())
    for line in (base/'inputs.txt').read_text().splitlines():
        case = line.split()[0]
        p = base/case
        phase, _, width, _ = case.split('-')
        log = (p/'run.log').read_text(errors='replace')
        assert 'TRP_KINEMATIC faces=26692 expected=26692' in log
        assert 'TRP_SHIRT_TIMING calls=4 substeps=1 iterations=5' in log
        assert ('TRP_OBSERVE_STRETCH contact=1 limit=off' in log) != limited
        assert 'TRP_LOAD skin=327.000 cloth=327.000' in log
        stop = re.search(r'TRP_STOP contact=1 step=(\d+)',log)
        assert bool(stop)!=('TRP_WHOLE_COMPLETE' in log)
        if stop and limited:
            assert 'TRP_SHIRT_LIMIT unresolved' in log
        tag = 'partial' if stop else 'belt' if limited else 'unconstrained'
        x = trace(p,tag)
        n = len(x)
        assert n==(int(stop[1]) if stop else 391 if phase=='Hold' else 721)
        h, f, skin = check(p,tag,n)
        src = grid/'A'/('width-'+width)/'sport'
        assert (p/'shirt.npz').read_bytes()==(src/'shirt.npz').read_bytes()
        params=json.loads((src/'pattern.json').read_text())
        npz=np.load(p/'shirt.npz')
        edges,zones=regions(p)
        q=x[:,13348:]
        tri=npz['faces']
        rest=npz['rest'][tri].astype(float)
        inv=np.linalg.inv(rest[:,1:]-rest[:,:1])
        angle=np.deg2rad(params['sleeve']['slope_degrees'])
        along=np.array([[0.,1.],[np.cos(angle),-np.sin(angle)],[-np.cos(angle),-np.sin(angle)]])[npz['part']%3]
        across=along[:,::-1]*[1,-1]
        transform=np.stack((along,across),axis=1)@inv
        stretch=[]
        for i in range(0,n,12):
            y=q[i:i+12]
            ratio=np.linalg.norm(y[:,edges['a']]-y[:,edges['b']],axis=-1)/edges['cap']
            xyz=y[:,tri]
            tangents=transform@(xyz[:,:,1:]-xyz[:,:,:1])
            scale=np.linalg.norm(tangents,axis=-1)
            shear=(tangents[:,:,0]*tangents[:,:,1]).sum(-1)/np.maximum(scale.prod(-1),1e-12)
            stretch.extend(np.column_stack((ratio.max(1),scale.max(1),abs(shear).max(1),
                                            np.percentile(scale,99,axis=1),ratio.argmax(1))))
        edge,lon,lat,skew,p99lon,p99lat,worst=np.array(stretch).T
        initial={(i,j) for t,i,j in skin if not t}
        extra={t for t,i,j in skin if (i,j) not in initial}
        first_edge=first(edge>1.000001)
        where='' if first_edge=='' else next(k for k,v in zones.items() if v[int(worst[first_edge])])
        first_cross=first(h)
        panels=set()
        if first_cross!='':
            pairs=[]
            with (p/('partial-hits.csv' if stop else 'hits.csv')).open() as fp:
                for line in fp:
                    t,a,b=map(int,line.split(','))
                    if t>first_cross:
                        break
                    if t==first_cross and a<26692<=b:
                        pairs.append((a,b-26692))
            for face in sorted({j for _,j in pairs}):
                panel=str(npz['pieces'][npz['part'][face]])
                panels.add(panel)
                cell=np.array([np.argwhere(npz[panel]==v)[0] for v in npz['tri'][face]]).min(0)
                onsets.append(dict(mode=link.stem,case=case,step=first_cross,face=face,
                    piece=panel,row=cell[0],column=cell[1],body_faces=' '.join(str(i) for i,j in pairs if j==face)))
            np.savez(p/'first-cross.npz',step=first_cross,xyz_cm=x[max(0,first_cross-1):first_cross+1],pairs=pairs)
        panel='+'.join(sorted(panels))
        per_step=np.c_[np.arange(n),h,f,edge,lon,lat,skew,p99lon,p99lat]
        np.savetxt(p/'r1-steps.csv',per_step,delimiter=',',fmt='%.8g',
            header='step,cross_pairs,self_pairs,edge_ratio,along,across,abs_cos,p99_along,p99_across',comments='')
        residual=re.findall(r'TRP_SWEEP_RESIDUAL ratio=([.0-9]+)',log)
        rows.append(dict(mode='Limited' if limited else 'Chaos',phase=phase,width_cm=round(int(width)*.8,1),
            last=n-1,stop=int(stop[1]) if stop else '',cross_steps=int((h>0).sum()),first_cross=first_cross,
            panel=panel,self_steps=int((f>0).sum()),first_self=first(f),body_new=len(extra),
            first_edge=first_edge,edge_zone=where,first_direction=first((lon>1.400001)|(lat>1.600001)),
            peak_ratio=round(edge.max(),5),peak_along=round(lon.max(),5),peak_across=round(lat.max(),5),
            peak_p99_along=round(p99lon.max(),5),peak_p99_across=round(p99lat.max(),5),
            max_abs_cos=round(skew.max(),5),last_cm=round(float(np.linalg.norm(q[-1],axis=1).max()),2),
            residual=residual[-1] if residual else ''))
        print(rows[-1],flush=True)
assert len(rows)==8
table(root/'shirts.csv',rows)
table(root/'onsets.csv',onsets)
