"""Draft six flat panels and stitch corresponding edges on Anny. Units are cm."""
import json,sys
from pathlib import Path
import numpy as np

out=Path(sys.argv[1])
scale=float(sys.argv[2])/100
if not .8<=scale<=1.2: raise ValueError('Expected 80 to 120 percent width')
pattern=json.loads((out/'pattern.json').read_text())
assert pattern['units']=='cm'
bodice,sleeve=pattern['torso'],pattern['sleeve']
with (out/'whole.bin').open('rb') as f:
    n,m=np.fromfile(f,'<i4',2)
    body=np.fromfile(f,'<f4',4*n).reshape(n,4)
with (out/'rig.bin').open('rb') as f:
    header=f.read(12+8*n*9)
    redraft='--redraft' in sys.argv
    # In a prepared cut the 640 dummy particles have already been
    # replaced by the stitched shirt. Preserve the existing skin weights.
    f.seek((len(np.load(out/'shirt.npz')['rest']) if redraft else 640)*24,1)
    motion=f.read()
assert len(motion)==721*104*64
# Reuse only the initial placement of the left sleeve. Its old rest shape,
# waistband, leg band and corrective morph do not enter this simulation.
tube=np.load(out/'arm-placement.npy')
top=np.load(Path((out/'input.txt').read_text().strip())/'topology.npz')
inds=top['indices'][np.load(out/'rig.npz')['keep']]
if not redraft:
    arm=np.isin(inds,[i for i,b in enumerate(top['labels']) if b.startswith(('lowerarm','upperarm'))])
    # The previous sleeve mask fixed all skin above the arms. Include both
    # shoulder caps and the base of the neck in the contact surface.
    body[(body[:,2]>=34)&(body[:,2]<44)&(abs(body[:,1])<23),3]=1
    body[(top['weights'][np.load(out/'rig.npz')['keep']]*arm).sum(1)>.25,3]=1
    # Bound skin travel under tension, with closer support near the neck.
    body[:,3]*=np.interp(body[:,2],[0,12,29,36],[.5,.3,.3,.16])
    with (out/'whole.bin').open('r+b') as f:
        f.seek(8)
        body.tofile(f)

# Each panel has its own planar coordinates and a separate 3D dressing guide.
# The two layers share a common coordinate system for paired seam vertices.
panels={}
C=32
neck=7
cols=np.linspace(-1,1,C+1)
base_rows=24
cap=9
def interp(x,points):
    return np.interp(x,*zip(*points))
def power(x,p=.79):
    return np.sign(x)*abs(x)**p
