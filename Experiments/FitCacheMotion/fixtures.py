"""Cold, cached, and resumed starts for the common 8.7 protocol."""
import csv,sys,shutil,hashlib,json
from pathlib import Path
import numpy as np
sys.path.insert(0,'Experiments/TissueUnderCloth')
from records import table,sha
op=sys.argv[1]
d,cold,ref,src=map(Path,sys.argv[2:6])
original=Path(sys.argv[6]) if op=='resume' else None
rows={r['case']:r for r in csv.DictReader((src/'selected.csv').open()) if r['mode']=='search'}
finger={r['case']:r['fingerprint'] for r in csv.DictReader((cold/'cache.csv').open())}

def ease(key,r):
    # Fixed diagnostic change across every panel. Keep the starting 3D coordinates.
    g=dict(np.load(r['fixed_file']))
    uv=g['uv']
    uv[:,0]*=1.22
    raw=np.stack([g['panels'].ravel(),np.roll(g['panels'],-1,1).ravel()],axis=1)
    e,ix=np.unique(np.sort(g['idx'][raw],axis=1),axis=0,return_inverse=True)
    assert np.array_equal(e,g['edges'])
    g['cap'][:]=np.inf
    np.minimum.at(g['cap'],ix.ravel(),np.linalg.norm((uv[raw[:,1]]-uv[raw[:,0]])*g['scale'],axis=1))
    flat=uv[g['panels']]
    inv=np.linalg.inv(flat[:,1:]-flat[:,:1])
    coeff=inv/g['scale'][None,:,None]
    g['gradient']=np.concatenate([-coeff.sum(2,keepdims=True),coeff],axis=2)
    np.savez(d/(key+'.npz'),**g)
    r['fixed_file']=str(d/(key+'.npz'))
    r['fixed_sha256']=sha(d/(key+'.npz'))
    for ext,a in [('.bin',flat[:,[0,2,1]]),('.skin',inv)]:
        path=d/(key+ext)
        payload=np.ascontiguousarray(a,'f').tobytes()
        with path.open('r+b') as file:
            file.seek(-len(payload),2)
            file.write(payload)

def spacer(key,s):
    # Separate supported clearance control. The front follows spine02.
    path=d/(key+'.bin')
    n=np.fromfile(path,'i',1)[0]
    x=np.fromfile(path,'f',3*n,offset=16).astype(float).reshape(-1,3)
    m=s['matrices'][:,s['bone'][0]]
    z0=s['rest'][s['marks'][0],2]
    def ramp(x):return np.clip(x,0,1)
    a=ramp((21-abs(x[:,0]))/6)*ramp((-x[:,1]-2)/5)*ramp((19-abs(x[:,2]-z0))/7)
    target=x.copy()
    target[:,1]=np.minimum(x[:,1]-3.5,s['rest'][s['marks'][:2],1].min()-2.5)
    with (d/(key+'.spacer')).open('wb') as f:
        a.astype('f').tofile(f)
        for mat in m:(target@mat[:,:3].T+mat[:,3]).astype('f').tofile(f)

pairs={f'teagan32_{k}':(f'teagan32_{k}','savefit') for k in 'ABHNLOT'}
pairs.update({f'simon34_{k}':(f'simon34_{k}','savefit') for k in 'AB'})
pairs.update(dict(ease34_B=('teagan34_B','moving'),frame34_B=('teagan34_B','spacer'),
    uncpl32_A=('teagan32_A','uncoupled'),low32_L=('teagan32_L','twostep'),flat32_L=('teagan32_L','moving')))
if op=='resume':pairs={k:(k,'resume') for k in ['teagan32_A','teagan32_H','teagan32_L','simon34_B']}|{'same32_A':('teagan32_A','resume')}
if op=='solo':pairs={'teagan32_A':('teagan32_A','moving')}
items=[];lines=[];cases=[];manifest=[]
for rep in (1,2,3):
    for key,(base,test) in pairs.items():
        r=rows[base].copy()
        r['case']=key
        k=base[-1]
        label=key+'_moving_'+str(rep)
        stem=key+str(rep)
        for ext in ['.bin','.skin']:
            p=cold/'cold1'/base/(base+'_search'+ext) if op=='main' and rep==1 else cold/('loaded'+str(rep))/base/('fit'+ext)
            if rep==1:shutil.copy(p,d/(key+ext))
            elif not key.startswith('ease'):assert sha(p)==sha(d/(key+ext))
            if key.startswith('ease'):
                (d/(stem+ext)).symlink_to(key+ext)
            else:(d/(stem+ext)).symlink_to(p)
        folder=ref/'straight' if key.startswith('flat') else ref
        (d/(stem+'.input')).symlink_to(folder/(k+'.input'))
        if rep==1:
            if key.startswith('ease'):ease(key,r)
            if test=='spacer':spacer(key,np.load(ref/(k+'.npz')))
            items.append(r)
        if test=='spacer':(d/(stem+'.spacer')).symlink_to(key+'.spacer')
        if op=='resume':
            old=base+'_moving_'+('1' if key.startswith('same') else str(rep))
            p=original/(old+'.rest')
            row=json.loads((original/(old+'.json')).read_text())
            assert row['fingerprint']==finger[base] and row['hash']==sha(p)
            assert row['motion']==sha(folder/(k+'.input')) and row['module']==sha(Path('Binaries/Linux/libUnrealEditor-TRPCylinder.so'))
            shutil.copy(p,d/(label+'.rest'))
        else:old=''
        lines.append(f'{stem}|1|{label}|{test}')
        cases.append(f'{key}|1|{label}|moving')
        manifest.append(dict(key=key,base=base,rep=rep,label=label,action=test,source=old,fingerprint=finger[base]))
(d/'cases.txt').write_text('\n'.join(lines)+'\n')
(d/'analysis.txt').write_text('\n'.join(cases)+'\n')
(d/'reference.txt').write_text(str(ref)+'\n')
table(d/'selected.csv',items);table(d/'manifest.csv',manifest)
