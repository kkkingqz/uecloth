"""Bundle indexed 30 Hz recordings and verify the exact quantized surface in the viewer."""
import base64,hashlib,json,os,subprocess,sys
from pathlib import Path
import numpy as np
root=Path(sys.argv[1])
live=sys.argv[2:]==["--live"]
printed=len(sys.argv)>2
source=Path(sys.argv[2]) if printed else root
title='Anny-A-Live' if live else ('Anny-A-Print' if printed else 'Anny-A-Elbow')
template=Path(__file__).with_suffix('.html').read_text()
assets={}
with (root/(title+'.html')).open('w') as html:
    head,tail=template.split('/*RECORDINGS*/')
    html.write(head)
    if live:html.write('const liveControls=true;\n')
    for fit in ('sport','close','loose'):
        modes=('T2','view','smooth','spread') if printed else ('T0','T1','T2','D2','view','smooth','Newton')
        for mode in modes:
            refined=mode in ('smooth','spread')
            if live:
                case='full' if mode in ('T2','smooth') else 'reduced'
                p=root/case/((fit+'-spread.f32') if refined else 'arm/'+fit+'-T2.f32')
            elif mode=='Newton':
                if fit!='sport':continue
                p=root/'newton/B03_A_sport.raw'
            elif mode=='D2':p=root/'display'/(fit+'-T2.f32')
            elif mode=='spread':p=root/(fit+'-spread.f32')
            elif mode=='view':p=source/(fit+'-T2-view.f32')
            elif refined:p=source/(fit+'-smooth-view.f32')
            else:p=source/'arm'/(fit+'-'+mode+'.f32')
            n=1872 if refined else 1200
            x=np.fromfile(p,'<f4').reshape(-1,n,3)[::8 if mode=='Newton' else 2]
            assert len(x)==301
            q=np.rint(x.astype(float)*1000)
            assert np.max(abs(q))<32768
            packed=q.astype('<i2').tobytes()
            key=fit+'-'+mode
            test=root/'preview.f32'
            (q*.001).astype('<f4').tofile(test)
            hits=subprocess.check_output([root/'tube-check','elbow-refined' if refined else 'sleeve',test],
                                          env={**os.environ,'OMP_NUM_THREADS':'6'})
            h=np.fromstring(hits,sep=' ',dtype=int).reshape(301,3)
            assets[key]=dict(n=n,cross=h[:,0].tolist(),fold=h[:,2].tolist(),sha256=hashlib.sha256(packed).hexdigest())
            html.write('tracks["'+key+'"]="'+base64.b64encode(packed).decode()+'";\n')
            if (refined if live else printed and mode!='T2'):
                strain=np.load(root/(key+'-strain.npy'))[::2]
                assert strain.shape==(301,960)
                packed_strain=np.clip(np.rint(strain*10),0,255).astype('u1')
                assets[key]['strain']=base64.b64encode(packed_strain.tobytes()).decode()
                assets[key]['peak']=strain.max(axis=1).round(2).astype(float).tolist()
            print(key,np.count_nonzero(h[:,0]),np.count_nonzero(h[:,2]),flush=True)
    html.write('const meta='+json.dumps(assets,separators=(',',':'))+';\n')
    html.write(tail)
(root/'preview.json').write_text(json.dumps(assets))
