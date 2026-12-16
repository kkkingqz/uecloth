"""Snapshots with fixed frames and common camera targets. Validate serialized arrays."""
from geo import *
import base64,shutil,json
frames=[300,301,306,330,390,480,558,576,714,792,840,858,924,990,1104,1116,1140,1260]
def encode(a,typ='f'):
    data=np.ascontiguousarray(a,typ)
    encoded=base64.b64encode(data.tobytes()).decode()
    assert np.array_equal(np.frombuffer(base64.b64decode(encoded),typ).reshape(data.shape),a)
    return encoded
def save(d,r,path):
    name=r['key']+('_rest' if r['source'] else '')
    if (path/(name+'.js')).exists():return
    s=load7(d,r)
    g=np.load(info(d)[r['key']]['fixed_file'])
    a,x,z,p,q,y=read7(d,r)
    ii=np.array(frames)-(1261-len(a))
    stat=np.load(d/'observed'/(r['label']+'.npy'))[ii]
    x=x[ii];y=y[ii];z=z[ii]
    # Exact reference joints from the common skeleton. Both views follow the same anatomical point.
    labels=list(s['labels'])
    def point(name):
        i=labels.index(name)
        return s['matrices'][frames,i]@np.r_[s['heads'][i],1]
    root=point('root')
    root[:,2]=2
    targets=np.stack([root,point('wrist.L'),point('lowerarm01.L'),point('upperarm01.L'),
                    point('neck01'),point('spine05'),s['pose'][frames,s['marks'][0]]],axis=1)
    obs=stat[:,[0,1,2,3,4,5,15,20,21]].round(3).tolist()
    item=dict(x=encode(y),z=encode(z),cloth=encode(x),tri=encode(g['tri'],'H'),uv=encode(g['uv'][g['panels']].astype('f')),
              n=x.shape[1],hits=obs)
    payload=dict(frames=frames,targets=targets.tolist(),body=encode(s['faces'],'H'),size=y.shape[1],options=dict(fit=item))
    (path/(name+'.js')).write_text('loadCase('+json.dumps(name)+','+json.dumps(payload,separators=(',',':'))+')\n')
    print(name,len(frames),flush=True)
if __name__=='__main__':
    d1,d2,out=map(Path,sys.argv[1:])
    folder=out/'review'
    path=folder/'data'
    path.mkdir(exist_ok=True,parents=True)
    text=Path('Experiments/TissueUnderCloth/view.js').read_text()
    # Replace marker tracking with shared bone targets. Preserve the 8.6 lighting and rasterizer.
    offset=text.index('    const start=')
    end=text.index('    const c=Math.cos',offset)
    (folder/'view.js').write_text(text[:offset]+'    const focus=d.targets[f][view.marker]\n'+text[end:])
    for d in (d1,d2):
        for r in jobs7(d):
            if r['rep']!='1' or r['key']=='same32_A':continue
            loc=d/'observed'/(r['label']+'.npy')
            for i in range(540):
                if loc.exists():break
                time.sleep(2)
            save(d,r,path)
