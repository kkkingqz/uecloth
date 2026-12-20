"""Warp kernels for the display surface only. Positions and distances in mm."""
import warp as wp

wp.set_module_options({"enable_backward": False})


@wp.func
def fade(t: float):
    z=wp.clamp(t,0.,1.)
    return z*z*(3.-2.*z)


@wp.kernel
def average(x: wp.array[wp.vec3], start: wp.array[int], idx: wp.array[int],
            weights: wp.array[float], rate: wp.array[float], dst: wp.array[wp.vec3]):
    i=wp.tid()
    p=wp.vec3(0.)
    for j in range(start[i],start[i+1]):
        p+=x[idx[j]]*weights[j]
    dst[i]=x[i]+rate[i]*(p-x[i])


@wp.kernel
def bridge(raw: wp.array[wp.vec3], fair: wp.array[wp.vec3], rings: wp.array[int],
           w: wp.array2d[float], upper: int, t: wp.array[float], front: wp.array[float],
           target: wp.array[wp.vec3]):
    i=wp.tid()
    a=wp.vec3(0.)
    b=wp.vec3(0.)
    for j in range(upper):
        a+=raw[rings[j]]*w[j,i]
    for j in range(upper,w.shape[0]):
        b+=raw[rings[j]]*w[j,i]
    blend=front[i]*fade((390.-wp.length(a-b))/130.)
    target[i]=wp.lerp(fair[i],wp.lerp(a,b,t[i]),blend)


@wp.func
def skin_plane(mesh: wp.uint64, p: wp.vec3, radius: float):
    q=wp.mesh_query_point_no_sign(mesh,p,radius)
    if q.result:
        hit=wp.mesh_eval_position(mesh,q.face,q.u,q.v)
        n=wp.mesh_eval_face_normal(mesh,q.face)
        d=p-hit
        if wp.length_sq(d)>1.e-10:
            n=wp.normalize(d)*wp.where(wp.dot(n,d)<0.,-1.,1.)
        return wp.vec4(n[0],n[1],n[2],wp.dot(n,hit))
    return wp.vec4(0.,0.,0.,0.)


@wp.func
def clearance(p: wp.vec3, plane: wp.vec4, gap: float):
    n=wp.vec3(plane[0],plane[1],plane[2])
    return n*wp.max(0.,gap+plane[3]-wp.dot(n,p))


@wp.kernel
def normals(mesh: wp.uint64, x: wp.array[wp.vec3], planes: wp.array[wp.vec4], radius: float):
    i=wp.tid()
    planes[i]=skin_plane(mesh,x[i],radius)


@wp.kernel
def outside(x: wp.array[wp.vec3], planes: wp.array[wp.vec4], gap: float):
    i=wp.tid()
    x[i]+=clearance(x[i],planes[i],gap)


@wp.kernel
def limits(x: wp.array[wp.vec3], faces: wp.array[wp.vec3i], order: wp.array[int],
           basis: wp.array2d[wp.vec3], start: int, reverse: int, cap: float):
    # V04 geometric limit in four material directions, disjoint faces per launch.
    i=order[start+wp.tid()]
    f=faces[i]
    a=x[f[0]]
    b=x[f[1]]
    c=x[f[2]]
    for j in range(4):
        u=basis[i,wp.where(reverse==1,3-j,j)]
        d=(b-a)*u[1]+(c-a)*u[2]
        size=wp.length_sq(d)
        if size>cap*cap:
            delta=d*((cap/wp.sqrt(size)-1.)/wp.length_sq(u))
            a+=delta*u[0]
            b+=delta*u[1]
            c+=delta*u[2]
    x[f[0]]=a
    x[f[1]]=b
    x[f[2]]=c


@wp.kernel
def waist(x: wp.array[wp.vec3], guide: wp.array[wp.vec3], t: wp.array[float]):
    i=wp.tid()
    x[i]=wp.lerp(x[i],guide[i],fade(1.-t[i]/.29))


@wp.kernel
def face_lift(mesh: wp.uint64, x: wp.array[wp.vec3], faces: wp.array[wp.vec3i],
              gap: float, midpoints: int, lift: wp.array[wp.vec3]):
    i=wp.tid()
    f=faces[i]
    a=x[f[0]]
    b=x[f[1]]
    c=x[f[2]]
    p=(a+b+c)/3.
    push=clearance(p,skin_plane(mesh,p,12.),gap)
    if midpoints==1:
        for j in range(3):
            q=(x[f[j]]+x[f[(j+1)%3]])*.5
            d=clearance(q,skin_plane(mesh,q,10.),gap)
            if wp.length_sq(d)>wp.length_sq(push):
                push=d
    lift[i]=push


@wp.kernel
def gather(mesh: wp.uint64, x: wp.array[wp.vec3], start: wp.array[int], idx: wp.array[int],
           lift: wp.array[wp.vec3], gap: float, result: wp.array[wp.vec3]):
    i=wp.tid()
    p=x[i]
    push=clearance(p,skin_plane(mesh,p,20.),gap)
    for j in range(start[i],start[i+1]):
        d=lift[idx[j]]
        if wp.length_sq(d)>wp.length_sq(push):
            push=d
    result[i]=p+push


