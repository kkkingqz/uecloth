"""Hython entry point. Couple one joined pattern to the Anny pressure shell."""

from pathlib import Path
import sys, time, os

import hou
import numpy as np

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent / "MovingChambers"))
from trial_motion import Moving, Dense, run
from simulate import acquire, animated, code, constraints, geometry, node, yup
from tracks import rig

# Isotropic proxies in the range of previous Vellum cloth trials.
# Fabric mass, double layers and all distance targets come from the flat pattern.
materials = {
    "sport": (900.0, 0.000065),
    "rib": (1250.0, 0.0001),
    "linen": (100000.0, 0.00032),
    "denim": (150000.0, 0.0012),
}


def reinforce(data, cons, edges):
    """SF7 tape. Bridge about five edges along the double waistband in pattern coordinates."""
    band = data["panel"] == "waistband"
    uv = data["uv"][band]
    ids = data["labels"][band]
    width = uv[:, 0].max()
    template = edges[0]
    attributes = [(a.name(), template.attribValue(a)) for a in cons.primAttribs()]
    pts = cons.points()
    pairs = {}
    for (u, y), i in zip(uv, ids):
        # Circular distance on the sewn belt. Avoid duplicated seam vertices.
        horizontal = (uv[:, 0] - u) % width
        idx = np.argmin((horizontal - 52) ** 2 + 2 * (uv[:, 1] - y) ** 2)
        j = ids[idx]
        d = width / np.pi * np.sin(np.pi * horizontal[idx] / width)
        assert 36 < d < 68
        pairs[tuple(sorted((i, j)))] = np.hypot(d, uv[idx, 1] - y) * 0.001
    initial = data["start"]
    for (i, j), target in pairs.items():
        edge = cons.createPolygon(is_closed=False)
        edge.addVertex(pts[i])
        edge.addVertex(pts[j])
        opened = float(np.linalg.norm(initial[j] - initial[i]))
        for k, val in attributes:
            if k in ("restlength", "trp_open"):
                val = opened
            if k in ("restlengthorig", "trp_flat"):
                val = float(target)
            edge.setAttribValue(k, val)
        edges.append(edge)
    np.save("tape.npy", np.array(list(pairs.values())))
    print("belt links", len(pairs), flush=True)


def make(name):
    data = np.load(Path("../..") / (name + ".npz"))
    p, f = data["start"], data["f"]
    mass = data["mass"].astype("f")
    fabric = str(data["fabric"])
    stretch, bend = materials[fabric]
    parts = dict(
        constrainttype="cloth",
        stretchtype="distance",
        bendtype="angle",
        domass="calcvarying",
        density=0.22,
        dothickness="on",
        thickness=0.0015,
        stretchstiffness=stretch / 10 ** int(np.log10(stretch)),
        stretchstiffnessexp=str(int(np.log10(stretch))),
        stretchdampingratio=0.025,
        bendstiffness=bend * 1e4,
        bendstiffnessexp="-4",
        benddampingratio=0.02,
    )
    grip = np.zeros(len(p), bool)
    hou.session.opened = geometry(yup(p), f, grip)
    cloth = constraints(code("sewn", "g.merge(hou.session.opened)"), "garment", parts)
    geo = acquire(cloth).freeze()
    geo.setPointFloatAttribValuesFromString("mass", mass.tobytes())
    for a in ("trp_region", "trp_amp", "collisionignore"):
        if not geo.findPointAttrib(a):
            geo.addAttrib(
                hou.attribType.Point,
                a,
                {"trp_region": (0.0, 0.0, 0.0), "trp_amp": 0.0, "collisionignore": ""}[a],
            )
    hou.session.placed = geo
    cons = acquire(cloth, 1).freeze()
    lengths = {tuple(e): float(x) for e, x in zip(data["edges"], data["rest"])}
    cons.addAttrib(hou.attribType.Prim, "trp_open", 0.0)
    cons.addAttrib(hou.attribType.Prim, "trp_flat", 0.0)
    seams = cons.createPrimGroup("drape_edges")
    edges = []
    for prim in cons.prims():
        kind = prim.attribValue("type")
        if kind == "distance":
            key = tuple(sorted(x.number() for x in prim.points()))
            target = lengths.pop(key)
            prim.setAttribValue("trp_open", prim.attribValue("restlength"))
            prim.setAttribValue("trp_flat", target)
            prim.setAttribValue("restlengthorig", target)
            edges.append(prim)
        else:
            assert kind == "bend", kind
            # No preference for folds in the opened pose.
            for attr in ("restlength", "restlengthorig"):
                prim.setAttribValue(attr, 0.0)
    assert not lengths
    if name in ("W44", "W49"):
        reinforce(data, cons, edges)
    seams.add(edges)
    print("cloth", name, fabric, len(p), len(f), len(edges), mass.sum() * 1000, "g", flush=True)
    hou.session.garment_constraints = cons
    return (
        code("fabric_mass", "g.merge(hou.session.placed)"),
        code("flat_rest", "g.merge(hou.session.garment_constraints)"),
        p,
        grip,
    )