for layer,sign in [('front',1),('back',-1)]:
    uv=[]
    xyz=[]
    for z in np.linspace(-8,18,base_rows+1):
        half=scale*np.interp(z,bodice['levels'],bodice['quarter_width'])
        uv.append(np.column_stack((cols*half,np.full_like(cols,z))))
        # A broad envelope clears the bust and the lower rib cage.
        side=interp(z,[(-8,18.6),(0,15.5),(10,15.3),(18,17.2)])
        depth=interp(z,[(-8,12.9),(0,10.7),(10,10.2),(15,11.7),(18,14.2)])
        offset=interp(z,[(-8,-1.9),(0,0),(18,0)])
        depth+=2.8
        side+=np.interp(z,[0,11,18],[2.8,1.4,.15])
        phase=cols*np.pi/2
        xyz.append(np.column_stack((offset+sign*depth*power(np.cos(phase)),side*power(np.sin(phase)),np.full_like(cols,z))))
    a=abs(cols)
    neck_edge=neck/16
    shoulder=np.maximum(0,(a-neck_edge)/(1-neck_edge))
    cup=np.cos(np.pi*.5*np.minimum(1,a/neck_edge))
    width,height=bodice['shoulder_tip']
    h=bodice['neck_top']
    drop=bodice[layer+'_drop']
    top_z=h+(height-h)*shoulder-drop*cup
    tip=np.interp(cols,[-1,-neck_edge,0,neck_edge,1],[-width,-bodice['neck_half_width'],0,bodice['neck_half_width'],width])
    inside=a<neck_edge
    tip[inside]=.48*tip[inside]+.52*bodice['neck_half_width']*np.sin(np.pi*.5*cols[inside]/neck_edge)
    top2=np.column_stack((scale*tip,top_z))
    # Shoulder joins meet above the arm. The open neckline goes around the neck.
    top3=np.column_stack((-3.6+sign*8.7*cup,tip,top_z+6.3))
    for j in range(1,17):
        t=j/16
        u=(1-t)*uv[base_rows]+t*top2
        u[:,0]-=scale*cols**5*bodice['armhole_inset']*np.sin(np.pi*t)
        uv.append(u)
        v=(1-t)*xyz[base_rows]+t*top3
        v[:,0]+=sign*np.sin(np.pi*t)*(10.8*a**2+4*(1-a)**2)
        v[:,2]+=np.sin(np.pi*t)*1.0
        if sign>0: v[:,0]+=2.5*np.sin(np.pi*t)*np.sin(np.pi*a)**1.5
        if sign<0: v[:,0]-=4.7*np.sin(np.pi*t)**.7*np.sin(np.pi*a)**1.5
        xyz.append(v)
    # Diffuse the neckline curvature into the interior of the panel, keeping
    # every stitch and every opening on its exact boundary.
    uv=np.array(uv)
    raw=uv.copy()
    for _ in range(40):
        uv[base_rows+1:-1,1:-1]=.25*(uv[base_rows:-2,1:-1]+uv[base_rows+2:,1:-1]+
                                      uv[base_rows+1:-1,:-2]+uv[base_rows+1:-1,2:])
    uv=.6*raw+.4*uv
    panels[layer]=(uv,np.array(xyz))
    # The two panels meet at the underarm and at the outside of each sleeve.
    for side,mirror,index in [('L',1,-1),('R',-1,0)]:
        start2,start3=np.array(uv[base_rows:])[:,index],np.array(xyz[base_rows:])[:,index]
        s=np.arange(-13,20)
        angle=np.deg2rad(sleeve['slope_degrees'])
        along=np.array([np.cos(angle),-np.sin(angle)])
        across=np.array([-along[1],along[0]])
        sizes=scale*np.interp(s,sleeve['stations'],sleeve['half_circumference'])
        # Optional change to the distal panel length, in centimetres.
        # Keep the sleeve cap and both girths unchanged.
        trim=float(sleeve.get('shorten_cm',0))
        assert 0<=trim<=6
        mid=np.array(sleeve['centre'])+[(scale-1)*20,0]+np.outer(s+13-trim*np.maximum(0,s)/19,along)
        flat=mid[:,None,:]+sizes[:,None,None]*np.linspace(-.5,.5,17)[None,:,None]*across
        flat[:,:,0]*=mirror
        placed=tube[:,(8-sign*np.arange(17))%32]*[1,mirror,1]
        t=np.arange(cap)[:,None,None]/cap
        blend2=(1-t)*start2+t*flat[0]
        blend3=(1-t)*start3+t*placed[0]
        bulge=np.sin(np.pi*t)*np.linspace(0,1,17)[None,:,None]
        blend3+=bulge*np.array([0,1.8*mirror,2.2])
        blend3[:,:,0]+=sign*2.3*np.sin(np.pi*t[:,:,0])*np.sin(np.linspace(0,np.pi,17))
        panels[side+'_'+layer]=(np.vstack((blend2,flat)),np.vstack((blend3,placed)))

