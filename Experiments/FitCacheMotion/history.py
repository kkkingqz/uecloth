"""Compare trial scatter, restarts and the prior simple movements."""
from geo import *

def compare(d,out):
    rows=[]
    jobs=jobs7(d)
    for key in dict.fromkeys(t['key'] for t in jobs):
        group=[j for j in jobs if j['key']==key]
        arrays=[read7(d,j) for j in group]
        for a,b in ((0,1),(0,2),(1,2)):
            for f in (300,301,306,330,390,480,558,576,714,792,840,858,924,990,1104,1116,1140,1260):
                j=f-(1261-len(arrays[0][0]))
                x,z,p,q,y=[(arrays[a][k][j].astype(float)-arrays[b][k][j]) for k in range(1,6)]
                rows.append(dict(key=key,rep1=a+1,rep2=b+1,frame=f,rms_mm=np.sqrt(np.mean(norm(x)**2))*10,
                                 max_mm=norm(x).max()*10,skin_max_mm=norm(y).max()*10,
                                 depth_max_mm=abs(z).max()*10,load_delta=abs(p).max()))
    table(out/'repeat.csv',rows)
if __name__=='__main__':
    d,old,out=map(Path,sys.argv[1:])
    compare(d,out)
    compare8=[]
    for r in jobs7(d):
        if r['action']!='savefit' or not r['key'].startswith('teagan'):continue
        before=np.load(old/'observed'/(r['label']+'.npy'))
        after=np.load(d/'observed'/(r['label']+'.npy'))
        for ph,s,e in [('slow',300,480),('fast',540,576),('lean',636,792),('turn',816,924)]:
            a=before[s:e+1];b=after[s:e+1]
            compare8.append(dict(label=r['label'],phase=ph,prior_peak_mm=a[:,2].max(),combined_peak_mm=b[:,2].max(),
                prior_area_cm2=a[:,1].max(),combined_area_cm2=b[:,1].max(),
                prior_frames=(a[:,0]>0).sum(),combined_frames=(b[:,0]>0).sum(),elbow_frames=(b[:,15]>0).sum()))
    table(out/'motion86.csv',compare8)
    volume=[]
    for r in jobs7(d):
        v=np.load(d/'observed'/(r['label']+'.npy'))
        assert abs(v[:,7]-v[:,8]-v[:,9]).max()<1e-5
        for ph,a,b in [('common',300,1260),('lean',636,792),('turn',816,924),('end',1200,1260)]:
            inward,outward,net=v[a:b+1,7:10].mean(0)
            volume.append(dict(label=r['label'],key=r['key'],rep=r['rep'],phase=ph,inward_ml=inward,
                               outward_ml=outward,net_ml=net,returned_pct=100*outward/inward))
    table(out/'volume.csv',volume)
