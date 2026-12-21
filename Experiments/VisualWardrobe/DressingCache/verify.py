"""Compare portable readback, static placement and *unfiltered* Chaos from two UE processes."""
import csv
import sys
import zlib
from pathlib import Path
from types import SimpleNamespace
import numpy as np
from bake import Static
from model import fit,save,rigs
from drive import Equipped
from package_io import Package,SETS,CODES,MAPS,sha
from restore import reconstruct
from fit_surface import snapshot,volume
from inputs import strain
from inspect_outfit import contacts,KEYS

def peak(x):
    return float(np.linalg.norm(x,axis=-1).max())

def validate_drive(cache,placement):
    body=cache.get('body')
    guard={k[6:]:v for k,v in body.items() if k.startswith('guard_')}
    controls=[]
    for code in CODES:
        for mode in ('none','press'):
            name=f'{code}_B_{mode}.npz'
            with np.load(placement/name) as a,np.load(fit/'fit'/name) as b:
                assert set(a.files)==set(b.files)
                for k in a:
                    np.testing.assert_array_equal(a[k],b[k])
        baseline=Static(placement,code,body,guard)
        m=Equipped(cache,code,code)
        for k in MAPS:
            diff=getattr(m,k)-getattr(baseline,k)
            assert diff.nnz==0
        for k in baseline.g:
            np.testing.assert_array_equal(m.g[k],baseline.g[k])
        pose=SimpleNamespace(matrix_cm=np.tile(np.eye(3,4),(len(body['labels']),1,1)),step=0,reset=True)
        base=body['vertices_cm'].astype(float)*10
        def run(model,load):
            x=model.rest
            d=np.zeros_like(x)
            k=model.drive(pose,x,d,base_mm=base,gain=load)
            return snapshot(model,pose,x,d,k)[3][:2]
        for gain in (0.,1.):
            a,b=run(baseline,gain)
            x,y=run(m,gain)
            np.testing.assert_allclose(x,a,atol=1.e-9,rtol=0)
            np.testing.assert_allclose(y,b,atol=1.e-9,rtol=0)
            controls.append(dict(code=code,gain=gain,reference_body_mm=peak(x-a),reference_guide_mm=peak(y-b),
                                 stance_to_drive_mm=peak(x-m.p['skin_mm']),free_to_drive_mm=peak(x-m.rest),
                                 guide_to_loaded_mm=peak(y-m.p['return_xyz_mm'])))
    return controls

