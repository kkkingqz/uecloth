"""Alternating hip and knee angles in degrees. Walk in place, no foot IK."""
from pathlib import Path
import sys,csv,shutil
import numpy as np
sys.path.insert(0,'Experiments/TissueKinematics')
import prepare as kine
src,out=map(Path,sys.argv[1:])
kine.ids='ABMNOS'
t=np.arange(1261)
def ramp(a,b):return kine.smooth((t-a)/(b-a))
def hold(a,b,c,d):return ramp(a,b)-ramp(c,d)
def cycle(a,amp):
    u=2*np.pi*(t-a)/60
    w=hold(a,a+30,a+210,a+240)
    l=np.sin(u)
    return w[:,None]*np.stack([amp*l,-amp*l,amp*1.3*np.maximum(np.cos(u),0)**2,
        amp*1.3*np.maximum(-np.cos(u),0)**2,1.8*l,.9*np.sin(2*u),5*l],axis=1)
hl,hr,kl,kr,x,z,yaw=(cycle(300,14)+cycle(600,27)).T
lift=hold(1020,1062,1086,1128)
hl+=lift*48
kl+=lift*45
side=hold(870,900,930,960)*12
lean=hold(990,1038,1104,1152)*28
tr=np.column_stack((t,t/60,hl,hr,kl,kr,side,x,z,yaw,lean))
def matrices(top,s,tr):
    h=s['bone_heads_cm']
    labels=top['labels']
    m=np.empty((len(t),len(h),4,4))
    for i,(k,parent) in enumerate(zip(labels,top['parents'])):
        assert parent<i
        p=h[i]
        if parent<0:
            m[:,i]=np.eye(4)
            m[:,i,0,3]=x
            m[:,i,2,3]=z
            m[:,i]=m[:,i]@kine.rotation((0,0,1),yaw,p)
        else:m[:,i]=m[:,parent]
        if k.startswith('spine'):m[:,i]=m[:,i]@kine.rotation((1,0,0),lean/5,p)
        for suffix,hip,knee,sign in [('.L',hl,kl,1),('.R',hr,kr,-1)]:
            if k=='upperleg01'+suffix:
                m[:,i]=m[:,i]@kine.rotation((1,0,0),-hip,p)@kine.rotation((0,1,0),-side*sign,p)
            if k=='lowerleg01'+suffix:m[:,i]=m[:,i]@kine.rotation((1,0,0),knee,p)
    assert np.allclose(m[0],m[300]) and np.allclose(m[0],m[-1])
    return np.ascontiguousarray(m[:,:,:3])
kine.phases={'rest':(0,300),'walk':(300,540),'wide':(600,840),'side':(870,960),'lift':(990,1152),'end':(1200,1260)}
kine.matrices=matrices
kine.track=lambda:tr
shutil.copy(src/'inputs.csv',out)
kine.main(out,out/'inputs.csv')
np.savetxt(out/'trajectory.csv',tr,delimiter=',',header='frame,time_s,hip_L,hip_R,knee_L,knee_R,abduction,x_cm,z_cm,yaw,lean',comments='',fmt='%.15g')
