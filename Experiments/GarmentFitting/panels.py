"""Sample the seam lines in mm. Keep separate indices across every sewn joint."""
import numpy as np


def path(ops):
    start = ops[0][-1]
    curves = []
    for op, *args in ops[1:]:
        if op == 'close':
            break
        if op == 'curve':
            t = np.linspace(0, 1, 201)[:, None]
            a, b, end = map(np.array, args)
            pts = (1-t)**3*start + 3*(1-t)**2*t*a + 3*(1-t)*t*t*b + t**3*end
        else:
            assert op == 'line'
            pts = np.array([start, args[0]])
        start = args[-1]
        curves.append(pts)
    assert np.allclose(start, ops[0][-1])
    return curves


def distance(p):
    return np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]


def sample(p, n):
    d = distance(p)
    return np.stack([np.interp(np.linspace(0, d[-1], n+1), d, x) for x in p.T], axis=1)


def contours(data):
    assert data['unit'] == 'mm' and data['id'] == 'teagan'
    sides = {}
    for name in ('front', 'back'):
        hem, lower, upper, pit, high, shoulder, neck, fold = path(data['parts'][name]['seam'])
        assert np.max(abs(fold[:, 0])) == 0
        sides[name] = dict(hem=hem, side=np.vstack([lower,upper[1:]]),
                           hole=np.vstack([pit,high[1:]]), shoulder=shoulder, neck=neck)
    assert np.allclose(sides['front']['side'],sides['back']['side'])
    wrist, under, *curves, other = path(data['long']['sleeve'])
    assert np.isclose(distance(under)[-1],distance(other)[-1])
    cap = np.vstack(curves)
    lf, lb = (distance(sides[k]['hole'])[-1] for k in ('front','back'))
    # Match arclengths from the two armpit notches. Keep any cap ease explicit.
    d = distance(cap)
    s = d[-1]*lf/(lf+lb)
    i = np.searchsorted(d,s)
    mark = [np.interp(s,d,c) for c in cap.T]
    sides['sleeve'] = dict(wrist=wrist, under=under, front=np.vstack([cap[:i],mark]),
                          back=np.vstack([mark,cap[i:]]), other=other)
    neck = sum(distance(sides[k]['neck'])[-1]*2 for k in ('front','back'))
    return sides, dict(chest=4*upper[-1,0], waist=4*lower[-1,0], hem=4*hem[-1,0],
                       shoulder=distance(shoulder)[-1], side=distance(sides['back']['side'])[-1],
                       armhole_front=lf,armhole_back=lb,cap=d[-1],cap_ease=d[-1]-lf-lb,
                       neck=neck,biceps=2*under[-1,0],wrist=distance(wrist)[-1],
                       length=wrist[0,1]-data['long']['top'],underarm=distance(under)[-1])


