"""Common 60 Hz skeleton track and material points, world cm, Z up."""
from pathlib import Path
import csv,hashlib,sys,json
import numpy as np
ids='ABHNLOT'
zones=['chest.L','chest.R','abdomen','arm.L','arm.R','thigh.L','thigh.R']
modes=['pose','gravity','inertia','instant','normal','full','coarse','absolute']
phases={'rest':(0,300),'slow':(300,480),'fast':(540,576),'lean':(636,792),
        'turn':(816,924),'leg':(954,1056),'shift':(1104,1140),'settle':(1140,1260)}
cfg={'chest':(3.25,.42,.46,1.8),'abdomen':(3.8,.51,.34,1.4),'arm':(4.6,.55,.24,1.),'thigh':(4.1,.48,.30,1.2)}

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def unit(x):return x/np.linalg.norm(x)
def smooth(u):
    t=np.clip(u,0,1)
    return t*t*t*(10+t*(6*t-15))

def track():
    time=np.arange(1261)
    def ramp(a,b):return smooth((time-a)/(b-a))
    flex=ramp(300,390)-ramp(390,480)+ramp(540,558)-ramp(558,576)
    leg=ramp(954,990)-ramp(1020,1056)
    return np.column_stack([time,time/60,85*flex,30*flex,28*(ramp(636,684)-ramp(744,792)),
                            45*(ramp(816,840)-ramp(900,924)),32*leg,24*leg,40*ramp(1104,1140)])

def rotation(axis,deg,p):
    x,y,z=axis
    cross=np.array([[0,-z,y],[z,0,-x],[-y,x,0]])
    a=np.deg2rad(deg[:,None,None])
    m=np.tile(np.eye(4),(len(deg),1,1))
    m[:,:3,:3]+=np.sin(a)*cross+(1-np.cos(a))*(cross@cross)
    m[:,:3,3]=p-m[:,:3,:3]@p
    return m

def matrices(top,s,tr):
    labels=top['labels'].tolist()
    heads=s['bone_heads_cm'].astype(float)
    shoulder,elbow,wrist=[heads[labels.index(k+'.L')] for k in ('upperarm01','lowerarm01','wrist')]
    axis=unit(np.cross(elbow-shoulder,wrist-elbow))
    m=np.empty((len(tr),len(labels),4,4))
    for i,(name,parent) in enumerate(zip(labels,top['parents'])):
        assert parent<i
        p=heads[i]
        if parent<0:
            m[:,i]=np.eye(4)
            m[:,i,0,3]=tr[:,8]
        else:m[:,i]=m[:,parent]
        if name.startswith('spine'):
            m[:,i]=m[:,i]@rotation((1,0,0),tr[:,4]/5,p)@rotation((0,0,1),tr[:,5]/5,p)
        if name=='upperarm01.L':m[:,i]=m[:,i]@rotation((1,0,0),-tr[:,3],p)
        if name=='lowerarm01.L':m[:,i]=m[:,i]@rotation(axis,tr[:,2],p)
        if name=='upperleg01.L':m[:,i]=m[:,i]@rotation((1,0,0),-tr[:,6],p)
        if name=='lowerleg01.L':m[:,i]=m[:,i]@rotation((1,0,0),tr[:,7],p)
    assert np.allclose(m[390],m[558])
    return np.ascontiguousarray(m[:,:,:3])

