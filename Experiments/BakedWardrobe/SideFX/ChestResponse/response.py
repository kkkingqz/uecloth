"""SF4.2. The contact surface consists of the original exterior and a Vellum patch."""

import json
import time
from pathlib import Path

import hou
import numpy as np


def patch_ids(data):
    p = data["body"]
    x, y, z = p[0].T
    motion = np.linalg.norm(p[90] - p[0], axis=1)
    free = (z > 0.172) & (z < 0.36) & (y < -0.087) & (abs(x) < 0.146) & (motion < 0.041)
    tri = data["faces"]
    patch = free[tri].any(axis=1)
    ids, local = np.unique(tri[patch], return_inverse=True)
    return ids, local.reshape(-1, 3), free[ids], tri[~patch]


def close_patch(poses, local, free):
    # A rigid inner fan closes the moving boundary. Its tip compensates for
    # volume change in the unloaded animation only, independent of simulation.
    edges = {(int(i), int(j)) for t in local for i, j in zip(t, np.roll(t, -1))}
    rim = [(j, i, len(free)) for i, j in sorted(edges) if (j, i) not in edges]
    assert len(rim) == len({t[0] for t in rim}) == sum(~free)
    assert not free[np.array(rim)[:, :2]].any()
    tip = np.tile([0.0, 0.27, 0.025], (len(poses), 1))

    def volume(a):
        return np.linalg.det(poses[:, local].astype(float) - a[:, None, None, :]).sum(axis=1) / 6

    initial = volume(tip)
    tip[:, 2] += (initial[0] - initial) / (volume(tip + [0, 0, 1]) - initial)
    np.testing.assert_allclose(volume(tip), initial[0], atol=1e-10)
    print("cap", len(rim), initial[0], tip[:, 2].min(), tip[:, 2].max(), flush=True)
    return np.concatenate((poses, tip[:, None, :].astype("f")), 1), np.vstack((local, rim))


