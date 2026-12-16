"""One actual UE repeat. Both windows track the same skeleton landmark."""
from analyze import joint,frames
from observe import *
import json,base64,shutil
from pattern import N

def encode(x,typ='f'):
    a=np.ascontiguousarray(x,typ)
    assert np.array_equal(a,x)
    return base64.b64encode(a).decode()

def save(d,r,path,prefix,steps):
    name=prefix+r['key']
    s=load7(d,r)
    meta=info(d)[r['key']]
    g=np.load(meta['fixed_file'])
    a,x,z,p,q,y=read7(d,r)
    stat=np.load(d/'observed'/(r['label']+'.npy'))[steps]
    root=joint(s,'root')
    waist=root-root[:1]
    waist[:,2]+=float(meta['waist_z'])
    full=waist.copy();full[:,2]-=20
    hip=(joint(s,'upperleg01.L')+joint(s,'upperleg01.R'))*.5
    knee=(joint(s,'lowerleg01.L')+joint(s,'lowerleg01.R'))*.5
    wide=full.copy();wide[:,2]-=40
    targets=np.stack([full,waist,hip,knee,(waist+knee)*.5,wide],axis=1)
    slip=10*(waist[:,2]+1.5-x[:,:N,2].mean(1))
    hits=np.column_stack((stat[:,[0,16,2,3,4]],slip[steps])).round(3)
    item=dict(x=encode(y[steps]),z=encode(z[steps]),cloth=encode(x[steps]),tri=encode(g['tri'],'H'),
              uv=encode(g['uv'][g['panels']].astype('f')),n=x.shape[1],hits=hits.tolist())
    payload=dict(frames=steps,targets=targets[steps].tolist(),body=encode(s['faces'],'H'),size=y.shape[1],options=dict(fit=item))
    (path/(name+'.js')).write_text('loadCase('+json.dumps(name)+','+json.dumps(payload,separators=(',',':'))+')\n')
    print(name,len(steps),flush=True)

if __name__=='__main__':
    main,external,support,out=map(Path,sys.argv[1:])
    folder=out/'review'
    path=folder/'data'
    path.mkdir(exist_ok=True,parents=True)
    text=Path('Experiments/TissueUnderCloth/view.js').read_text()
    i,j=text.index('    const start='),text.index('    const c=Math.cos')
    (folder/'view.js').write_text(text[:i]+'    const focus=d.targets[f][view.marker]\n'+text[j:])
    for d,prefix in [(main,''),(external,'post_'),(support,'belt_')]:
        for r in jobs7(d):
            if r['rep']!='1':continue
            if prefix=='post_' and not r['key'].endswith('_A'):continue
            loc=d/'observed'/(r['label']+'.npy')
            for i in range(1200):
                if loc.exists():break
                time.sleep(2)
            save(d,r,path,prefix,frames)
            if prefix=='belt_' and r['key'].endswith('_A'):
                save(d,r,path,'play_',list(range(300,1261,3)))