def soft(top,s):
    x=s['vertices_cm'].astype(float)
    labels=top['labels'].tolist()
    heads=s['bone_heads_cm'].astype(float)
    weights=np.zeros((len(x),len(labels)))
    np.add.at(weights,(np.arange(len(x))[:,None],top['indices']),top['weights'])
    def region(prefix,side=''):
        sel=[v.startswith(prefix) and v.endswith(side) for v in labels]
        return weights[:,sel].sum(1)
    trunk=region('spine')+region('pelvis')
    front=smooth((-x[:,1]-2)/7)
    bust=s['bust_z']
    width=np.max(abs(x[abs(x[:,2]-bust)<2,0])*(trunk[abs(x[:,2]-bust)<2]>.7))
    fields=[];bone=[]
    for name in zones:
        kind=name.split('.')[0]
        side=name[-2:]
        if kind=='chest':
            lateral=x[:,0]*(1 if side=='.L' else -1)
            v=trunk*front*smooth(1-((lateral-.49*width)/(.63*width))**2-((x[:,2]-bust)/11)**2)*smooth(lateral/4)
            b='spine02'
        elif kind=='abdomen':
            v=trunk*front*smooth(1-(x[:,0]/14)**2-((x[:,2]-s['waist_z']+3)/14)**2)
            b='spine04'
        else:
            upper,lower=('upperarm','lowerarm') if kind=='arm' else ('upperleg','lowerleg')
            b=upper+'01'+side
            a=heads[labels.index(b)]
            u=heads[labels.index(lower+'01'+side)]-a
            t=(x-a)@u/(u@u)
            v=region(upper,side)*smooth((t-.06)/.37)*smooth((.95-t)/.42)
        fields.append(v)
        bone.append(labels.index(b))
    mask=np.array(fields).T
    mask/=np.maximum(1,mask.sum(1,keepdims=True))
    active=np.flatnonzero(mask.max(1)>1e-5)
    matrix=mask[active].astype('f')
    centres=(matrix.T@x[active])/matrix.sum(0,dtype=float)[:,None]
    return active,matrix,np.array(bone),centres

def main(d,src):
    tr=track()
    np.savetxt(d/'trajectory.csv',tr,delimiter=',',header='frame,time_s,elbow,shoulder,lean,turn,hip,knee,x_cm',comments='',fmt='%.15g')
    tr=np.loadtxt(d/'trajectory.csv',delimiter=',',skiprows=1)
    (d/'figures.txt').write_text('\n'.join(ids)+'\n')
    (d/'settings.json').write_text(json.dumps(dict(phases=phases,zones=zones,parameters=cfg,modes=modes),indent=2))
    records=[]
    rows={r['id']:r for r in csv.DictReader(src.open())}
    for name in ids:
        r=rows[name]
        av=Path(r['avatar'])
        assert sha(av/'A.npz')==r['body_sha256'] and sha(av/'topology.npz')==r['topology_sha256']
        top=np.load(av/'topology.npz')
        s=np.load(av/'A.npz')
        x=s['vertices_cm'].astype(float)
        active,mask,bone,centres=soft(top,s)
        m=matrices(top,s,tr)
        if name=='A':
            marks=active[np.argmax(mask*(1.-.004*x[active,1,None]),axis=0)]
        assert np.isin(marks,active).all()
        for j,k in enumerate(zones):
            records.append(dict(figure=name,zone=k,vertex=marks[j],bone=top['labels'][bone[j]],weight=mask[np.searchsorted(active,marks[j]),j],**dict(zip('xyz',x[marks[j]]))))
        np.savez(d/(name+'.npz'),active=active,mask=mask,bone=bone,centre=centres,marks=marks,rest=x,matrices=m,
                 faces=top['faces'].astype('i'),indices=top['indices'],weights=top['weights'],labels=top['labels'],heads=s['bone_heads_cm'])
        with (d/(name+'.input')).open('wb') as f:
            def put(a,t):np.asarray(a,t).tofile(f)
            put([len(x),len(top['labels']),len(top['faces']),len(tr),len(active)],'i')
            put(x,'d');put(top['indices'],'i');put(top['weights'],'f');put(top['faces'],'i')
            put(active,'i');put(mask,'f');put(m,'d')
            for j,k in enumerate(zones):
                put(bone[j],'i');put(cfg[k.split('.')[0]],'d');put(centres[j],'d')
        print(name,len(active),[round(float(row['weight']),3) for row in records[-7:]],flush=True)
    with (d/'markers.csv').open('w') as f:
        w=csv.DictWriter(f,records[0],lineterminator='\n')
        w.writeheader()
        w.writerows(records)
if __name__=='__main__':main(*map(Path,sys.argv[1:]))