class Coupled(Moving):
    def __init__(self, name, steps):
        super().__init__("body")
        self.garment = name
        if steps:
            self.steps = min(self.steps, steps)
        self.bench = bool(steps)
        self.pressure_count = 1

    def partition(self, x, t, m):
        self.original = t.copy()
        self.rest_shell = x
        self.n = len(x)
        return x, t, m

    def colliders(self):
        core = Dense.colliders(self)
        if self.garment == "free":
            return core
        f = rig["faces"]
        mask = (rig["mobility"][f] == 0).all(1)
        ids, ix = np.unique(f[mask], return_inverse=True)
        # Only the rigid remainder. Do not double up the mobile exterior.
        pos = np.ascontiguousarray(self.p[: self.steps + 1, ids][:, :, [0, 2, 1]])
        pos[:, :, 2] *= -1
        hou.session.skin_rest = geometry(pos[0], ix.reshape(-1, 3), np.zeros(len(ids), bool))
        extra = animated("body_pose", pos, (code("rigid_rest", "g.merge(hou.session.skin_rest)"), 0))
        return node("merge", "combined_collision", inputs=[(core, 0), (extra, 0)])

    def animate(self, inputs, settings, ids, t, x, fixed):
        parts, target, locked = Dense.animate(self, inputs, settings, ids, t, x, fixed)
        self.ids = ids
        if self.garment == "free":
            return parts, target, locked
        placed, cons, start, grip = make(self.garment)
        mix = node("merge", "body_pattern", inputs=[parts[0], (placed, 0)])
        merged = node("merge", "coupled_constraints", inputs=[parts[1], (cons, 0)])
        joint = acquire(merged).freeze()
        hou.session.joint = joint
        assert not merged.errors()
        n = len(locked)
        assert n == self.n and int(acquire(mix).intrinsicValue("pointcount")) == n + len(grip)
        self.lengths = np.load(Path("../..") / (self.garment + ".npz"))["rest"]
        if self.garment in ("W44", "W49"):
            self.lengths = np.r_[self.lengths, np.load("tape.npy")]
        assert len(joint.findPrimGroup("drape_edges").prims()) == len(self.lengths)
        cloth = acquire(mix)
        assert not any(cloth.pointStringAttribValues("collisionignore")[n:])
        assert min(cloth.pointFloatAttribValues("mass")[n:]) > 0
        for prim in joint.findPrimGroup("drape_edges").prims():
            assert all(p.number() >= n for p in prim.points())
        frozen = code("joint_rest", "g.merge(hou.session.joint)")
        aim = np.broadcast_to(yup(start), (len(target), len(start), 3))
        return [(mix, 0), (frozen, 0)], np.concatenate([target, aim], axis=1), np.r_[locked, grip]

    def configure_solver(self, op):
        super().configure_solver(op)
        if self.garment == "free":
            return
        path = op.node("dopnet1/forces")
        prop = path.createNode("vellumconstraintproperty", "settle_fabric")
        prop.setParms(
            {
                "usegroup": 1,
                "bindgroup": "drape_edges",
                "dorestlength": 1,
                "uselocal": 1,
                "localexpression": "restlength = lerp(f@trp_open, f@trp_flat, smooth(1., 31., @Frame));",
            }
        )
        prop.parm("activate").setExpression("$FF <= 34", hou.exprLanguage.Hscript)
        out = path.node("FORCE")
        prop.setInput(0, out.inputs()[0])
        out.setInput(0, prop)
        if self.garment in ("W44", "W49"):
            # Cancel gravity only on the skirt while closing. Release by frame 46.
            balance = path.createNode("popwrangle", "waist_placement")
            balance.parm("snippet").set(
                f"if (@ptnum >= {self.n}) v@force.y += 9.81 * f@mass * (1.-smooth(27.,46.,@Frame));"
            )
            balance.parm("activate").setExpression("$FF < 47", hou.exprLanguage.Hscript)
            balance.setInput(0, prop)
            out.setInput(0, balance)

    def record(self, geo):
        Dense.record(self, geo)
        k = len(self.samples) - 1
        with open("times.csv", "a") as stream:
            print(
                k,
                time.time(),
                time.process_time(),
                time.thread_time(),
                len(os.listdir("/proc/self/task")),
                file=stream,
                sep=",",
            )
        v = np.frombuffer(geo.pointFloatAttribValuesAsString("P"), "f").reshape(-1, 3)
        if self.garment != "free":
            accel = np.frombuffer(geo.pointFloatAttribValuesAsString("trp_drive"), "f").reshape(-1, 3)
            assert not accel[self.n :].any()
            if k in (0, 2, 15, 34, 65, 120, self.steps):
                group = acquire(self.op, 1).findPrimGroup("drape_edges")
                values = np.array(
                    [
                        [p.attribValue(a) for a in ("trp_open", "trp_flat", "restlength")]
                        for p in group.prims()
                    ]
                )
                opened, flat, actual = values.T
                np.testing.assert_allclose(np.sort(flat), np.sort(self.lengths), atol=1e-7)
                if k >= 34:
                    np.testing.assert_allclose(actual, flat, atol=1e-7)
                print("rest delta mm", k, abs(actual - flat).max() * 1000, flush=True)
            if k % 15 == 0:
                np.savez("monitor.npz", k=k, ids=self.ids, v=v[:, [0, 2, 1]] * np.array([1, -1, 1], "f"))
        if self.bench and k == 3:
            self.prof = hou.perfMon.startProfile("coupled", hou.PerfMonRecordOptions(thread_stats=True))
        if self.bench and k == 13:
            self.prof.stop()
            self.prof.exportAsCSV(str(Path("profile.csv").absolute()))


if __name__ == "__main__":
    trial = Coupled(sys.argv[1], int(sys.argv[2]))
    run("strong_dense", trial)
    np.save("acceleration.npy", trial.samples)
