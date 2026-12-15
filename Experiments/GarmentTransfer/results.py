"""Summaries and consistency checks for the transfer and wardrobe series."""
from package import *

def read(file):
    return list(csv.DictReader(file.open()))

def save(name,rows):
    with (out/(name+'.csv')).open('w') as f:
        w=csv.DictWriter(f,rows[0],lineterminator='\n')
        w.writeheader()
        w.writerows(rows)

def pct(x,p=50):return round(float(np.percentile(x,p)),6)
def timing(folder):return {r['step']:float(r['seconds']) for r in read(folder/'times.csv')}
def array(p):return np.genfromtxt(p,delimiter=',',names=True,dtype=None,encoding='utf-8')

def transfer():
    study=Path((data/'source.txt').read_text())
    prior={(r['track'],r['size']):r['trace1'] for r in read(root/'Docs/Reports/HybridCloth/sources.csv') if r['mode']=='glide'}
    setup,geometry,history,phases,sources,body=[],[],[],[],[],[]
    for label in 'ADF':
        av=study/label/'avatar'
        body.append(dict(**read(av/'measurements.csv')[0],character_s=timing(av)['character'],sha=sha(av/'A.npz')))
        assert sha(av/'topology.npz')==sha(study/'A/avatar/topology.npz')
        for size in ('32','34'):
            info=dict(label=label,size=size)
            seed=study/label/size
            slot=data/label/'catalog'/size
            spec=json.loads((slot/'manifest.json').read_text())['inputs']
            assert spec['body']==sha(av/'A.npz') and spec['pattern']==sha(old/f'drafts/teagan{size}.json')
            manifest=validate(slot,spec)
            rows=list(map(json.loads,(seed/'panels/measurements.jsonl').read_text().splitlines()))
            assert len(rows)==120 and all(np.isfinite(r['edge']).all() for r in rows)
            setup.append(dict(**info,first=rows[0]['body'],final=rows[-1]['body'],
                joined=manifest['contact']['body'],crossed=manifest['contact']['self_hits'],
                seam_mm=rows[-1]['seam_mm'][-1],edge95=rows[-1]['edge'][2],
                **timing(seed),**timing(data/label/size),pattern=spec['pattern'],cache=sha(slot/'runtime.bin')))
            assert sha(slot/'runtime.bin')==sha(data/label/'paths'/f'{size}.bin')
            for track in ['common','paths']:
                name=dict(**info,track=track)
                d=motion/f'{label}_{track}_{size}_glide_720steps'
                subprocess.run(['sha256sum','--quiet','-c','SHA256SUMS'],cwd=d,check=True)
                hashes={sha(d/f'trace_{rep}.bin') for rep in (1,2,3)}
                assert len(hashes)==1
                digest=hashes.pop()
                if label=='A':assert digest==prior[track,size]
                t=array(d/'profile.csv')
                assert len(t)==4326 and len(set(t['crc'][t['frame']==720]))==1
                sources.append(dict(**name,trace_sha256=digest,manifest=sha(d/'SHA256SUMS')))
                a=array(d/'check/geometry.csv')
                assert len(a)==2163
                x=np.memmap(d/'trace_1.bin',mode='r',dtype='f').reshape(721,-1,3)
                def delta(i,j):
                    return pct(np.linalg.norm(x[i]-x[j],axis=1)*10,95)
                if track=='paths':
                    history.append(dict(**name,route95=delta(40,140),same95=delta(240,440),
                                    cycles95=delta(200,600),return95=delta(0,720)))
                for rep in (1,2,3):
                    s=a[(a['repeat']==rep)&(a['frame']>0)]
                    b=s['body']>0
                    c=s['self']>0
                    z=t[(t['trace']==0)&(t['repeat']==rep)&(t['frame']>60)]
                    cost=z['drive_ms']+z['render_ms']
                    geometry.append(dict(**name,rep=rep,hit=b.sum(),first=np.flatnonzero(b)[0]+1 if b.any() else '',
                        self_frames=c.sum(),clean=(~b&~c).sum(),area=max(s['hit_cm2']),vertex_mm=max(s['local_depth_mm']),
                        skin_min=min(s['skin']),skin_max=max(s['skin']),warp95=max(s['warp95']),weft95=max(s['weft95']),
                        shear95=max(s['shear95']),fold95=max(s['fold95']),fold_max=max(s['fold_max']),
                        major95=max(s['stretch95']),major_max=max(s['stretch_max']),cuff_mm=max(s['cuff_up_mm']),
                        hem_mm=max(s['hem_z_mm']),rest_mm_s=pct(s['speed95'][-30:]),
                        ms50=pct(cost),ms95=pct(cost,95),ms99=pct(cost,99),load_ms=z['load_ms'][0]))
                    if rep==1:
                        for phase in np.unique(s['phase']):
                            m=s[s['phase']==phase]
                            phases.append(dict(**name,phase=phase,frames=len(m),hits=(m['body']>0).sum(),
                                area=max(m['hit_cm2']),cuff=max(m['cuff_up_mm']),hem=max(m['hem_z_mm']),
                                stretch=max(m['stretch_max']),speed=pct(m['speed95'],95)))
    for name,items in [('figures',body),('setup',setup),('motion',geometry),('phases',phases),
                       ('history',history),('sources',sources)]:save(name,items)
    if surface:
        table=read(surface/'surface.csv')
        for r in geometry:
            if r['rep']!=1:continue
            subset=[v for v in table if all(v[k]==r[k] for k in ('label','size','track'))]
            assert len(subset)==r['hit']
        save('surface',table)

def costs():
    times,items,slots=[],[],{}
    for folder in sorted(bench.glob('[123]_*')):
        j,mode=folder.name.split('_')
        name=dict(pair=j,mode=mode)
        times.append(dict(**name,character=timing(folder/'avatar')['character'],
                         **{k:timing(folder).get(k,'') for k in ('initial','until_ready','add','reuse','change','unchanged')}))
        assert len((folder/'rejected.txt').read_text().splitlines())==9
        for row in read(folder/'items.csv'):
            slot=folder/'catalog'/row['key']
            index=json.loads((slot/'manifest.json').read_text())
            validate(slot,index['inputs'])
            item=row['item']
            sha_runtime=sha(slot/'runtime.bin')
            slots.setdefault(row['key'],set()).add(sha_runtime)
            d=folder/row['phase']/item
            details=timing(d) if not int(row['hit']) else {}
            items.append(dict(**name,**row,**{k:details.get(k,'') for k in ('fit','join','bind','bake','persist_verify')},
                peak_mib=max(float(r['rss_mib']) for r in read(d/'times.csv')) if details else '',
                runtime_bytes=(slot/'runtime.bin').stat().st_size,sha_runtime=sha_runtime))
    assert len(times)==6 and len(slots)==4
    print('runtime variants per cache key',[(k[:7],len(v)) for k,v in slots.items()],flush=True)
    save('costs',times)
    save('items',items)
    tests=read(replay/'wardrobe.csv')
    assert len(tests)==81 and all(float(t['resume_delta_mm'])==0 and float(t['restart_delta_mm'])>0 for t in tests)
    save('replay',tests)

data,motion=map(Path,sys.argv[1:3])
out=fresh('Anny_A_D_F_transfer_results')
print(out,flush=True)
(out/'inputs.txt').write_text('\n'.join(sys.argv[1:])+'\n')
surface=None
if len(sys.argv)>3:surface,bench,replay=map(Path,sys.argv[3:])
transfer()
if surface:costs()
