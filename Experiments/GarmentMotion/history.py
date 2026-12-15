"""Two end states along the axial motion. Only the requested angle is sampled at runtime."""
import sys,time
from pathlib import Path
import numpy as np
from prepare import write,fresh
def read(p):return np.genfromtxt(p,names=True,dtype=None,delimiter=',',encoding='utf8')
def predict(table,angles,s=0):
    result=[]
    for a in angles:
        target=15.5*a/68
        s+=(target-s)*(.19 if target>s else .085)
        i=min(int(a/4),16)
        alpha=a/4-i
        v=(1-alpha)*table[i]+alpha*table[i+1]
        result.append(((1-s/15.5)*v[0]+s/15.5*v[1]).max())
    return np.array(result)
if __name__=='__main__':
    cache,root,report=map(Path,sys.argv[1:])
    out=fresh('Anny_A_pose_and_slide_prediction')
    keys=read(cache/'pose.csv')
    rows=[]
    for size,case in [(30,'tight'),(34,'loose')]:
        lines=np.array([[r['line_'+str(i)] for i in range(9)] for r in keys[keys['size']==size]])
        table=lines.reshape(18,3,9)[:,[0,2],:].astype('f')
        table.tofile(out/f'{size}_history.bin')
        for track in ['common','paths']:
            angles=read(root/track/'scenario.csv')['elbow_delta_deg']
            preds=[]
            for rep in range(3):
                start=time.monotonic()
                preds.append(predict(table,angles))
                assert np.array_equal(preds[0],preds[-1])
            results=read(report/'frames.csv')
            z=results[(results['case']==case)&(results['track']==track)]
            for name,pred in [('pose',z['nominal']),('slide',preds[0])]:
                err=abs(pred-z['actual'])
                row=dict(size=size,track=track,state=name,median_mm=np.median(err),p95_mm=np.percentile(err,95),
                         max_mm=err.max(),mean_mm=err.mean())
                for pct in (0,5,10,15,20):
                    budget=220*(1+pct/100)
                    row[f'different_{pct}']=int(np.sum((pred>budget)!=(z['actual']>budget)))
                rows.append(row)
    write(out/'prediction.csv',rows)
