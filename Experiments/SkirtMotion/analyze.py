"""Descriptive diagnostics. No pass threshold or fit decision from the dynamic series."""
from observe import *
from pattern import N
sys.path.append('Experiments/GarmentRelease')
from analyze_skirt_support import material_metrics
phases={'rest':(30,300),'walk':(300,540),'wide':(600,840),'side':(870,960),'lift':(990,1152),
        'end':(1200,1260),'common':(300,1260)}
frames=[0,30,180,300,360,375,405,540,660,675,705,840,915,960,1038,1074,1152,1260]

def joint(s,key):
    i=list(s['labels']).index(key)
    return s['matrices'][:,i]@np.r_[s['heads'][i],1]

def first(v):return int(v.argmax()) if v.any() else -1

def item(args):
    d,r=args
    label,key=r['label'],r['key']
    path=d/'observed'/(label+'.npy')
    for i in range(1200):
        if path.exists():break
        time.sleep(2)
    v=np.load(path)
    raw,x,z,p,q,y=read7(d,r)
    s=load7(d,r)
    data=info(d)[key]
    g=dict(np.load(data['fixed_file']))
    times=np.genfromtxt(d/(label+'.csv'),delimiter=',',names=True)
    assert np.array_equal(times['frame'],np.arange(1261))
    assert (times['substeps'][1:]==(2 if r['action']=='twostep' else 4)).all()
    assert times['max_skin_error_cm'].max()<.0001
    assert (times['hold'][30:]==0).all()
    assert np.array_equal(x[0],np.load(data['position_file'])['welded_m']*100)
    if r['action'] in ('spacer','waistpin'):
        spacer=np.memmap(d/(key+'.spacer'),'f','r',offset=x.shape[1]*4).reshape(x.shape)
        assert abs(x[30:,:N]-spacer[30:,:N]).max()<1e-4
    top=x[:,:N].astype(float)
    hem=x[:,-N:].astype(float)
    travel=joint(s,'root')-joint(s,'root')[0]
    def sides(k):
        return [joint(s,k+'.'+j) for j in 'LR']
    knees=sides('lowerleg01');feet=sides('foot');hips=sides('upperleg01')
    knee_z=np.mean(knees,axis=0)[:,2]
    hip_z=np.mean(hips,axis=0)[:,2]
    level=top[:,:,2].mean(1)
    slip=(level[0]+travel[:,2]-level)*10
    drop=(hem[0,:,2].mean()+travel[:,2]-hem[:,:,2].mean(1))*10
    speed=norm(np.diff(hem,axis=0))*600
    radius=norm(hem[:,:,:2]-hem[:,:,:2].mean(1,keepdims=True))
    def perimeter(a):return norm(a-np.roll(a,1,axis=1)).sum(1)
    belt=perimeter(top)
    lower=perimeter(hem)
    w=float(data['waist_z'])
    cap=np.fromfile(d/(key+'.skin'),'f',len(s['rest']),offset=16)
    waist=(abs(s['rest'][:,2]-w)<3)&(cap>0)&(abs(s['rest'][:,0])<25)
    assert waist.any()
    depth=z[:,waist].max(1)*10
    meta=dict(label=label,key=key,style=data['garment'],waist=int(data['size']),figure=key[-1],rep=int(r['rep']))
    t=times[301:]
    step=t['skin_ms']+t['chaos_ms']
    run=dict(**meta,action=r['action'],prep_ms=times['prep_ms'][0],init_ms=times['init_ms'][0],
             skin_ms=np.median(t['skin_ms']),chaos_ms=np.median(t['chaos_ms']),
             p50_ms=np.median(step),p95_ms=np.percentile(step,95),p99_ms=np.percentile(step,99),
             first_below_hip=first(level<hip_z),first_below_knee=first(level<knee_z),
             below_hip_end=int(level[-1]<hip_z[-1]),below_knee_end=int(level[-1]<knee_z[-1]),
             slip_rest_mm=slip[300],slip_end_mm=slip[-1],hem_drop_mm=drop[-1],
             top_end_cm=belt[-1],hem_end_cm=lower[-1],hem_speed95_mm_s=np.percentile(speed[-60:],95),
             waist_rest_mm=depth[300],waist_end_mm=depth[-1],max_skin_error_mm=v[:,13].max())
    stat=[];material=[]
    for phase,(lo,hi) in phases.items():
        sl=slice(lo,hi+1)
        a=v[sl]
        count=lambda j:int((a[:,j]>0).sum())
        sub=hem[sl]-travel[sl,None,:]
        stat.append(dict(**meta,phase=phase,frames=len(a),below_hip=int((level[sl]<hip_z[sl]).sum()),
            below_knee=int((level[sl]<knee_z[sl]).sum()),hits=count(0),peak_mm=a[:,2].max(),area_cm2=a[:,1].max(),
            waist_hits=count(14),hip_hits=count(15),lower_hits=count(16),waist_peak_mm=a[:,21].max(),
            hip_peak_mm=a[:,22].max(),lower_peak_mm=a[:,23].max(),left_hits=count(18),right_hits=count(19),
            both_legs=int(((a[:,18]>0)&(a[:,19]>0)).sum()),self_frames=count(3),self_max=a[:,3].max(),
            lower_self=count(20),skin_added=count(4),flips=count(5),waist_indent_mm=depth[sl].max(),
            indent_mm=z[sl].max()*10,rise_mm=-z[sl].min()*10,inward_ml=a[:,7].mean(),outward_ml=a[:,8].mean(),
            abdomen_load=p[sl,2].mean(),thigh_load=p[sl,5:].mean(),
            max_drop_mm=slip[sl].max(),drop_end_mm=slip[hi],waist_max_cm=belt[sl].max(),
            hem_max_cm=lower[sl].max(),hem_span_z_mm=10*np.ptp(sub[:,:,2],axis=1).max(),
            hem_p95_mm_s=np.percentile(speed[lo:hi],95),radius_cm=radius[sl].mean(),
            knee_gap_cm=norm(knees[0][sl]-knees[1][sl]).max(),
            foot_gap_y_cm=abs(feet[0][sl,1]-feet[1][sl,1]).max()))
    for f in sorted(set(frames+[int(v[:,2].argmax()),int(v[:,23].argmax())])):
        material.append(dict(**meta,frame=f,slip_mm=slip[f],waist_cm=belt[f],hem_cm=lower[f],
             waist_indent_mm=depth[f],body=int(v[f,0]),cloth=int(v[f,3]),lower_pairs=int(v[f,16]),
             depth_mm=v[f,2],**material_metrics(g,x[f])))
    print(label,round(slip[-1],1),round(v[:,2].max(),2),flush=True)
    return [run],stat,material

if __name__=='__main__':
    d,out=map(Path,sys.argv[1:3])
    out.mkdir(parents=True,exist_ok=True)
    with ProcessPoolExecutor(int(sys.argv[3]),mp_context=mp.get_context('fork')) as pool:
        results=list(pool.map(item,[(d,r) for r in jobs7(d)]))
    for name,group in zip(['runs','phases','material'],zip(*results)):
        table(out/(name+'.csv'),[r for rows in group for r in rows])
