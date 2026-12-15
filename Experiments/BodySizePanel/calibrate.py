"""Estimate individual Anny coefficients using the measured response on either side of A."""
from panel import c,axes,stock,generate,modify,read,dump,Path,sys,np,json
controls={
 'G':('bust',-8,'Меньше обхват груди'), 'H':('bust',12,'Больше обхват груди'),
 'I':('shoulder_span',-1.5,'Уже плечи'), 'J':('shoulder_span',3,'Шире плечи'),
 'K':('arm',-3.5,'Меньше обхват руки'), 'L':('arm',6,'Больше обхват руки'),
 'M':('waist',-6,'Меньше обхват талии'), 'N':('waist',9,'Больше обхват талии'),
 'O':('hips',12,'Больше обхват бёдер'), 'P':('height',5,'Выше при той же длине ног'),
 'Q':('arm_length',5,'Длиннее руки'), 'R':('leg_length',3.5,'Длиннее ноги')}
extra={
 'S':dict(description='Низкий рост, большие обхваты',height_cm=155,weight=.91,muscle=.40,proportions=.50,cupsize=.76,firmness=.50,
          local_changes={'measure-bust-circ-incr':.32,'measure-hips-circ-incr':.26,'measure-waist-circ-incr':.35,'measure-upperarm-circ-incr':.26}),
 'T':dict(description='Высокий рост, широкие плечи',height_cm=184,weight=.55,muscle=.74,proportions=.38,cupsize=.47,firmness=.58,
          local_changes={'measure-shoulder-dist-incr':.35,'measure-upperarm-length-incr':.16,'measure-lowerarm-length-incr':.16,
                         'measure-upperleg-height-incr':.12,'measure-lowerleg-height-incr':.12,'measure-waist-circ-incr':-.28,'measure-bust-circ-incr':.22})}
def vector(row):return np.array([row[k] for k in axes])
def main(q):
    d=c.fresh('Anny_25_paired_measurements')
    print(d,flush=True)
    (d/'response.txt').write_text(str(q))
    a=read(q)
    base=vector(a['A'])
    steps=np.array([8]+[.45]*7)
    jac={s:np.stack([(vector(a[k+'_'+tag])-base)/(steps[i]*s)
              for i,k in enumerate(axes)],axis=1) for s,tag in [(-1,'low'),(1,'high')]}
    def solve(z,dx):
        # Select a one-sided derivative from the response for each morph.
        j=np.where(z<0,jac[-1],jac[1])
        return np.linalg.solve(j,dx)
    target={k:np.eye(8)[axes.index(axis)]*delta for k,(axis,delta,_) in controls.items()}
    x={}
    for k,y in target.items():
        x[k]=y.copy()
        for _ in range(3):x[k]=solve(x[k],y)
    active=list(controls)
    best={}
    for n in range(12):
        profiles={'A':stock['A']}
        for k in active:
            x[k]=np.clip(x[k],[-10]+[-.91]*7,[10]+[.93]*7)
            profiles[k]=modify(x[k],controls[k][2])
        if n==0:profiles.update(extra)
        sub=d/f'iteration_{n+1:02d}'
        generate(sub,profiles)
        measured=read(sub)
        assert np.array_equal(vector(measured['A']),base)
        more=[]
        for k in active:
            err=target[k]-(vector(measured[k])-base)
            score=max(abs(err))
            if k not in best or score<best[k][0]:best[k]=score,n+1,profiles[k]
            print(n+1,k,np.round(err,3),flush=True)
            # Exported circumferences are quantized to 0.1 cm. These are generation
            # parameters only. The audit measures the final surfaces independently.
            if score>.035:
                x[k]+=solve(x[k],err)
                more.append(k)
        active=more
        if not active:break
    config={**stock,**{k:t[2] for k,t in best.items()},**extra}
    dump(d/'panel.json',config)
    dump(d/'selection.json',{k:dict(max_error_cm=t[0],iteration=t[1]) for k,t in best.items()})
    print(d)
if __name__=='__main__': main(Path(sys.argv[1]))
