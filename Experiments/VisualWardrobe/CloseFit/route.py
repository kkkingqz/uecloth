"""Drive from V06 without using segment names. Save contact history for selected geometry checks."""
from model import *
from concurrent.futures import ProcessPoolExecutor
import time

def route(job):
    out,code,body=job
    start=time.monotonic()
    model=Model(code,body)
    rows=[]
    # Quantify changes to the pressure distribution as well as the mean.
    fields=[]
    for pose,x,d,k in model.frames():
        p=k['pressure']
        if not rows:
            ref=p
        left=model.rest[model.ids,0]>0
        def mean(where):
            return float(np.average(p[where],weights=model.w[where]))
        row=dict(item=code,body=body,step=pose.step,reset=int(pose.reset),gain=k['gain'],
                 load=k['load'],left=mean(left),right=mean(~left),
                 from_stand=model.weights@abs(p-ref),gravity=k['gravity_effect'],
                 tension=k['tension'],opening_mm=k['opening'],drive_mm=k['travel'],
                 carry_mm=k['held'],limit_mm=4*k['load'],offset_mm=k['travel']-k['held'],
                 slide_mm=0 if pose.reset else k['travel']-k['held']-rows[-1]['offset_mm'],
                 suppression=model.weights@(.65*p))
        assert abs(k['held'])<=row['limit_mm']+1.e-8
        assert not pose.reset or k['held']==0
        assert 0<=k['load']<=1
        rows.append(row)
        fields.append(p.astype('<f4'))
    np.save(out/'cache'/(model.key+'.npy'),np.stack(fields))
    save(out/'metrics'/(model.key+'.csv'),rows)
    print(model.key,len(rows),round(time.monotonic()-start,2),flush=True)


if __name__=='__main__':
    out=Path(sys.argv[1])
    with ProcessPoolExecutor(max_workers=6) as pool:
        list(pool.map(route,[(out,code,b) for b in 'SBT' for code in ('W44','W09')]))