@wp.kernel
def detail(x: wp.array[wp.vec3], high: wp.array[wp.vec3], low: wp.array[wp.vec3],
           faces: wp.array[wp.vec3i], start: wp.array[int], idx: wp.array[int],
           t: wp.array[float], intensity: float, out: wp.array[wp.vec3]):
    # Carry only the normal component of the actual Chaos folds.
    i=wp.tid()
    n=wp.vec3(0.)
    lengths=float(0.)
    for j in range(start[i],start[i+1]):
        f=faces[idx[j]]
        v=wp.cross(x[f[1]]-x[f[0]],x[f[2]]-x[f[0]])
        lengths+=wp.length(v)
        n+=v
    axis=wp.normalize(n)
    aligned=fade((wp.length(n)/wp.max(lengths,1.e-6)-.60)/.36)
    strength=aligned*fade((t[i]-.21)/.17)*fade((1.-t[i])/.085)
    h=wp.dot(axis,high[i]-low[i])
    out[i]=x[i]+axis*(strength*intensity*wp.clamp(h,-3.,6.))


@wp.kernel
def surface_normal(x: wp.array[wp.vec3], faces: wp.array[wp.vec3i], start: wp.array[int],
                   idx: wp.array[int], result: wp.array[wp.vec3]):
    i=wp.tid()
    n=wp.vec3(0.)
    a=float(0.)
    for j in range(start[i],start[i+1]):
        f=faces[idx[j]]
        v=wp.cross(x[f[1]]-x[f[0]],x[f[2]]-x[f[0]])
        a+=wp.length(v)
        n+=v
    result[i]=n/wp.max(a,1.e-6)


@wp.kernel
def aligned_detail(x: wp.array[wp.vec3], high: wp.array[wp.vec3], low: wp.array[wp.vec3],
                   normal: wp.array[wp.vec3], envelope: wp.array[wp.vec3],
                   t: wp.array[float], out: wp.array[wp.vec3]):
    i=wp.tid()
    axis=wp.normalize(envelope[i])
    weight=fade((wp.dot(normal[i],axis)-.62)/.32)*fade((wp.length(envelope[i])-.62)/.32)
    strength=weight*fade((t[i]-.21)/.17)*fade((1.-t[i])/.085)
    h=wp.dot(axis,high[i]-low[i])
    out[i]=x[i]+axis*(strength*1.5*wp.clamp(h,-3.,6.))


@wp.kernel
def belt_edges(mesh: wp.uint64, x: wp.array[wp.vec3], faces: wp.array[wp.vec3i],
               belt: wp.array[int], lift: wp.array[wp.vec3]):
    i=belt[wp.tid()]
    f=faces[i]
    delta=wp.vec3(0.)
    for j in range(3):
        a=x[f[j]]
        b=x[f[(j+1)%3]]
        for l in range(1,4):
            q=wp.lerp(a,b,float(l)*.25)
            d=clearance(q,skin_plane(mesh,q,8.),1.65)
            if wp.length_sq(d)>wp.length_sq(delta):
                delta=d
    lift[i]=delta


@wp.kernel
def belt_touch(mesh: wp.uint64, x: wp.array[wp.vec3], belt: wp.array[int],
               start: wp.array[int], idx: wp.array[int], lift: wp.array[wp.vec3]):
    i=belt[wp.tid()]
    p=x[i]
    d=clearance(p,skin_plane(mesh,p,10.),1.65)
    for j in range(start[i],start[i+1]):
        other=lift[idx[j]]
        if wp.length_sq(other)>wp.length_sq(d):
            d=other
    x[i]=p+d


@wp.kernel
def hit_lift(mesh: wp.uint64, x: wp.array[wp.vec3], faces: wp.array[wp.vec3i],
             belt: wp.array[int], lift: wp.array[wp.vec3]):
    i=belt[wp.tid()]
    f=faces[i]
    a=x[f[0]]
    b=x[f[1]]
    c=x[f[2]]
    query=wp.mesh_query_aabb(mesh,wp.min(a,wp.min(b,c)),wp.max(a,wp.max(b,c)))
    face=int(0)
    while wp.mesh_query_aabb_next(query,face):
        u=wp.mesh_get_point(mesh,3*face)
        v=wp.mesh_get_point(mesh,3*face+1)
        w=wp.mesh_get_point(mesh,3*face+2)
        if wp.intersect_tri_tri(a,b,c,u,v,w)!=0:
            q=(a+b+c)/3.
            delta=clearance(q,skin_plane(mesh,q,12.),2.)
            for j in range(3):
                m=(x[f[j]]+x[f[(j+1)%3]])*.5
                d=clearance(m,skin_plane(mesh,m,12.),2.)
                if wp.length_sq(d)>wp.length_sq(delta):
                    delta=d
            lift[i]=delta
            break


@wp.kernel
def hit_touch(x: wp.array[wp.vec3], belt: wp.array[int], start: wp.array[int],
              idx: wp.array[int], lift: wp.array[wp.vec3]):
    i=belt[wp.tid()]
    total=wp.vec3(0.)
    count=float(0.)
    for j in range(start[i],start[i+1]):
        delta=lift[idx[j]]
        if wp.length_sq(delta)>0.:
            total+=delta
            count+=1.
    x[i]+=total/wp.max(count,1.)