def run(
    mode,
    limit,
    *,
    obj,
    sol,
    placed,
    constraints,
    data,
    body,
    mesh,
    sop,
    get,
    positions,
    start,
    audit,
    template=None,
):
    lift = template is not None
    if not lift and mode not in {"hard", "soft", "bare", "volume", "bare_volume"}:
        raise ValueError(mode)
    root = Path.cwd()
    if lift:
        np.testing.assert_array_equal(data["faces"], template["faces"])
    torso = lift and mode.endswith("_torso")
    if torso:
        import sys

        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "TeeStrain"))
        from shell import close, patch

        ids, local, free, exterior = patch(template)
    else:
        ids, local, free, exterior = patch_ids(template if lift else data)
    ntee = len(data["start"])
    bare = mode.startswith("bare")
    rigid = mode.startswith("hard")
    fixed = ~free if not rigid else np.ones(len(ids), bool)
    hou.session.body_mesh = mesh(body[0], exterior)
    poses = body[:, ids]
    pressure = mode.endswith("volume") or (lift and not rigid)
    warmup = 42 if lift and bare else 0
    if warmup:
        poses = np.concatenate([np.repeat(poses[:1], warmup, axis=0), poses])
    if pressure:
        poses, local = (close if torso else close_patch)(poses, local, free)
        fixed = np.r_[fixed, np.ones(poses.shape[1] - len(ids), dtype=bool)]
    hou.session.chest = mesh(poses[0], local)
    skin = hou.session.chest
    skin.addAttrib(hou.attribType.Point, "collisionignore", "")
    skin.setPointStringAttribValues("collisionignore", ("external",) * len(fixed))
    for tag, mask in [("fixed", fixed), ("moving", ~fixed)]:
        group = skin.createPointGroup(tag)
        group.add([skin.point(int(i)) for i in np.flatnonzero(mask)])
    src = sop("chest_rest", "g.merge(hou.session.chest)")
    elastic = obj.createNode("vellumconstraints", "skin")
    membrane = {
        "constrainttype": "cloth",
        "domass": "calcvarying",
        "density": 0.75,
        "dothickness": "on",
        "thickness": 0.0005,
        "stretchstiffness": 1.0,
        "stretchstiffnessexp": "2",
        "stretchdampingratio": 0.03,
        "bendstiffness": 1.0,
        "bendstiffnessexp": "-4",
        "benddampingratio": 0.03,
        "pingroup": "fixed",
        "pintype": "hard",
        "pinrotation": "none",
        "matchanimation": 1,
    }
    if lift:
        membrane.update(
            density=0.10,
            stretchstiffnessexp="0",
            thickness=0.00085,
            stretchdampingratio=0.025,
            benddampingratio=0.02,
        )
    elastic.setParms(membrane)
    elastic.setInput(0, src)
    last = elastic
    tether = {
        "constrainttype": "pin",
        "grouptype": "points",
        "group": "moving",
        "pintype": "soft",
        "pinrotation": "none",
        "matchanimation": 1,
        "stretchstiffness": 1.0,
        "stretchstiffnessexp": "1",
        "stretchdampingratio": 0.2,
    }
    if torso:
        tether.update(stretchstiffness=3.0, stretchstiffnessexp="0", stretchdampingratio=0.05)
    if not rigid and (not lift or torso):
        pin = obj.createNode("vellumconstraints", "restore")
        pin.setParms(tether)
        pin.setInput(0, last)
        pin.setInput(1, last, 1)
        last = pin
    settings = None
    if pressure:
        vol = obj.createNode("vellumconstraints", "volume")
        settings = {
            "constrainttype": "pressure",
            "piecemode": "connectivity",
            "stretchstiffness": 1.0,
            "stretchstiffnessexp": "8",
        }
        if lift:
            settings.update(stretchstiffnessexp="9", stretchdampingratio=0.01)
        vol.setParms(settings)
        vol.setInput(0, last)
        vol.setInput(1, last, 1)
        last = vol

    def merge(name, a, b, index):
        if bare:
            n = obj.createNode("null", name)
            n.setInput(0, b, index)
        else:
            n = obj.createNode("merge", name)
            n.setInput(0, a)
            n.setInput(1, b, index)
        return n

    merged = merge("combined_geometry", placed, last, 0)
    joint = merge("combined_constraints", constraints, last, 1)
    off = 0 if bare else ntee
    hou.session.off = off
    animate = poses.copy()
    if lift and not bare and not rigid:
        name = root.name.split("_")[0] + ("_bare_six" if "six" in mode else "_bare")
        if torso:
            name += "_torso"
        cache = np.load(root.parent / name / "trajectory.npz")
        np.testing.assert_array_equal(cache["ids"], ids)
        q = cache["skin"][42]
        if torso and "preload_m" in data:
            q = data["preload_m"][ids]
        animate[0, : len(ids)][free] = q[free][:, [0, 2, 1]] * [1, 1, -1]
    hou.session.patchposes = animate
    hou.session.release = torso and "preload_m" in data
    hou.session.reference = poses
    animated = sop(
        "animated_skin",
        """
import numpy as np
p=hou.session.reference if hou.session.release and hou.frame()>1.0 else hou.session.patchposes
t=max(0.,min(len(p)-1.,hou.frame()-31.))
i=min(int(t),len(p)-2)
pos=np.frombuffer(g.pointFloatAttribValuesAsString('P'),dtype='f').reshape(-1,3).copy()
pos[hou.session.off:]=(p[i]+(t-i)*(p[i+1]-p[i]))
g.setPointFloatAttribValuesFromString('P',pos.tobytes())
""",
        merged,
    )
    if lift and bare:
        sol.setInput(2, None)
    sol.setInput(0, animated)
    sol.setInput(1, joint)
    c = get(joint)
    geo = get(merged)
    from collections import Counter

    counts = Counter(p.attribValue("type") for p in c.prims())
    print("types", counts, flush=True)
    assert counts["pin"] == (0 if rigid or (lift and not torso) else int(free.sum()))
    assert all(p.attribValue("matchanimation") == 1 for p in c.prims() if p.attribValue("type") == "pin")
    if pressure:
        assert counts["pressure"] == 1
    if lift:
        for primitive in c.prims():
            indices = [v.point().number() for v in primitive.vertices()]
            assert not indices or min(indices) >= off or max(indices) < off
    if not bare:
        ref = get(constraints)
        for key in ("restlength", "stiffness"):
            np.testing.assert_array_equal(
                c.primFloatAttribValues(key)[: audit["constraints"]], ref.primFloatAttribValues(key)
            )
        assert not any(geo.pointStringAttribValues("collisionignore")[:off])
    assert all(geo.pointStringAttribValues("collisionignore")[off:])
    mass = np.array(geo.pointFloatAttribValues("mass"))[off:]
    assert np.all(mass[fixed] == 0.0) and np.all(mass[~fixed] > 0.0)
    print("patch", len(ids), len(local), free.sum(), geo.point(0).attribValue("mass"), flush=True)
    for a in ("mass", "pintoanimation", "target_pt", "target_path", "collisionignore", "pscale"):
        if geo.findPointAttrib(a):
            print(
                a,
                [
                    geo.point(int(i + off)).attribValue(a)
                    for i in (np.flatnonzero(free)[0], np.flatnonzero(~free)[0])
                ],
                flush=True,
            )
    print([a.name() for a in c.primAttribs()], flush=True)
    print([p.attribValue("stiffness") for p in c.prims()[-3:]], flush=True)
    samples = []
    clock = time.monotonic()
    with open("progress.jsonl", "x") as fp:
        for index in range(limit):
            hou.setFrame(index + 1)
            output = get(sol)
            xyz = positions(output)
            current = poses[max(index - 30, 0)]
            assert xyz.shape == (len(fixed) + off, 3) and np.isfinite(xyz).all()
            shift = (xyz[off:] - current) * 1000
            dist = np.linalg.norm(shift, axis=1)
            row = {
                "i": index,
                "max_free": float(dist[: len(ids)][free].max()),
                "max_fixed": float(dist[fixed].max()),
                "mean": shift[: len(ids)][free].mean(0).tolist(),
            }
            if index in (0, 1, 5, 30, 60, 120, 210):
                print(row, flush=True)
            print(json.dumps(row), file=fp, flush=True)
            assert row["max_fixed"] < 0.01, row
            if index == 0:
                np.testing.assert_array_equal(xyz[off:], animate[0])
                if not bare:
                    np.testing.assert_array_equal(xyz[:off], start)
            samples.append(xyz[:, [0, 2, 1]] * np.array([1, -1, 1], dtype="f"))
    x = np.array(samples)
    np.savez("trajectory.npz", skin=x[:, off : off + len(ids)], ids=ids, free=free, shirt=x[:, :off])
    meta = {
        "mode": mode,
        "frames": limit,
        "membrane": membrane,
        "pin": tether if not rigid and (not lift or torso) else None,
        "pressure": settings,
        "tee": audit,
        "count": counts,
        "loop_s": time.monotonic() - clock,
    }
    if lift:
        meta.update(preload=warmup, template="S", inputs=root.name)
        np.savez("shell.npz", faces=local, nominal=poses)
    (root / "audit.json").write_text(json.dumps(meta, indent=2) + "\n")
    print("elapsed", meta["loop_s"], flush=True)
