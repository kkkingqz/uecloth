"""A seamless cuff, with separate flat pattern and placement for simulation."""
import numpy as np


def silhouette(local, faces, half):
    """Project only the connected arm surface inside the width of the cuff."""
    y = local[faces, 1]
    triangles = faces[(y.max(1) >= -half) & (y.min(1) <= half)]
    neighbors = {}
    for i, face in enumerate(triangles):
        for v in face:
            neighbors.setdefault(v, []).append(i)
    seed = min(neighbors, key=lambda i: local[i] @ local[i])
    stack, seen = [seed], set()
    while stack:
        for i in neighbors.pop(stack.pop(), []):
            if i not in seen:
                seen.add(i)
                stack.extend(triangles[i])
    tri = local[triangles[sorted(seen)]]
    p = tri.reshape(-1, 3)
    q = np.roll(tri, 1, axis=1).reshape(-1, 3)
    points = [p[abs(p[:, 1]) <= half]]
    for y in (-half, half):
        crossing = (p[:, 1] > y) != (q[:, 1] > y)
        a, b = p[crossing], q[crossing]
        points.append(a+(b-a)*((y-a[:, 1:2])/(b[:, 1:2]-a[:, 1:2])))
    return np.concatenate(points)[:, ::2]


def wrap(points, gap, count):
    """Offset convex supporting lines, resample by arc length and restore clearance."""
    angle = (np.arange(count)+.5)*(2*np.pi/count)
    normals = np.stack([np.sin(angle), np.cos(angle)], axis=1)
    limits = (normals @ points.T).max(1)+gap
    system = np.stack([np.roll(normals, 1, axis=0), normals], axis=1)
    rhs = np.stack([np.roll(limits, 1), limits], axis=1)
    corners = np.linalg.solve(system, rhs[..., None])[..., 0]
    path = np.vstack([corners, corners[0]])
    length = np.r_[0., np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]
    steps = np.arange(count)*length[-1]/count
    ring = np.stack([np.interp(steps, length, axis) for axis in path.T], axis=1)
    delta = np.roll(ring, -1, axis=0)-ring
    outward = np.stack([-delta[:, 1], delta[:, 0]], axis=1)
    outward /= np.linalg.norm(outward, axis=1, keepdims=True)
    support = (outward @ points.T).max(1)
    reach = (outward*ring).sum(1)
    if np.any(reach <= 0):
        raise ValueError("Arm axis outside cuff")
    ring *= max(1., ((support+gap)/reach).max())
    actual = ((outward*ring).sum(1)-support).min()
    if not np.isfinite(ring).all() or actual < gap-1e-8:
        raise ValueError("Invalid cuff placement")
    return ring, float(actual)


def obj(path, vertices, faces, uv, uv_faces):
    with path.open("w") as stream:
        print("# TRP, cm, local Y towards shoulder", file=stream)
        np.savetxt(stream, vertices, fmt="v %.8f %.8f %.8f")
        np.savetxt(stream, uv, fmt="vt %.8f %.8f")
        for f, t in zip(faces+1, uv_faces+1):
            print("f", *(f"{i}/{j}" for i,j in zip(f,t)), file=stream)


def grid(rows, n):
    j, i = np.mgrid[0:rows, 0:n+1]
    uv = np.column_stack([i.ravel()/n, j.ravel()/(rows-1)])
    weld = (j*n+i%n).ravel()
    ij = (j*(n+1)+i)[:-1, :-1].ravel()
    uv_faces = (ij[:,None]+[0,1,n+1,n+1,1,n+2]).reshape(-1,3)
    return uv, weld, uv_faces


def make(out, info, config):
    width, rest, gap = (float(config[k]) for k in
                        ("width_cm", "rest_perimeter_cm", "clearance_mm"))
    if not (0 < width <= 12 and 0 < rest and 0 < gap and np.isfinite([rest,gap]).all()):
        raise ValueError("Expected positive finite cuff dimensions within 12 cm arm sample")
    n = info["cols"]
    bands = int(np.ceil(width/.25))*((info["rows"]-1)//48)
    uv, weld, uv_faces = grid(bands+1, n)
    pattern = uv * [rest, width]
    faces = weld[uv_faces]
    heights = np.linspace(-width/2, width/2, bands+1)

    def tube(ring):
        pos = np.empty((bands+1,n,3))
        pos[:, :, ::2] = ring
        pos[:, :, 1] = heights[:,None]
        return pos.reshape(-1,3)

    phi = np.arange(n)*2*np.pi/n
    flat = np.stack([np.sin(phi),np.cos(phi)], axis=1)*rest/(2*n*np.sin(np.pi/n))
    relaxed = tube(flat)
    np.savez_compressed(out/"cuff.npz", rest_cm=relaxed, faces=faces, flat_cm=pattern,
                        flat_faces=uv_faces, flat_to_3d=weld, uv=uv)
    obj(out/"cuff-rest.obj", relaxed, faces, uv, uv_faces)
    src_faces = np.load(out/"topology.npz")["faces"]
    arm_uv, arm_weld, arm_uv_faces = grid(info["rows"], n)
    info["cuff"] = dict(width_cm=width, rest_perimeter_cm=rest, clearance_mm=gap,
                        rows=bands+1, vertices=len(relaxed), triangles=len(faces))
    for name, stats in info["shapes"].items():
        arm = np.load(out/f"{name}.npz")
        radius = arm["arm_radius_cm"]
        skin = np.stack([radius*np.sin(phi), np.broadcast_to(
            np.linspace(-6,6,len(radius))[:, None], radius.shape), radius*np.cos(phi)], axis=2)
        obj(out/f"arm-{name}.obj", skin.reshape(-1,3), arm_weld[arm_uv_faces], arm_uv, arm_uv_faces)
        origin, basis = arm["arm_center_cm"], arm["arm_basis"]
        local = (arm["vertices_cm"]-origin) @ basis.T
        ring, actual = wrap(silhouette(local,src_faces,width/2), gap/10, n)
        initial = tube(ring)
        obj(out/f"cuff-{name}.obj", initial, faces, uv, uv_faces)
        np.savez_compressed(out/f"cuff-{name}.npz", local_cm=initial,
                            body_cm=initial @ basis+origin)
        length = np.linalg.norm(np.roll(ring,1,axis=0)-ring,axis=1).sum()
        stats["cuff_start_cm"] = round(float(length), 3)
        stats["cuff_gap_mm"] = round(10*actual, 4)
        print(name, "initial cuff perimeter (cm)", stats["cuff_start_cm"],
              "clearance (mm)", stats["cuff_gap_mm"])
