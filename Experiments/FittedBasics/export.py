"""Construct one fixed rest metric per garment on the A reference form (cm).
Only the placement and support binding use the selected avatar.
"""
import argparse
from pathlib import Path
import numpy as np

# key: display name, transverse and longitudinal rest-length multipliers
STYLES = {
    "tank": ("Узкий топ", .955, .995),
    "tee": ("Футболка", .975, 1.0),
    "crop": ("Кроп-топ", .95, .99),
    "shorts": ("Короткие шорты", .97, .995),
    "leggings": ("Легинсы", .96, 1.0),
    "elastic": ("Эластичный пояс", .92, 1.0),
    "briefs": ("Трусы", .96, .995),
}
UPPER = {"tank", "tee", "crop"}


def field(points, key):
    """Positive on the garment. Evaluate only on the common reference mesh."""
    x, y, z = points.T
    x = abs(x)
    if key in UPPER:
        front = np.clip((-y-1)/6, 0, 1)
        side = np.clip((x-10)/5, 0, 1)
        if key == "tee":
            neck = np.maximum(x-7.7, 54-4*front+.045*x*x-z)
            sleeve = 11.5 - .68*(x-16.35) + .73*(z-51.58)
            # The sleeve end plane applies to the arm only.
            return np.minimum.reduce((z-13, neck, np.maximum(sleeve, 16-x), 61-z))
        crop = key == "crop"
        half = 1.85 if crop else 3.1
        strap = 10.4 if crop else 10.8
        neck = np.maximum(x-(strap-half), 49-5*front+.037*x*x-z)
        hole = np.maximum(strap+half-x, 45.5-5*side-z)
        return np.minimum.reduce((z-(33 if crop else 13.5), neck, hole, 61-z, 16-x))
    if key == "elastic":
        return np.minimum(4.5-abs(z-26), 17-x)
    if key == "briefs":
        front = np.clip((-y+1.5)/7, 0, 1)
        hem = np.interp(x,[0, 3, 7, 12, 18],[-10,-7,-3,-1,5])
        hem += front*np.interp(x,[0, 3, 8, 12, 18],[0,0,4,6,1])
        return np.minimum.reduce((13.5-z, z-hem, 21-x))
    top = 21 if key == "leggings" else 17
    bottom = -68 if key == "leggings" else -10
    return np.minimum.reduce((top-z,z-bottom,24-x))


def cut(v, faces, key):
    """Clip against one scalar field with shared edge vertices. Snap short splits."""
    h = field(v,key)
    inside = h >= 0
    out = faces[inside[faces].all(1)].tolist()
    extra = {}
    for face in faces[inside[faces].any(1) & ~inside[faces].all(1)]:
        poly = []
        for i, j in zip(face, np.roll(face,-1)):
            if inside[i]:
                poly.append(i)
            if inside[i] == inside[j]:
                continue
            a,b = sorted((i,j))
            t = h[a]/(h[a]-h[b])
            if t < .24 or t > .76:
                poly.append(a if t < .5 else b)
            else:
                if (a,b) not in extra:
                    extra[a,b] = (len(v)+len(extra),t)
                poly.append(extra[a,b][0])
        poly = list(dict.fromkeys(poly))
        out.extend([poly[0],poly[i],poly[i+1]] for i in range(1,len(poly)-1))
    # Remove slivers detached by a snap. Keep the largest connected piece.
    parent = {}
    def root(i):
        while parent.setdefault(i,i) != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for i,j,k in out:
        for q in (j,k):
            parent[root(q)] = root(i)
    comp = np.array([root(i) for i,j,k in out])
    tri = np.array(out)[comp == np.bincount(comp).argmax()]
    # Smoothing a three-vertex ear along the cut makes the triangle
    # collinear. Remove these before relaxing either the reference or target.
    while True:
        sides = np.sort(np.stack([tri,np.roll(tri,1,axis=1)],axis=2),axis=2)
        _, lookup, frequency = np.unique(sides.reshape(-1,2),axis=0,return_inverse=True,return_counts=True)
        ears = (frequency[lookup].reshape(-1,3)==1).sum(1)>1
        if not ears.any():
            break
        tri = tri[~ears]
    used, tri = np.unique(tri,return_inverse=True)
    tri = tri.reshape(-1,3)
    edge = np.vstack([tri[:,[0,1]],tri[:,[1,2]],tri[:,[2,0]]])
    edges, counts = np.unique(np.sort(edge,axis=1),axis=0,return_counts=True)
    rim = edges[counts==1]
    expected = 4 if key in UPPER else 2 if key=="elastic" else 3
    assert counts.max()==2 and len(edge)==len(np.unique(edge,axis=0)), key
    assert np.all(np.unique(rim,return_counts=True)[1]==2), key
    assert len(used)-len(edges)+len(tri)==2-expected, key
    def interpolate(x):
        return np.vstack([x]+[(1-t)*x[a]+t*x[b] for (a,b),(_,t) in extra.items()])[used]
    return interpolate,tri,edges,rim


def unit(x):
    return x / np.maximum(1.e-12, np.linalg.norm(x,axis=1,keepdims=True))


def average(x,edges):
    i,j = np.vstack([edges,edges[:,::-1]]).T
    return np.column_stack([np.bincount(i,col[j],minlength=len(x)) for col in x.T]) / np.maximum(
        np.bincount(i,minlength=len(x))[:,None],1)


