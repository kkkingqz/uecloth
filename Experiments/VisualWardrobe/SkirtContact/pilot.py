"""Small paired GPU trials on difficult poses before the continuous runs."""
from device import *
from evaluate import strain
from area import sample


def main(o,c5,h,ax,trial):
    wp.set_device('cuda:0')
    rows=[]
    for b in 'SBT':
        s=model(ax,'W44_'+b)
        m=s.m
        neutral=frame(data(c5,h,s,b,'band','normal','rest'),0,len(m.rest))
        dev=Display(s,neutral[0])
        plan=[(24,36),(8,36)] if trial=='base' else [(32,36)]
        for passes,steps in plan:
            dev.prepare(neutral,passes,steps,trial!="base",dict(detail=1.3,aligned=-1.).get(trial,0.))
            for mode in (['band','renew'] if b!='T' else ['band']):
                for preset in ['normal','drop']:
                    rec=data(c5,h,s,b,mode,preset,'move')
                    for i in [0,33,38,40,41,44,47,50,51,53,60,71]:
                        batch=frame(rec,i,len(m.rest))
                        p,gpu,cost=dev.compute(batch)
                        x=batch[0].astype(float)
                        p=(p*.001).astype(float)*1000
                        pairs=m.geo.pairs(x,[p])[0]
                        r=strain(s.tr.g,p)/m.envelope
                        area,low,_=sample(s.tr.g,p)
                        reference=sample(s.tr.g,batch[2].astype(float))[0]
                        idx=np.argmax(r.max(1))
                        rows.append(dict(b=b,mode=mode,preset=preset,frame=i,passes=passes,steps=steps,
                                         body=pairs[0],self=pairs[1],ratio=r.max(),over=(r.max(1)>1).sum(),
                                         height=s.tr.g['height_mm'][m.geo.t[idx]].mean(),
                                         u=s.front[m.geo.t[idx]].mean(),area=area,low5=low,
                                         change_pct=100*(area/reference-1),gpu=gpu,wall=cost))
            save(o/(trial+'.csv'),rows)
            print(b,passes,steps,flush=True)


if __name__=='__main__':
    main(*map(Path,sys.argv[1:5]),sys.argv[5])
