"""Paired snapshots sampled from actual UE buffers, first repeats only."""
from records import *
import base64,shutil,json
c,d,out=map(Path,sys.argv[1:])
folder=out/'review'
(folder/'data').mkdir(parents=True,exist_ok=True)
def encode(a,typ='f'):
    return base64.b64encode(np.ascontiguousarray(a,typ).tobytes()).decode()
for k in 'ABHNLOT':
    s=baseline(c,k)
    labels=[f'teagan{n}_{k}_moving_1' for n in [32,34]]
    obs=[np.load(c/'observed'/(label+'.npy')) for label in labels]
    frames=sorted({0,300,390,480,558,576,720,840,990,1104,1116,1122,1139,1140,1146,1157,1260,
                   *[int(r[:,2].argmax()) for r in obs]})
    base=s['pose'][frames].copy()
    base[:,s['active']]+=s['full'][frames]
    opts={'free':dict(x=encode(base))}
    for i,label in enumerate(labels):
        _,x,z,p,q,y=buffers(c,label)
        g=np.load(info(c)[label.rsplit('_',2)[0]]['fixed_file'])
        opts[str(32+i*2)]=dict(x=encode(y[frames]),z=encode(z[frames]),cloth=encode(x[frames]),
                      tri=encode(g['tri'],'H'),uv=encode(g['uv'][g['panels']]),n=x.shape[1],
                      hits=obs[i][frames,:3].round(3).tolist())
        del x,z,p,q,y
    _,_,z,p,q,y=buffers(d,f'teagan32_{k}_sliding_1')
    opts['band']=dict(x=encode(y[frames]),z=encode(z[frames]))
    focus=[s['marks'][0],s['marks'][2],s['marks'][3],s['marks'][5]]
    for name in ['lowerarm01.L','wrist.L','upperarm01.L','neck01','spine05']:
        h=s['heads'][list(s['labels']).index(name)]
        focus.append(norm(s['rest']-h).argmin())
    payload=dict(frames=frames,marks=np.int32(focus).tolist(),body=encode(s['faces'],'H'),size=base.shape[1],options=opts)
    (folder/'data'/(k+'.js')).write_text('showFigure('+json.dumps(k)+','+json.dumps(payload,separators=(',',':'))+')\n')
    print(k,frames,flush=True)