def verify(work):
    package=Package(work/'package')
    placement=work/(work/'placement.txt').read_text().strip()
    controls=validate_drive(package,placement)
    save(work/'drive.csv',controls)
    rows=[]
    steps=[]
    previous={}
    for run in ('direct','relocated'):
        root=work/run/'ue'
        main=root/'main'
        log=(main/'run.log').read_text()
        assert 'V07_COMPLETE 9' in log and 'hardware=1 timestamps=1' in log
        assert not any(t in log for t in ('Fatal error:',': Error:','Ensure condition failed:'))
        restored={r['uid']:r for r in csv.DictReader((root/'restored.csv').open())}
        assert set(restored)==set(SETS)
        for uid in SETS:
            body,layers,fitdata=package.open(uid)
            x,q=reconstruct(package,uid)
            g,m=layers[-1]
            outer=uid.split('_')[-1]
            n=len(g['mass'])
            total=sum(len(piece['mass']) for piece,_ in layers)
            f=np.ascontiguousarray(body['faces'],'i')
            base=body['stand_mm']
            empty=np.empty((0,3),'i')
            t=layers[0][0]['f'] if len(layers)==2 else empty
            input_file=root/'room'/uid/'sf7.bin'
            if run=='relocated':
                assert sha(input_file)==sha(work/'direct/ue/room'/uid/'sf7.bin')
            raw=np.fromfile(input_file,'<f4',offset=input_file.stat().st_size-12*(len(x)+total)).reshape(-1,3)
            skin=raw[:len(x)]
            cloth=raw[len(x):]
            np.testing.assert_array_equal(skin,(x*.001).astype('f'))
            np.testing.assert_array_equal(cloth,(np.vstack(q[::-1])*.001).astype('f'))
            h=' '.join(f'{zlib.crc32(v):08x}' for v in (skin,cloth))
            assert 'V961_STANCE '+uid+'_read '+h in log
            read=np.fromfile(main/(uid+'_read.bin'),'f').reshape(2,total,3)
            assert (read==cloth).all()
            data=dict(run=run,uid=uid,read_ms=restored[uid]['read_ms'],bytes=input_file.stat().st_size,
                      set_bytes=(work/'package'/('set_'+uid+'.npz')).stat().st_size,free=restored[uid]['free'])
            model=Equipped(package,uid,outer)
            old,self_hit,added,reserve=model.ins.pairs(base,f,[x])[0]
            data.update(shift_mm=peak(x-base),volume_change_ml=(volume(x[f])-volume(base[f]))/1000.,
                        new_skin_pairs=int(added),reserve_pairs=int(reserve),skin_carried=int(old))
            delta=np.linalg.norm((x-base)[fitdata['ids']],axis=1)
            assert np.isfinite(delta).all()
            if uid=='W09':
                a=read[:1]
                trace=None
            else:
                assert 'V961_STANCE '+uid+'_settle '+h in log
                a=np.fromfile(main/(uid+'_settle.solver'),'f').reshape(37,total,3)
                trace=np.genfromtxt(main/(uid+'_settle.csv'),names=True,delimiter=',')
                assert len(trace)==37 and (trace['step']==np.arange(37)).all()
                assert (trace['dynamic']==int(data['free'])).all() and trace['restart'].sum()==1
                assert trace['pin_mm'].max()==trace['proxy_mm'].max()==0
                assert (trace['sub'][1:]==4).all() and (trace['it'][1:]==4).all()
                assert (trace['gpu_ms']>0).any()
                pin=np.concatenate([v['pin'] for _,v in layers[::-1]])
                assert (a[:,pin]==cloth[pin]).all()
            assert np.array_equal(a[0],cloth) and np.isfinite(a).all()
            hits=contacts(work/'measure.so',f,g['f'],empty,t,n,0,np.broadcast_to(skin,(len(a),*skin.shape)),[a])[:,0]
            ratios=np.array([max((strain(piece,frame.astype(float)*1000)/piece['hard_ratio']).max()
                       for (piece,_),frame in zip(layers[::-1],[y[:n],y[n:]])) for y in a])
            for i,hits_i in enumerate(hits):
                steps.append(dict(run=run,uid=uid,step=i,peak_ratio=ratios[i],**dict(zip(KEYS,hits_i))))
            data.update(start_body=int(hits[0,0]+hits[0,2]),start_self=int(hits[0,3]+hits[0,8]),start_layers=int(hits[0,5]),
                        start_ratio=ratios[0],steps=len(a)-1,
                        body_steps=int((hits[1:,[0,2]]>0).any(1).sum()),self_steps=int((hits[1:,[3,8]]>0).any(1).sum()),
                        layer_steps=int((hits[1:,5]>0).sum()),over_steps=int((ratios[1:]>1).sum()),
                        peak_ratio=ratios.max(),motion_mm=peak((a-a[0])*1000),
                        repeat_mm=peak((a-previous[uid])*1000) if run=='relocated' else '')
            previous[uid]=a
            rows.append(data)
            print(uid,run,data['start_body'],data['start_self'],data['start_layers'],data['body_steps'],
                  data['self_steps'],data['layer_steps'],data['over_steps'],flush=True)
    save(work/'steps.csv',steps)
    save(work/'results.csv',rows)
    # Keep measurements even if a new package regresses at the point of dressing.
    for row in rows:
        for field in ('start_body','start_self','start_layers','new_skin_pairs','reserve_pairs'):
            assert row[field]==0,(row['run'],row['uid'],field,row[field])
        assert row['start_ratio']<=1,(row['uid'],row['start_ratio'])


if __name__=='__main__':
    verify(Path(sys.argv[1]))
