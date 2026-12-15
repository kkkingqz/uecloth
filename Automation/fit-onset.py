"""Localize first failures at 240 Hz. Write minimal triangle-pair replay data in SI."""
import csv,json,runpy,sys
from pathlib import Path
import numpy as np

audit=runpy.run_path(str(Path(__file__).with_name('garment-check-report.py')))
root=Path(sys.argv[1]).resolve()
out=root/'replay'
out.mkdir(exist_ok=True)
rows=[]
for mode in ('Chaos','LargerChaos','Limited','LargerLimited'):
    base=Path((root/(mode+'.path')).read_text().strip())
    for p in sorted(base.glob('*-sport')):
        mesh=np.load(p/'shirt.npz')
        body=np.fromfile(p/'whole.bin','<i4',26692*3,offset=8+16*13348).reshape(-1,3)
        tri=mesh['faces']
        flat=mesh['rest'][tri].astype(float)
        spec=json.loads((root/'grid'/'A'/('width-'+p.name.split('-')[2])/'pattern.json').read_text())
        theta=np.radians(spec['sleeve']['slope_degrees'])
        grain=np.array([[0.,1.],[np.cos(theta),-np.sin(theta)],[-np.cos(theta),-np.sin(theta)]])[mesh['part']%3]
        transform=np.stack((grain,grain[:,::-1]*[1,-1]),axis=1)@np.linalg.inv(flat[:,1:]-flat[:,:1])
        speeds=np.memmap(p/'fit-speed.raw','<f4','r').reshape(240,5260,3)
        assert np.isfinite(speeds).all()
        before=audit['trace'](p,'fit-chaos')
        end=audit['trace'](p,'fit-projected') if mode.endswith('Limited') else before
        assert len(before)==len(end)==240
        initial=audit['trace'](p,'partial')[0]
        # The reference frame is fixed during mounting. Compare all three
        # coordinates against frame outputs before using them for onset.
        np.testing.assert_allclose(end[3::4],audit['trace'](p,'partial')[1:61],atol=.0001)
        for tag,x in [('fit-chaos',before)]+([('fit-projected',end)] if before is not end else []):
            hits,folds,_=audit['check'](p,tag,len(x))
            first=audit['first'](hits)
            assert first!=''
            pairs=[]
            with (p/(tag+'-hits.csv')).open() as f:
                for line in f:
                    t,i,j=map(int,line.split(','))
                    if t>first:break
                    if t==first and i<26692<=j:pairs.append((i,j-26692))
            i,j=np.array(pairs).T
            ids=np.column_stack((body[i],13348+tri[j]))
            states=np.stack((end[first-1] if first else initial,before[first],end[first]))
            q=states[:,ids,:].astype(float)
            name=mode+'-'+p.name+'-'+tag
            np.savez(out/(name+'.npz'),pair_ids=pairs,indices=ids,xyz_m=q*.01,cloth_rest_m=.01*flat[j],
                     grain=grain[j],velocity_after_chaos_m_s=.01*speeds[first,tri[j]],
                     substep=first+1,dt_s=1/240,states=['previous','chaos','projected' if before is not end else 'chaos'],
                     contact_thickness_m=.002,limits=[1.4,1.6])
            part='+'.join(sorted(set(mesh['pieces'][mesh['part'][j]])))
            t_bad=None
            for k in range(len(x)):
                xyz=x[k,13348:][tri]
                scale=np.linalg.norm(transform@(xyz[:,1:]-xyz[:,:1]),axis=2)
                ratio=scale/[1.4,1.6]
                if ratio.max()>1.000001:
                    t_bad=k+1
                    break
            rows.append(dict(name=name,first_direction=t_bad,material_panel=mesh['pieces'][mesh['part'][ratio.max(1).argmax()]],
                          first_cross=first+1,frame=first//4+1,substep=first%4+1,
                          panel=part,faces=len(set(j)),pairs=len(j),cross_states=int((hits>0).sum()),
                          local_speed_mm_s=round(float(np.linalg.norm(speeds[first,tri[j]],axis=2).max())*10,3)))
            print(rows[-1],flush=True)
audit['table'](root/'substeps.csv',rows)
