"""Independent read-back and localization of failed checks. All lengths in mm."""
import csv
from inputs import *
from restart import JOBS


def read(path):
    with path.open() as stream:
        return list(csv.DictReader(stream))


def motion_table(archive):
    rows=read(archive/'clips.csv')
    assert len(rows)==195
    result=[]
    for code in CODES:
        for b in 'SBT':
            g,info,r,x,s,geo,cap,y=load(code,b)
            group=[a for a in rows if (a['code'],a['body'])==(code,b)]
            assert len(group)==len(set(z['clip'] for z in group))==13
            peak=max(group,key=lambda a:float(a['peak_cap']))
            worst_area=max(group,key=lambda a:float(a['worst_area_pct']))
            hits=max(group,key=lambda a:int(a['contact_frames']))
            ref=max(group,key=lambda a:abs(float(a['dz_mm'])))
            block=int(peak['block'])
            slug=f'{b}_{code}_{block}'
            moment=max(read(archive/(slug+'.csv')),key=lambda a:float(a['peak_cap']))
            k=int(moment['k'])
            assert moment['clip']==peak['clip']
            positions=np.load(matrix/b/f'block{block}'/code/'cloth.npy',mmap_mode='r')[k].astype(float)*1000
            ratio=strain(g,positions)/cap
            i,j=np.unravel_index(ratio.argmax(),ratio.shape)
            np.testing.assert_allclose(ratio[i,j],float(peak['peak_cap']),atol=1e-10)
            panel=g['panel'][g['face_uv'][i,0]]
            seam_vertices=np.unique(g['labels'][g['seam_pairs'][:,1:5]])
            mask=np.isin(g['f'],seam_vertices).any(1)
            touched=np.zeros(len(mask),bool)
            for z in group:
                with np.load(archive/f"{b}_{code}_{z['block']}.npz") as snapshot:
                    touched|=(snapshot[z['clip']]>cap).any(1)
            def total(field):
                return sum(int(d[field]) for d in group)
            result.append(dict(code=code,body=b,n=total('n'),over_frames=total('over_frames'),
                contact_frames=total('contact_frames'),self_frames=total('self_frames'),
                peak_clip=peak['clip'],block=block,frame=k,panel=panel,face=i,
                axis=['warp','weft','bias1','bias2'][j],peak_cap=ratio[i,j],peak_on_seam=int(mask[i]),
                touched_mm2=g['area_mm2'][touched].sum(),seam_mm2=g['area_mm2'][touched&mask].sum(),
                largest_area_pct=worst_area['worst_area_pct'],area_clip=worst_area['clip'],
                contact_clip=hits['clip'] if int(hits['contact_frames']) else '',
                start_z_mm=group[0]['start_z_mm'],max_dz_clip=ref['clip'],signed_dz_mm=ref['dz_mm'],
                min_end_near_pct=min(float(a['near_end_pct']) for a in group)))
    return result


def verify(fit):
    rows=read(fit/'all.csv')
    groups={(a['code'],a['body'],a['case']) for a in rows}
    assert len(groups)==38
    for code,b,case in sorted(groups):
        cases=[a for a in rows if (a['code'],a['body'],a['case'])==(code,b,case)]
        g,info=item(patterns,code)
        assert len(cases)==1+int(cases[0]['ok'])
        with np.load(fit/f'{code}_{b}_{case}.npz') as state:
            assert (state['work_ratio']<=state['hard_ratio']).all()
            for row in cases:
                step=row['step']
                values=strain(g,state[step+'_xyz_mm'])
                np.testing.assert_array_equal(values,state[step+'_ratios'])
                assert float(row['peak_cap'])==(values/state['hard_ratio']).max()
                assert bool(int(row['ok']))==bool(float(row['peak_cap'])<=1 and
                    all(int(row[k])==0 for k in ['contact','self','new_skin','reserve']) and
                    float(row['gap_min'])>0)
    sliders=[]
    for code in ['W09','W44']:
        with np.load(fit/f'{code}_S_press.npz') as ref:
            for tag in ['none','half','press','work','maximum','stiff']:
                with np.load(fit/f'{code}_S_{tag}.npz') as alt:
                    changed=[k for k in ['work_ratio','hard_ratio','skin_mm'] if not np.array_equal(ref[k],alt[k])]
                    assert changed==dict(none=['skin_mm'],half=['skin_mm'],press=[],work=['work_ratio'],
                        maximum=['hard_ratio'],stiff=['work_ratio','hard_ratio'])[tag]
                    if tag=='work':
                        np.testing.assert_array_equal(alt['open_xyz_mm'],ref['open_xyz_mm'])
                    def move(step):
                        key=step+'_xyz_mm'
                        return norm(ref[key]-alt[key]).mean() if key in alt else ''
                    sliders.append(dict(code=code,case=tag,changed='+'.join(changed),
                        work_warp=alt['work_ratio'][0,0],max_warp=alt['hard_ratio'][0,0],
                        indent_mm=alt['inward_mm'].max(),open_diff_mm=move('open'),return_diff_mm=move('return')))
    return sliders


def feedback(rootdir):
    # Localize deformation on a standing frame with and without a garment.
    from static_fit import body_inputs,rigs,pressure
    from geometry import volume
    rows=[]
    for b,code,clip,block in JOBS:
        g,info,r,x,s,geo,cap,y=load(code,b)
        model=body_inputs(b,profiles.parent/'inspect.so',rigs,reserve,basis)
        patch,_,_,_=pressure(b,code,g,r,x,s,geo,y,model)
        select=patch.w>0
        ids=patch.ids[select]
        axis=patch.axis[select]
        wt=patch.w[select]
        # Matched control from the original block, before any clip has begun.
        base=matrix/b/f'block{block}'
        other=rootdir/'restart'/b/'motion'
        k=101
        with np.load(base/'targets.npz') as old,np.load(other/'targets.npz') as new:
            for key in ['m','tail']:
                np.testing.assert_array_equal(old[key][:k+1],new[key][:k+1])
        # B and T do not have matching bare runs for these blocks. Use the
        # same V02.2 standing reference across all three bodies, as in static_fit.
        bare=model[0]
        for tag,source in [('archive',base),('restart',other)]:
            with np.load(source/code/'trajectory.npz') as t:
                idx=t['ids']
                body=t['x'][k,:len(idx)].astype(float)*1000
                cloth=t['x'][k,len(t['mass']):].astype(float)*1000
            lookup=np.full(len(x),-1)
            lookup[idx]=np.arange(len(idx))
            assert (lookup[ids]>=0).all()
            delta=body-bare[idx]
            along=-(delta[lookup[ids]]*axis).sum(1)
            full=x.copy()
            full[idx]=body
            gap=geo.closest(full,cloth[s])[0]
            rows.append(dict(body=b,code=code,source=tag,block=block,frame=k,
                        mean_inward_mm=np.average(along,weights=wt),max_inward_mm=along.max(),
                        max_outward_mm=(-along).max(),support_gap_mm=np.median(abs(gap)),
                        dv_ml=volume(full[geo.f])-volume(bare[geo.f])))
    return rows


if __name__=='__main__':
    work=Path(sys.argv[1])
    save(work/'motion.csv',motion_table(work/'archive'))
    save(work/'settings.csv',verify(work/'fit'))
    if '--live' in sys.argv:
        save(work/'feedback.csv',feedback(work))
