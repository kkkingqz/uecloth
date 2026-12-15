"""Verify repeats, match cold starts to their sources and summarize retention."""
import csv
import json
from pathlib import Path
import sys
import tempfile
import shutil

import numpy as np
from fit_cache import load,sha

avatar,study,paired,trial,transfer,materials,surface,paths,out=map(Path,sys.argv[1:])
out.mkdir(parents=True,exist_ok=False)


def table(name,rows):
    with (out/name).open('w') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def motion(d):
    return np.load(d/'motion_m.npy',mmap_mode='r')


def test_cache(size,reference):
    folder=paired/'cache'/str(size)
    pattern=paired/'drafts'/f'teagan{size}.json'
    rest,start,tri,seams,_,_=load(folder,avatar,pattern,18,size)
    cut=np.load(reference/'cut.npz')
    np.testing.assert_array_equal((start/1000).astype('f'),motion(reference)[119])
    for k,value in dict(rest_mm=rest,tri=tri,**seams).items():
        np.testing.assert_array_equal(value,cut[k])
    with tempfile.TemporaryDirectory() as t:
        tmp=Path(t)/'cache'
        shutil.copytree(folder,tmp)
        for key in ['size','step','algorithm','version','body','topology','material','pattern','state','data']:
            spec=json.loads((folder/'index.json').read_text())
            if key=='data':
                data=tmp/'placement.npz'
                buf=bytearray(data.read_bytes())
                buf[47]^=1
                data.write_bytes(buf)
            else:
                spec[key]=None
            (tmp/'index.json').write_text(json.dumps(spec))
            try:
                load(tmp,avatar,pattern,18,size)
            except ValueError as e:
                assert str(e)==f'Invalid static cache: {key}'
            else:
                raise AssertionError(key)
    print(size,'cache roundtrip and 10 negative controls OK')


def q(x,p=95):
    return round(float(np.percentile(x,p)),4)


def mm(delta):
    return np.linalg.norm(delta,axis=-1)*1000


summaries=[]
repeats=[]
comparisons=[]
for s in (30,32,34):
    seed=trial/'mass_1000_ANGULAR_1' if s==32 else transfer/f'Teagan_{s}_1'
    ref=study/f'{s}_continuous_1'
    test_cache(s,ref)
    np.testing.assert_array_equal(motion(seed)[:3],motion(paired/f'{s}_threads'))
    cache=np.load(paired/'cache'/str(s)/'placement.npz')
    a,b=cache['edge'].T
    baseline=motion(ref)[119:]
    for mode in ('continuous','fine','reload','paired'):
        hashes=set()
        for i in (1,2,3):
            d=paired/f'{s}_{i}' if mode=='paired' else study/f'{s}_{mode}_{i}'
            h=sha(d/'motion_m.npy')
            hashes.add(h)
            raw=[json.loads(line) for line in (d/'measurements.jsonl').read_text().splitlines()]
            x=motion(d)
            assert len(x)==len(raw)==(301 if mode in ('reload','paired') else 420)
            assert all(r['frame']==j+1 for j,r in enumerate(raw)) and np.isfinite(x).all()
            affected=[r["frame"] for r in raw if r["non_neighbor"]]
            repeats.append(dict(size=s,mode=mode,repeat=i,frames=len(x),motion_sha256=h,
                                body_pairs=sum(r['body'] for r in raw),
                                remote_frames=len(affected),first_remote=min(affected,default=""),
                                last_remote=max(affected,default=""),
                                remote_pairs=sum(r['non_neighbor'] for r in raw)))
            if i==1:
                path=x[-301:]
                rows=raw[-301:]
                meta=json.loads((d/'input.json').read_text())
                assert meta['cached']==(mode in ('reload','paired'))
                if mode!='fine':
                    cut=np.load(d/'cut.npz')
                    for k in cut.files:
                        if k!='start_mm':
                            np.testing.assert_array_equal(cut[k],cache[k])
                    if mode in ('reload','paired'):
                        np.testing.assert_array_equal(path[0],baseline[0] if mode=='paired' else motion(seed)[119])
                    for frame in (0,1,10,30,120,180,300):
                        dx=mm(path[frame]-baseline[frame])
                        strain=mm(path[frame,a]-path[frame,b])/cache['rest_length_mm']
                        strain_ref=mm(baseline[frame,a]-baseline[frame,b])/cache['rest_length_mm']
                        diff=100*abs(strain-strain_ref)
                        peak=next(k for k,(l,r) in meta['pieces'].items() if l<=dx.argmax()<r)
                        comparisons.append(dict(size=s,mode=mode,elapsed=frame,mm50=q(dx,50),mm95=q(dx),
                                                mm_max=q(dx,100),peak_region=peak if dx.max() else '',
                                                abs_strain_pp95=q(diff),abs_strain_pp_max=q(diff,100)))
                drift=mm(path[-1]-path[0])
                speed=mm(np.diff(path[-31:],axis=0))*60
                end=rows[-1]
                summaries.append(dict(size=s,mode=mode,vertices=meta['vertices'],
                    body=sum(r['body'] for r in rows),remote=sum(r['non_neighbor'] for r in rows),
                    seam_pairs=end['self_pairs'],seam_max_mm=end['seam_mm'][-1],
                    edge95_start=rows[0]['edge'][2],edge95_end=end['edge'][2],edge_max_end=end['edge'][-1],
                    warp95_end=end['warp'][2],weft95_end=end['weft'][2],
                    shift_mm50=q(drift,50),shift_mm95=q(drift),shift_mm_max=q(drift,100),
                    last30_shift_mm95=q(mm(path[-1]-path[-31])),speed_mm_s50=q(speed,50),
                    speed_mm_s95=q(speed),speed_mm_s_max=q(speed,100)))
        assert len(hashes)==1,(s,mode,hashes)

table('repeats.csv',repeats)
table('restart.csv',comparisons)
assert len({sha(materials/str(i)/'coupons.csv') for i in (1,2,3)})==1
with (materials/'1/coupons.csv').open() as f:
    coupons=[r for r in csv.DictReader(f) if r['frame']=='120']
assert len(coupons)==26
table('materials.csv',coupons)
for name in ['density','folds']:
    shutil.copy(surface/(name+'.csv'),out)
for name in ['openings','straight']:
    shutil.copy(paths/(name+'.csv'),out)
with (surface/'joined.csv').open() as f:
    joined=list(csv.DictReader(f))
assert len(joined)==12*301
for item in summaries:
    rows=[r for r in joined if r['size']==str(item['size']) and r['mode']==item['mode']]
    assert list(map(lambda r:int(r['aligned_frame']),rows))==list(range(120,421))
    item['joined_body']=sum(int(r['body']) for r in rows)
    item['joined_self']=sum(int(r['crossings']) for r in rows)
table('hold.csv',summaries)
print('OK',len(repeats),'trajectories',sum(r['frames'] for r in repeats),'frames',len(joined),'joined frames')
