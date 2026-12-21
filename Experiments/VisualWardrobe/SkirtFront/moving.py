"""Same Chaos states, same current body, paired display alternatives."""
from replay import Path,sys,np,wp,Package,replay,DisplayFit,SimpleNamespace
from restore import reconstruct

def load(p,root,uid,clip):
    b,layers,_=p.open(uid)
    g,v=layers[-1]
    top=len(layers)>1
    name=uid+'_'+clip
    def read(key):
        return np.load(root/name/(key+'.npy'),mmap_mode='r')
    x,y,z,shown=map(read,['skin','guide','mixed','shown'])
    raw=np.memmap(root/'main'/(name+'.solver'),'f','r',shape=z.shape)
    weight=np.concatenate([a['blend'] for _,a in layers[::-1]])
    body,parts=reconstruct(p,uid)
    f=b['faces']
    bound=x
    if top:
        body=np.vstack([body,parts[0]])
        f=np.vstack([f,layers[0][0]['f']+x.shape[1]])
        bound=np.concatenate([x,y[:,len(g['mass']):]],axis=1)
    m=SimpleNamespace(key='W44_B',pin=v['pin'],g=g,envelope=g['hard_ratio'])
    geo=SimpleNamespace(t=g['f'].astype('i'),f=f.astype('i'))
    dev=DisplayFit(m,geo,body,parts[-1]).dev
    return SimpleNamespace(dev=dev,skin=x,bound=bound,guide=y,raw=raw,mixed=z,shown=shown,
                           weight=weight,ids=None)

if __name__=='__main__':
    out,cache,single,continuous=map(Path,sys.argv[1:5])
    probe="--probe" in sys.argv
    wp.set_device('cuda:0')
    p=Package(cache)
    b,((t,_),(g,v)),_=p.open('W09_W44')
    for case,uid,src,clip in [('fast_base','W44',single,'squat'),('fast_top','W09_W44',single,'squat'),
                               ('joined','W09_W44',continuous,'joined')]:
        d=load(p,src,uid,clip)
        if probe:
            levels=dict(replay=1.)
            levels.update({f'rate{rate}_{pct}':pct/100 for rate in (10,50,100) for pct in (25,50,75)})
            sl=slice(240,266) if case=='joined' else slice(71,86)
            replay(out,'probe_'+case,d,g,b,t,sl,levels)
        else:
            replay(out,case,d,g,b,t,slice(36,None),dict(replay=1.,rate10=0.,rate20=0.,rate50=0.,off=0.,rate50_25=.25))