def shell(x,tri,edges,rim):
    border = np.unique(rim)
    def normals(y):
        a,b,c = y[tri].transpose(1,0,2)
        n = np.zeros_like(y)
        np.add.at(n,tri,np.cross(b-a,c-a)[:,None,:])
        return unit(n)
    # Smooth the support normals, then relax the cut rim and uneven tessellation.
    n = normals(x)
    for _ in range(3):
        n = unit(n+average(n,edges))
    y = x + .48*n
    for _ in range(7):
        delta = average(y,edges)-y
        delta[border] = (average(y,rim)-y)[border]
        delta -= np.minimum(0,(delta*n).sum(1))[:,None]*n
        y += .52*delta
    return y


def pattern(x,tri,key):
    # Local tangent coordinates per triangle. Orient weft across the upright form.
    a,b,c = x[tri].transpose(1,0,2)
    n = unit(np.cross(b-a,c-a))
    u = unit(np.cross([0,0,1],n))
    v = np.cross(n,u)
    uv = (x[tri]-a[:,None,:]) @ np.stack((u,v),axis=2)
    uv *= STYLES[key][1:]
    assert np.min(np.linalg.det(uv[:,1:]))>1.e-6
    return uv


def support(x,rim,key):
    if key in UPPER:
        ids = np.where((x[:,2]>55)&(abs(x[:,0])>8)&(abs(x[:,0])<13))[0]
        ids = ids[x[ids,2]>x[ids,2].max()-1.4]
        assert len(ids)>=2 and x[ids,0].min()<0<x[ids,0].max()
    else:
        ids = np.unique(rim)
        ids = ids[x[ids,2] > x[ids,2].max()-2.5]
        assert len(ids)>=8
    return ids


def read(room,body):
    stem = room/("narrow70_"+body)
    with stem.with_suffix(".bin").open("rb") as f:
        n,b,nf,_ = np.fromfile(f,"<i4",4)
        f.seek(12*int(n),1)
        x = np.fromfile(f,"<f4",3*b).reshape(-1,3).astype(float)
        faces = np.fromfile(f,"<i4",3*nf).reshape(-1,3)
    raw = stem.with_suffix(".skin").read_bytes()
    m,k,e,t = map(int,np.frombuffer(raw,"<i4",4))
    assert b==m and len(raw)==16+8*m+12*k+8*e+28*t
    return x,faces,raw[16:-28*t],(m,k,e)


def write(path,*parts):
    with path.open("wb") as f:
        for p in parts:
            if isinstance(p,bytes):
                f.write(p)
            else:
                np.asarray(p,"<f4" if np.asarray(p).dtype.kind=="f" else "<i4").tofile(f)


def reference(ref,faces,key):
    interp,tri,edges,rim = cut(ref,faces,key)
    form = shell(interp(ref),tri,edges,rim)
    uv = pattern(form,tri,key)
    assert np.linalg.cond(uv[:,1:]).max() < 25, "ill-conditioned material coordinates"
    ids = support(form,rim,key)
    return tri,uv,ids,len(form),lambda x: shell(interp(x),tri,edges,rim)


def build(room,bodies):
    ref,base_faces,_,_ = read(room,"A")
    catalog = room/"catalog.txt"
    pieces = {key:reference(ref,base_faces[:,[0,2,1]],key) for key in STYLES}
    looks = {key:(label,[key]) for key,(label,_,_) in STYLES.items()}
    looks["summer"] = ("Топ + шорты",["crop","shorts"])
    lines = [s for s in catalog.read_text().splitlines() if not (
        s.startswith("garment|") and s.split("|")[1] in looks or
        s.startswith("pair|") and s.split("|")[2] in looks)]
    for key,(label,parts) in looks.items():
        tris,coords,pins = [],[],[]
        offset = 0
        for part in parts:
            tri,uv,ids,count,_ = pieces[part]
            tris.append(tri+offset)
            coords.append(uv)
            pins.append(ids+offset)
            offset += count
        tri,uv,ids = map(np.concatenate,(tris,coords,pins))
        inv = np.linalg.inv(uv[:,1:])
        lines.append(f"garment|{key}|{label}")
        for body in bodies:
            x,faces,skin,head = read(room,body)
            assert np.array_equal(faces,base_faces) and (room/(body+".input")).is_file()
            start = np.concatenate([pieces[k][-1](x) for k in parts])
            name = f"basic_{key}_{body}"
            lines.append(f"pair|{body}|{key}|{name}")
            write(room/(name+".bin"),[len(start),len(x),len(faces),len(tri)],start,x,
                  faces,tri[:,[0,2,1]],uv[:,[0,2,1]])
            write(room/(name+".skin"),[*head,len(tri)],skin,tri,inv)
            # First frame validates pin identity. The simulation binds to the
            # current track's body vertices on every step, including idle.
            write(room/(name+".start"),[len(ids)],ids,np.tile(start[ids],(1261,1)),start,np.zeros(len(x)),x)
            print(name,len(start),len(tri),len(ids))
    catalog.write_text("\n".join(lines)+"\n")


if __name__=="__main__":
    p = argparse.ArgumentParser()
    p.add_argument("room",type=Path)
    p.add_argument("--bodies",default="ABNO")
    args = p.parse_args()
    build(args.room,args.bodies)
