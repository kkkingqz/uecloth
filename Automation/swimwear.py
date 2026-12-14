"""Opaque two-piece on the display mesh only. All distances are in centimetres."""
import numpy as np


def coverage(points, data, labels):
    """Positive inside the fabric. Anchor the cut to the current body's landmarks."""
    joint = lambda name: data['bone_heads_cm'][labels.index(name)]
    shoulder = joint('upperarm01.L')[0]
    hip = joint('upperleg01.L')[2]
    neck = joint('neck01')[2]
    bust = float(data['bust_z'])
    x, y, z = points[:, :3].T
    x = np.abs(x)
    u = x * 16.4 / shoulder
    h = (z - bust) * 20 / (neck - bust)
    front = np.clip((-y - 3.5) / 6, 0, 1)
    # Underbust band, gently curved triangular cups and two slim shoulder straps.
    band = 1.15 - np.abs(h + 5.25 - (1-front)*1.25)
    inner = u - (2.1 + .58*h)
    outer = 14.55 - .39*h - u - .59*np.maximum(0, y+10)
    cup = np.minimum.reduce([inner, outer, -y-4.1-.44*(h+3), 8.5-h-.42*(u-9.5)**2,
                             h+6.35-.027*(u-7.8)**2])
    strap = np.minimum.reduce([.63 - np.abs(u-9.6), h+4.2, neck-z])
    upper = np.minimum(np.maximum.reduce([band, cup, strap]), shoulder-x)
    # Low rise, narrow sides, continuous seat and crotch. The back is fuller.
    v = z-hip
    side = np.clip((x-4)/12, 0, 1)
    side = side**2*(3-2*side)
    front = np.clip((-y+1.5)/7, 0, 1)
    waist = 4.5 + 2.3*side - front*1.9*(1-side)
    front_cut = np.interp(x, [0, 2.6, 5, 9, 13, 16], [-12, -9.8, -5.5, -.5, 3.1, 4.1])
    back_cut = np.interp(x, [0, 3, 7, 10, 13, 16], [-12, -9.8, -8.5, -6.7, -2.4, 4.1])
    hem = front*front_cut + (1-front)*back_cut
    lower = np.minimum.reduce([waist-v, (v-hem)*.72, 22-x])
    return np.maximum(upper, lower)


def surface(points, faces, data, labels, links=None):
    """Split display triangles at colour boundaries, sharing all edge vertices.
    Extra point attributes, e.g. arm weights, follow linear interpolation.
    """
    def field(p):
        return coverage(p, data, labels)

    points = points.copy()
    # Soften only detail covered by fabric. Keep bare skin and simulation inputs intact.
    mask = np.clip(field(points)/2, 0, 1)
    i, j = np.concatenate([faces[:, (0,1)], faces[:, (1,2)], faces[:, (2,0)]]).T
    degree = np.maximum(1, np.bincount(i, minlength=len(points)))
    for _ in range(8):
        y = points[:, 1]
        y += .45*mask*(np.bincount(i, weights=y[j], minlength=len(y))/degree-y)
    # Refine edges near the outline so even a strap thinner than a face is continuous.
    for _ in range(5):
        d = field(points)
        edge = np.stack([faces, np.roll(faces, -1, axis=1)], axis=2).reshape(-1,2)
        a,b = edge.T
        length = np.linalg.norm(points[a,:3]-points[b,:3], axis=1)
        selected = (length>.37) & (np.minimum(abs(d[a]),abs(d[b])) < 2*length+.4)
        if not selected.any():
            break
        keys, inv = np.unique(np.sort(edge[selected],axis=1),axis=0,return_inverse=True)
        mids = np.full(len(edge), -1)
        mids[selected] = inv.ravel()+len(points)
        if links is not None: links.extend((i,j,.5) for i,j in keys)
        points = np.vstack((points,points[keys].mean(1)))
        mids = mids.reshape(-1,3)
        count = (mids>=0).sum(1)
        pieces = [faces[count==0]]
        for n in (1,2,3):
            f,m = faces[count==n],mids[count==n]
            # Rotate to split AB, then BC, then CA, in that order.
            start = np.argmax(m>=0,axis=1) if n!=2 else np.argmin(m,axis=1)+1
            order = (start[:,None]+np.arange(3))%3
            a,b,c = np.take_along_axis(f,order,axis=1).T
            p,q,r = np.take_along_axis(m,order,axis=1).T
            blocks = {1:[(a,p,c),(p,b,c)], 2:[(a,p,c),(p,b,q),(p,q,c)],
                      3:[(a,p,r),(p,b,q),(r,q,c),(p,q,r)]}
            pieces.extend(np.column_stack(t) for t in blocks[n])
        faces = np.vstack(pieces)

    # 0 skin, 1 dark binding, 3 narrow highlight, 2 deep teal fabric.
    d = field(points)
    parts = []
    for limit, slot in [(0,0),(.16,1),(.30,3)]:
        inside = d[faces]>=limit
        count = inside.sum(1)
        below,above = [faces[count==0]], [faces[count==3]]
        mixed = (count>0)&(count<3)
        tri, side = faces[mixed], inside[mixed]
        unique = side.sum(1)==1
        start = np.argmax(side==unique[:,None],axis=1)
        a,b,c = np.take_along_axis(tri,(start[:,None]+np.arange(3))%3,axis=1).T
        edges = np.sort(np.column_stack([np.tile(a,2), np.r_[b,c]]),axis=1)
        keys, inv = np.unique(edges,axis=0,return_inverse=True)
        p,q = np.split(inv.ravel()+len(points),2)
        i,j = keys.T
        t = ((limit-d[i])/(d[j]-d[i]))[:,None]
        if links is not None: links.extend(zip(i,j,t[:,0]))
        points = np.vstack([points,points[i]+t*(points[j]-points[i])])
        d = np.r_[d,np.full(len(keys),limit)]
        for single,group in [(unique,above),(~unique,below)]:
            group.append(np.column_stack([a,p,q])[single])
            group.append(np.column_stack([p,b,c])[~single])
            group.append(np.column_stack([p,c,q])[~single])
        f = np.vstack(below)
        parts.append(np.column_stack([f,np.full(len(f),slot)]))
        faces = np.vstack(above)
    parts.append(np.column_stack([faces,np.full(len(faces),2)]))
    return points, np.vstack(parts)