# Explicit seam matching uses ordered edge samples, never proximity welding.
ids={}
parent=[]
for key,(uv,xyz) in panels.items():
    ids[key]=np.arange(len(parent),len(parent)+uv.size//2).reshape(uv.shape[:2])
    parent.extend(ids[key].ravel())
flat=np.concatenate([p.reshape(-1,2) for p,_ in panels.values()])
placed=np.concatenate([p.reshape(-1,3) for _,p in panels.values()])
seams={}
def root(i):
    while parent[i]!=i: i=parent[i]
    return i
def stitch(name,a,b):
    assert a.shape==b.shape
    np.testing.assert_allclose(flat[a],flat[b],atol=1e-6,err_msg=name)
    np.testing.assert_allclose(placed[a],placed[b],atol=1e-6,err_msg=name)
    for i,j in zip(a,b): parent[root(j)]=root(i)
    seams[name]=np.column_stack((a,b)).tolist()
for side,k,shoulder in [('L',-1,slice(16+neck,None)),('R',0,slice(0,17-neck))]:
    stitch(side+'_side',ids['front'][:base_rows+1,k],ids['back'][:base_rows+1,k])
    stitch(side+'_shoulder',ids['front'][-1,shoulder],ids['back'][-1,shoulder])
    for layer in ['front','back']:
        stitch(side+'_'+layer+'_armhole',ids[layer][base_rows:,k],ids[side+'_'+layer][0])
    for edge,index in [('under',0),('outer',-1)]:
        stitch(side+'_'+edge,ids[side+'_front'][:,index],ids[side+'_back'][:,index])
unique,weld=np.unique([root(i) for i in range(len(parent))],return_inverse=True)
start,rest=placed[unique],flat[unique]
# Chaos derives bending angles and axial barycentrics from its reference
# mesh. Use one neutral tubular former for all wearers, independently of
# the per-person sleeve start positions measured above.
former=start.copy()
u=np.array([.05,.68,-.73])
v=np.array([.65,.52,-.55])
u,v=u/np.linalg.norm(u),v/np.linalg.norm(v)
axis=np.cross(u,v)
axis/=np.linalg.norm(axis)
line=np.array([-.5,34,11.4])+np.outer(np.minimum(s,0),u)+np.outer(np.maximum(s,0),v)
blend=np.clip((s+9)/18,0,1)
blend=blend*blend*(3-2*blend)
normal=np.cross(axis,u+np.outer(blend,v-u))
normal/=np.linalg.norm(normal,axis=1)[:,None]
for key in ids:
    if '_' not in key: continue
    grid=weld[ids[key]]
    phase=np.linspace(0,np.pi,17)
    sign=1 if key.endswith('front') else -1
    radial=np.outer(np.cos(phase),axis)+sign*np.sin(phase)[None,:,None]*normal[:,None,:]
    shell=line[:,None,:]+radial*(sizes/scale/np.pi+.7)[:,None,None]
    shell[:,:,1]*=1 if key.startswith('L') else -1
    displacement=shell-start[grid[cap:]]
    former[grid[cap:]]=shell
    former[grid[:cap]]=start[grid[:cap]]+t*displacement[0]
former.astype('<f4').tofile(out/'former.bin')
tri=[]
part=[]
material=[]
for number,(key,grid) in enumerate(ids.items()):
    bod=key in ('front','back')
    reverse=(key.endswith('back')) ^ key.startswith('L_')
    for j in range(grid.shape[0]-1):
        for i in range(grid.shape[1]-1):
            a,b=grid[j,i:i+2]
            c,d=grid[j+1,i:i+2]
            faces=[[a,b,d],[a,d,c]] if (i+j)%2 else [[a,b,c],[b,d,c]]
            if reverse: faces=[face[::-1] for face in faces]
            tri.extend(faces)
            part.extend([number]*2)
            hem=j if bod else grid.shape[0]-2-j
            if bod and 16-neck<=i<16+neck: hem=min(hem,grid.shape[0]-2-j)
            material.extend([1 if hem==0 else 2 if hem==1 else 0]*2)
tri=np.array(tri)
faces=weld[tri]
e1,e2=(rest[faces[:,1:]]-rest[faces[:,0,None]]).transpose(1,0,2)
area=(e1[:,0]*e2[:,1]-e1[:,1]*e2[:,0])*.5
for j,key in enumerate(panels):
    a=area[np.array(part)==j]
    print(key,'area cm²',round(abs(a).sum(),1),'triangle min/max',round(a.min(),3),round(a.max(),3))
    assert np.all(a>0) or np.all(a<0),key
edges=np.stack((faces.ravel(),np.roll(faces,-1,axis=1).ravel()),1)
assert len(np.unique(edges,axis=0))==len(edges)
edge,count=np.unique(np.sort(edges,axis=1),axis=0,return_counts=True)
assert count.max()==2 and len(rest)-len(edge)+len(faces)==-2
rim=edge[count==1]
assert np.all(np.unique(rim,return_counts=True)[1]==2)
assert len(rim)==2*C+4*neck+64
focus=np.array([[weld[ids[key][row,col]] for key in pair] for pair,row,col in [
    (['front','back'],base_rows,16),(['L_front','L_back'],cap+13,8),(['front','back'],7,16)]])
rest.astype('<f4').tofile(out/'rest2d.bin')
# Only the dressed start uses the skeleton. The sewing map and the flat
# dimensions stay identical across all wearers.
supports=[]
heads=np.load(out/'rig.npz')['heads']
labels=top['labels'].tolist()
for spec in pattern.get('placement',[]):
    seam=np.array(seams[spec['seam']])[:,0]
    centre=(len(seam)-1)//2
    if spec['seam'].startswith('R_'): seam=seam[::-1]
    a,b=[heads[labels.index(joint)] for joint in spec['between']]
    t=spec['position']
    assert 0<=t<=1
    point=a*(1-t)+b*t
    for k in [centre-1,centre,centre+1]:
        offset=flat[seam[k],0]-flat[seam[centre],0]
        supports.append([weld[seam[k]],point[0],point[1]+offset,point[2]])
np.savez(out/'shirt.npz',supports=np.array(supports).reshape(-1,4),flat=flat,placed=placed,tri=tri,part=part,pieces=list(panels),
         weld=weld,start=start,rest=rest,faces=faces,material=material,focus=focus,**ids)
(out/'seams.json').write_text(json.dumps(seams,indent=1))
with (out/'shirt.bin').open('wb') as f:
    np.array([0x53485431,len(start),len(faces)],'<i4').tofile(f)
    focus.astype('<i4').tofile(f)
    np.column_stack((faces,material)).astype('<i4').tofile(f)
with (out/'rig.bin').open('wb') as f:
    f.write(header)
    np.column_stack((start,rest,np.zeros(len(rest)))).astype('<f4').tofile(f)
    f.write(motion)
print('shirt points',len(start),'triangles',len(faces),'seams',len(seams),'boundary',len(rim))