def cut(data, step):
    from mathutils.geometry import delaunay_2d_cdt
    from mathutils import Vector
    pieces, measures = contours(data)
    starts, rest, triangles, regions, seams = [], [], [], {}, {}
    def count(p):
        return max(2,round(distance(p)[-1]/step))

    def panel(name, edges, mapping, reverse):
        base = len(rest)
        outline = np.vstack([curve[:-1] for _,curve in edges])
        n = len(outline)
        indices = {}
        j = 0
        for key, curve in edges:
            indices[key] = base + np.arange(j,j+len(curve)) % n
            j += len(curve)-1
            assert np.allclose(curve[-1],outline[j % n])
        # Fill scan lines of the polygon, keeping the seam samples unchanged.
        a,b = outline,np.roll(outline,-1,axis=0)
        interior = []
        for row,y in enumerate(np.arange(a[:,1].min()+step*.8,a[:,1].max(),step*.87)):
            hit = (a[:,1]>y) != (b[:,1]>y)
            u,v = a[hit],b[hit]
            xs = np.sort(u[:,0]+(v[:,0]-u[:,0])*(y-u[:,1])/(v[:,1]-u[:,1]))
            for l,r in xs.reshape(-1,2):
                for x in np.arange(step*(row%2)*.5+step*np.floor(l/step), r, step):
                    if x>l and ((a-[x,y])**2).sum(1).min() > (.65*step)**2:
                        interior.append([x,y])
        pts = np.vstack([outline,interior])
        poly = list(range(n))
        vs,_,faces,ids,_,_ = delaunay_2d_cdt(list(map(Vector,pts)),[],[poly],1,1e-5)
        assert len(vs)==len(pts) and all(len(k)==1 for k in ids)
        tri = np.array(ids).ravel()[np.array(faces)]
        assert len(tri)==2*len(pts)-2-n
        if reverse:
            tri=tri[:,::-1]
        triangles.extend(tri+base)
        rest.extend(pts)
        starts.extend(mapping(pts))
        regions[name]=(base,len(rest))
        return indices

    def sew(name, a, b):
        assert len(a)==len(b)
        seams[name]=np.column_stack([a,b])

    # Initial placement only. It neither changes the cut nor constrains simulation.
    def torso(pts,k,front):
        x,y=pts.T
        contour=np.vstack([k['hole'][::-1],k['side'][::-1]])
        width=np.interp(y,*contour.T[::-1])
        f=np.minimum(1,abs(x)/width)
        z=633-y
        t=np.clip((y-30)/(k['hole'][0,1]-30),0,1)
        half=np.interp(z,[0,160,260,400,590],[220,190,164,170,201])
        center=np.interp(z,[0,250,400,590],[-22,-54,-43,-30])
        depth=np.interp(z,[0,210,400,540,600],[138,125,166,135,106] if front else [170,131,130,132,117])
        shoulder_y=np.interp(abs(x),k['shoulder'][::-1,0],k['shoulder'][::-1,1])
        edge=np.sin(np.pi*t)*.78
        depth_factor=np.cos(f*1.52)*(1-edge)+edge
        dy=depth*depth_factor*np.clip((y-shoulder_y)/44,0,1)**.55+1
        return np.column_stack([np.sign(x)*half*(np.sin(f*1.52)*t+f*(1-t)),
                                center+(-1 if front else 1)*dy,z])

    halves={}
    for name in ('front','back'):
        k=pieces[name]
        right=[(key+'+',sample(p,count(p))) for key,p in k.items()]
        left=[(key[:-1]+'-',p[::-1]*[-1,1]) for key,p in reversed(right)]
        halves[name]=panel(name,right+left,lambda a:torso(a,k,name=='front'),name=='front')
    k=pieces['sleeve']
    for sign,label in [(1,'+'),(-1,'-')]:
        def idx(part,key):
            ids=halves[part][key+label]
            return ids if sign==1 else ids[::-1]
        for key in ('side','shoulder'):
            sew(key+label,idx('front',key),idx('back',key))
        edges=[]
        for key,p in k.items():
            n=len(idx(key,'hole'))-1 if key in halves else count(p)
            edges.append((key,sample(p,n)))
        cap=np.vstack([edges[2][1][:-1],edges[3][1]])
        target=np.array(starts)[np.r_[idx('front','hole')[:-1],idx('back','hole')[::-1]]]
        assert np.all(np.diff(cap[:,0])<0)
        def sleeve(pts):
            x,y=pts.T
            h=np.interp(x,cap[::-1,0],cap[::-1,1])
            top=np.column_stack([np.interp(x,cap[::-1,0],c) for c in target[::-1].T])
            top[:,0]+=sign*2
            span=np.interp(y,*k['under'][::-1].T[::-1])
            angle=np.pi*.98*x/span
            axis=np.array([[256,-45,418],[341,-50,326],[398,-119,265],[460,-194,201],[466,-260,142],[461,-335,118]])
            d=distance(axis)
            axial=y*(d[3]-18)/k["wrist"][0,1]
            center=np.column_stack([np.interp(axial,d,c) for c in axis.T])
            radius=np.interp(axial,d,[60,52,54,44,87,99])
            radial=np.array([.73,0,.69])
            front=np.array([.0,-1.,0.])
            fore=np.clip((axial-80)/85,0,1)
            normal=front+fore[:,None]*np.array([-.43,.24,.47])
            pos=center+radius[:,None]*(np.cos(angle)[:,None]*radial+np.sin(angle)[:,None]*normal)
            pos[:,0]*=sign
            factor=np.clip((y-h)/(30-h),0,1)[:,None]
            return top*(1-factor)+pos*factor
        arm=panel('sleeve'+label,edges,sleeve,sign==-1)
        sew('under'+label,arm['under'],arm['other'][::-1])
        sew('front'+label,idx('front','hole'),arm['front'])
        sew('back'+label,idx('back','hole'),arm['back'][::-1])
    return np.array(rest),np.array(starts),np.array(triangles),seams,regions,measures
