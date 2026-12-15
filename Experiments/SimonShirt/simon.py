"""Simon 34 sewing adapter. All construction lengths are in mm."""
from pathlib import Path
import json
import numpy as np
from panels import path,sample,distance
from mathutils import Vector
from mathutils.geometry import delaunay_2d_cdt

def join(*parts):
    for a,b in zip(parts,parts[1:]):assert np.allclose(a[-1],b[0]),(a[-1],b[0])
    return np.vstack([parts[0],*[p[1:] for p in parts[1:]]])
def ids(*arr):return np.concatenate([arr[0],*[a[1:] for a in arr[1:]]])
def at(d,p,q):return np.array([np.interp(q,d,x) for x in p.T]).T

def cut(data,step):
    assert data['id']=='simon' and data['size']==34
    cfg=json.loads(Path(__file__).with_name('job.json').read_text())
    marks=cfg['marks']
    def curves(name):
        ops=list(data['parts'][name]['seam'])
        if len(ops[-1])==1:ops.pop()
        if not np.allclose(ops[-1][-1],ops[0][-1]):ops.append(['line',ops[0][-1]])
        return path(ops)
    starts,rest,triangles,regions,seams=[],[],[],{},{}
    def count(p):return max(2,round(distance(p)[-1]/step))
    def sew(name,a,b):
        assert len(a)==len(b),name
        seams[name]=np.column_stack([a,b])
    def panel(name,edges,mapping,reverse=False,darts=False):
        # Stage-one sampling and constrained Delaunay, with two additional internal dart contours.
        base=len(rest)
        outline=np.vstack([p[:-1] for _,p in edges])
        n=len(outline)
        indices={}
        j=0
        for key,p in edges:
            indices[key]=base+np.arange(j,j+len(p))%n
            j+=len(p)-1
            assert np.allclose(p[-1],outline[j%n]),(name,key,p[-1],outline[j%n])
        holes=[]
        if darts:
            paths=path(marks['back']['dart'])
            a,b=join(*paths[:2]),join(*paths[2:])[::-1]
            num=count(a)
            left,right=sample(a,num),sample(b,num)
            for sign,label in [(1,'+'),(-1,'-')]:
                ring=np.vstack([left[:-1],right[:0:-1]])*[sign,1]
                h=np.arange(len(ring))+len(outline)
                holes.append(h)
                sew('dart'+label,base+h[1:num],base+h[:num:-1])
                outline=np.vstack([outline,ring])
        a,b=outline[:n],np.roll(outline[:n],-1,axis=0)
        interior=[]
        for row,y in enumerate(np.arange(a[:,1].min()+step*.8,a[:,1].max(),step*.87)):
            hit=(a[:,1]>y)!=(b[:,1]>y)
            u,v=a[hit],b[hit]
            xs=np.sort(u[:,0]+(v[:,0]-u[:,0])*(y-u[:,1])/(v[:,1]-u[:,1]))
            for l,r in xs.reshape(-1,2):
                for x in np.arange(step*(row%2)*.5+step*np.floor(l/step),r,step):
                    if x>l and ((outline-[x,y])**2).sum(1).min()>(.65*step)**2:
                        if darts and left[0,1]<=y<=left[-1,1] and abs(abs(x)-left[0,0])<12:continue
                        interior.append([x,y])
        pts=np.vstack([outline,np.array(interior).reshape(-1,2)])
        extra=[(int(a),int(b)) for h in holes for a,b in zip(h,np.roll(h,1))]
        vs,_,faces,orig,_,_=delaunay_2d_cdt(list(map(Vector,pts)),extra,[list(range(n))],1,1e-5)
        assert len(vs)==len(pts) and all(len(k)==1 for k in orig),name
        tri=np.array(orig).ravel()[np.array(faces)]
        for h in holes:tri=tri[~np.isin(tri,h).all(1)]
        assert len(tri)==2*len(pts)-2-len(outline)+2*len(holes),name
        if reverse:tri=tri[:,::-1]
        triangles.extend(tri+base)
        rest.extend(pts)
        starts.extend(mapping(pts))
        regions[name]=(base,len(rest))
        return indices

    f,b,y=curves('frontLeft'),curves('back'),curves('yoke')
    side=join(*f[1:4])
    front=join(*f[4:7])
    back=join(*b[4:7])
    shoulder=f[7]
    assert np.allclose(side,join(*b[1:4]))
    def torso(p,face):
        x,h=p.T
        contour=join(side,front if face else join(back,y[1]))[::-1]
        ratio=np.minimum(1,abs(x)/np.interp(h,contour[:,1],contour[:,0]))
        z=633-h
        t=np.clip((h-30)/(front[0,1]-30),0,1)
        half=np.interp(z,[-50,160,260,400,590],[226,207,181,192,212])
        center=np.interp(z,[0,250,400,590],[-22,-54,-43,-30])
        depth=np.interp(z,[0,210,400,540,600],[151,145,180,145,112] if face else [183,151,148,146,126])
        level=np.interp(abs(x),*shoulder[::-1].T)
        edge=np.sin(np.pi*t)*.78
        dy=depth*(np.cos(ratio*1.52)*(1-edge)+edge)*np.clip((h-level)/44,0,1)**.55+1
        return np.c_[np.sign(x)*half*(np.sin(ratio*1.52)*t+ratio*(1-t)),center+(-1 if face else 1)*dy,z]
    def pair_edges(positive):
        return positive+[(k[:-1]+'-',p[::-1]*[-1,1]) for k,p in reversed(positive)]
    def sam(edges):return [(k,sample(p,count(p))) for k,p in edges]
    halves={}
    for sign,label,name in [(1,'+','frontLeft'),(-1,'-','frontRight')]:
        h=curves(name)
        contour=sam([('hem',h[0]),('side',join(*h[1:4])),('hole',join(*h[4:7])),('shoulder',h[7]),('neck',h[8])])
        # Fold both plackets to the centre-front stitching line. Preserve all snap ordinates.
        buttons=[marks[name][k][1] for k in ['extra',*[f'button{i}' for i in range(1,8)]]]
        levels=[h[8][-1,1],*buttons,h[0][0,1]]
        samples=[np.linspace(l,r,max(1,round((r-l)/step))+1)[:-1] for l,r in zip(levels,levels[1:])]
        center=np.r_[np.concatenate(samples),levels[-1]]
        def place(p):
            q=torso(p,True)
            q[:,0]+=sign*1.5*np.clip(1-abs(p[:,0])/60,0,1)
            return q
        part=panel(name,contour+[('center',np.c_[center*0,center])],place,True)
        part['buttons']=part['center'][np.cumsum(list(map(len,samples)))[:-1]]
        halves[label]=part
    active={'closed':0,'relaxed':3,'open':8}[cfg['style']]
    if active<8:sew('buttons+',halves['+']['buttons'][active:],halves['-']['buttons'][active:])
    backids=panel('back',pair_edges(sam([('hem+',b[0]),('side+',side),('hole+',back),('top+',b[7])])),lambda p:torso(p,False),darts=True)
    yoke=panel('yoke',pair_edges(sam([('base+',y[0]),('hole+',y[1]),('shoulder+',y[2]),('neck+',y[3])])),lambda p:torso(p,False)+[0,0,1.5])
    for label in ['+','-']:
        def get(part,key):
            v=part[key+label]
            return v if label=='+' else v[::-1]
        sew('yoke'+label,get(backids,'top'),get(yoke,'base')[::-1])
        if label=='-':seams['yoke-']=seams['yoke-'][:-1]  # shared centre-back pair
        sew('side'+label,halves[label]['side'],get(backids,'side'))
        sew('shoulder'+label,halves[label]['shoulder'],get(yoke,'shoulder'))
    # Neck from the negative front to centre back and down the positive front.
    neck=ids(halves['-']['neck'][::-1],yoke['neck-'][::-1],yoke['neck+'][::-1],halves['+']['neck'])
    nk=np.array(starts)[neck]
    st=curves('collarStand')
    # Remove the projecting end tabs in the one-layer solver.
    bottom=join(*st[10:12],*st[:2])
    high=join(*st[4:8])
    lo=sample(bottom,len(neck)-1)
    hi=sample(high,len(neck)-1)
    def interp(p,base=lo):return at(base[:,0],nk,p[:,0])
    def stand(p):
        foot=interp(p)
        a=np.interp(p[:,0],*lo.T)
        b=np.interp(p[:,0],*hi[::-1].T)
        return foot+np.c_[p[:,0]*0,p[:,0]*0,2+27*(a-p[:,1])/(a-b)]
    def ends(a,b):return np.linspace(a,b,3)
    standids=panel('stand',[('base',lo),('a',ends(lo[-1],hi[0])),('upper',hi),('b',ends(hi[-1],lo[0]))],stand)
    sew('stand+',neck,standids['base'])
    col=curves('collar')
    roll=sample(join(col[7],col[0]),len(neck)-1)
    outside=sample(join(*col[2:6]),len(neck)-1)
    def collar(p):
        foot=interp(p,roll)
        depth=np.interp(p[:,0],*roll.T)-p[:,1]
        out=foot[:,:2]-[0,-30]
        out/=np.linalg.norm(out,axis=1)[:,None]
        return foot+np.c_[out*(2+depth[:,None]*.88),30-depth*.45]
    cid=panel('collar',[('roll',roll),('end',sample(col[1],3)),('outer',outside),('other',sample(col[6],3))],collar)
    sew('collar+',standids['upper'][::-1],cid['roll'])
    s=curves('sleeve')
    cap=join(*s[1:6])
    lf,lb=distance(front)[-1],distance(join(back,y[1]))[-1]
    cut_at=distance(cap)[-1]*lf/(lf+lb)
    cuff=curves('cuff')
    circumference=distance(cuff[1])[-1]-data['measurements']['wrist']*data['options']['cuffOverlap']
    for sign,label in [(1,'+'),(-1,'-')]:
        fore=halves[label]['hole']
        aft=ids(backids['hole'+label][::sign],yoke['hole'+label][::sign])
        d=np.r_[np.linspace(0,cut_at,len(fore))[:-1],np.linspace(cut_at,distance(cap)[-1],len(aft))]
        arc=at(distance(cap),cap,d)
        bridge=np.array(starts)[ids(fore,aft[::-1])]
        assert (np.diff(arc[:,0])<0).all()
        full=s[0][0,1]+59
        def sleeve(p):
            x,h=p.T
            top=at(arc[::-1,0],bridge[::-1],x)
            top[:,0]+=sign*2
            height=np.interp(x,*arc[::-1].T)
            angle=np.pi*.98*x/np.interp(h,*s[0][::-1,::-1].T)
            axis=np.array([[256,-45,418],[341,-50,326],[398,-119,265],[460,-194,201],[466,-260,142]])
            coords=distance(axis)
            t=h*(coords[3]-12)/full
            center=at(coords,axis,t)
            radius=np.interp(t,coords,[64,57,54,45,87])
            normal=[0.,-1.,0.]+np.clip((t-80)/85,0,1)[:,None]*[-.43,.24,.47]
            pos=center+radius[:,None]*(np.cos(angle)[:,None]*[.73,0,.69]+np.sin(angle)[:,None]*normal)
            pos[:,0]*=sign
            alpha=np.clip((h-height)/(30-height),0,1)[:,None]
            return top*(1-alpha)+pos*alpha
        rim=sample(join(*s[7:]),round(distance(join(*s[7:]))[-1]/step))
        sl=panel('sleeve'+label,[('under',sample(s[0],count(s[0]))),('arc',arc),('other',sample(s[6],count(s[0]))),('rim',rim)],sleeve,sign==-1)
        sew('under'+label,sl['under'],sl['other'][::-1])
        sew('front'+label,fore,sl['arc'][:len(fore)])
        sew('back'+label,aft[::-1],sl['arc'][len(fore)-1:])
        # Gather to the finished cuff length. The hidden overlap does not add circumference.
        x0=circumference/2
        w=np.linspace(-x0,x0,len(rim))
        h=cuff[1][0,1]
        def band(p):
            t=(p[:,0]+x0)/(2*x0)
            q=at(np.linspace(0,1,len(rim)),rim,t)
            q[:,1]+=p[:,1]+2
            return sleeve(q)
        edge=np.c_[w,0*w]
        hand=edge[::-1]+[0,h]
        trim=panel('cuff'+label,[('base',edge),('side',np.linspace(edge[-1],hand[0],4)),('hand',hand),('end',np.linspace(hand[-1],edge[0],4))],band,sign==-1)
        sew('cuff'+label,sl['rim'],trim['base'])
        sew('band'+label,trim['side'],trim['end'][::-1])
    dims=dict(buttons=8-active,placket_mm=levels[-1]-levels[0],cuff_mm=circumference,chest_mm=4*f[3][-1,0],
              armhole_mm=lf+lb,cap_mm=distance(cap)[-1],neck_mm=2*(distance(f[8])[-1]+distance(y[3])[-1]),
              center=[halves[l]['center'].tolist() for l in ['+','-']],snap=[halves[l]['buttons'].tolist() for l in ['+','-']])
    return np.array(rest),np.array(starts),np.array(triangles),seams,regions,dims
