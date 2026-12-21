"""Full reference on the same current skeletal and tissue inputs. No solver feedback."""
import os,sys
from pathlib import Path
from types import SimpleNamespace
import numpy as np
from costs import save,read
from live import Character,wp,Package,peak
from package_io import SETS
from StrapTransfer.load_case import Pull

TICKS={0,35,89,143,197,239,251,256,269,299,300,389}


def compare(folder):
    wp.set_device('cuda:0')
    assert os.environ['TRP_W44_FRONT']=='soft'
    package=Package(folder/'fit/package')
    out=folder/'live'
    rows=[]
    for uid in SETS:
        c=Character(package,uid)
        guard=Pull(package,uid,'joined','guard') if uid.endswith('W21') else None
        dst=out/(uid+'_fast0')
        wr=read(dst/'timing.csv')
        skin,guide,mixed,shown=[np.load(dst/(k+'.npy'),mmap_mode='r') for k in ('skin','guide','mixed','shown')]
        nb=len(c.rest)
        src=np.memmap(dst/'source.bin','f','r',shape=(390,1248+3*nb+6*len(c.gids)))
        mask=np.concatenate([v.pin for v in c.models[::-1]])
        for i in range(390):
            if 0<i<36 and i not in TICKS:
                assert int(wr[i]['cached'])
                continue
            a=src[i].astype(float)
            t=a[:1248].reshape(104,3,4)
            base,g,s=np.split(a[1248:].reshape(-1,3)*10,[nb,nb+len(c.gids)])
            if i not in TICKS:
                # The only history used by the full guide between samples is
                # prev/hold. Advance both from this frame, with the same bind bias.
                x=base.copy()
                x[c.gids]+=g
                d=np.zeros_like(x)
                d[c.gids]=s-g
                pose=SimpleNamespace(matrix_cm=t,step=i,reset=False)
                for v in c.models:
                    v.step(pose,base,x-c.bias,d-c.noise)
                assert abs(c.models[-1].hold-float(wr[i]['carry_mm']))<1.e-5
                continue
            if i!=35:
                body,y,_,state=c.tick(i,t,base,g,s,i==0,True)
            target=guard.step(c,y,i) if guard else y
            # Hold the Chaos mixture fixed, testing the output correction alone.
            visible=c.display(mixed[i])[0] if i else mixed[i]
            if guard and i:
                visible[:c.n]=guard.constrain(c,visible[:c.n].astype(float)*1000)*.001
            guide_err=target-guide[i].astype(float)*1000
            rows.append(dict(body=package.body,uid=uid,tick=i,
                skin_mm=peak(body-skin[i].astype(float)*1000),
                guide_mm=peak(guide_err),pins_mm=peak(guide_err[mask]),
                same_mix_mm=peak((visible-shown[i])*1000),
                pressure_delta=abs(state['press']-float(wr[i]['press'])),
                carry_delta_mm=abs(state['carry_mm']-float(wr[i]['carry_mm']))))
        print(package.body,uid,rows[-1],flush=True)
    assert len(rows)==len(SETS)*len(TICKS)
    save(folder/'control.csv',rows)


if __name__=='__main__':
    compare(Path(sys.argv[1]))
