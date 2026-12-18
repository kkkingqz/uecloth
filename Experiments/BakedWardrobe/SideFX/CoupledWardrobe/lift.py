"""SF7 common pressure shell and Tee-A01 in a single Vellum solve, plus bare control."""

import sys
from pathlib import Path

import hou
import numpy as np

d = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(d / "MovingChambers"))
from trial_motion import Dense, Moving, run

# isort: split
from simulate import acquire, animated, code, constraints, geometry, node, yup
from tracks import rig


def tee(offset):
    data = np.load("../opened.npz")
    rest, start, faces = (data[k] for k in ("rest", "start", "f"))
    grip = np.zeros(len(start), bool)
    np.savez("garment.npz", grip=grip, rest=rest, f=faces, n=offset, start=start)
    hou.session.tee = geometry(yup(rest), faces, grip)
    # Same isotropic material as SF6.4. Placement and material lengths are distinct.
    shape = constraints(
        code("rest_shape", "g.merge(hou.session.tee)"),
        "tee",
        {
            "constrainttype": "cloth",
            "stretchtype": "distance",
            "bendtype": "angle",
            "domass": "calcvarying",
            "density": 0.17,
            "dothickness": "on",
            "thickness": 0.0015,
            "stretchstiffness": 1.0,
            "stretchstiffnessexp": "4",
            "stretchdampingratio": 0.001,
            "bendstiffness": 1.0,
            "bendstiffnessexp": "-4",
            "benddampingratio": 0.01,
        },
    )
    hou.session.opened = yup(start).tobytes()
    move = "g.setPointFloatAttribValuesFromString('P',hou.session.opened)"
    placed = code(
        "placed",
        move
        + """
g.addAttrib(hou.attribType.Point,'trp_region',(0.,0.,0.))
g.addAttrib(hou.attribType.Point,'trp_amp',0.)
g.addAttrib(hou.attribType.Point,'collisionignore','')
""",
        [(shape, 0)],
    )
    cons = code("placed_constraints", move, [(shape, 1)])
    return placed, cons, start, grip


class Lift(Moving):
    def __init__(self, case):
        super().__init__("common", "../lift_targets.npz")
        self.dressed = case == "tee"

    def partition(self, x, t, m):
        self.original = t.copy()
        self.rest_shell = x
        self.n = len(x)
        return x, t, m

    def colliders(self):
        # Cover neck, shoulders, armpits, hands and other non-simulated upper skin.
        # Do not put a second, undeformed collider under any mobile triangle.
        core = Dense.colliders(self)
        f = rig["faces"]
        mask = (rig["mobility"][f] == 0).all(1) & (rig["vertices_cm"][f, 2].max(1) > -10)
        ids, ix = np.unique(f[mask], return_inverse=True)
        pos = yup(self.p[:, ids])
        hou.session.upper = geometry(pos[0], ix.reshape(-1, 3), np.zeros(len(ids), bool))
        upper = animated("upper_pose", pos, (code("upper_rest", "g.merge(hou.session.upper)"), 0))
        return node("merge", "combined_collision", inputs=[(core, 0), (upper, 0)])

    def animate(self, inputs, settings, ids, t, x, fixed):
        settings.update(static_threshold=2.0, dynamic_scale=0.9)
        parts, target, locked = Dense.animate(self, inputs, settings, ids, t, x, fixed)
        if not self.dressed:
            return parts, target, locked
        n = len(locked)
        placed, cons, start, grip = tee(n)
        mix = node("merge", "skin_and_shirt", inputs=[parts[0], (placed, 0)])
        merged = node("merge", "all_constraints", inputs=[parts[1], (cons, 0)])
        hou.session.joint = acquire(merged).freeze()
        assert not merged.errors()
        for msg in merged.warnings():
            print("merge", msg, flush=True)
        # Check constraint indices and lengths after the merge. Only contact can link the layers.
        src = acquire(cons)
        rest = np.load("garment.npz")["rest"]
        total = len(src.prims())
        assert total == 9093
        for a, b in zip(src.prims(), hou.session.joint.prims()[-total:]):
            i = [p.number() for p in a.points()]
            assert [p.number() for p in b.points()] == [n + k for k in i]
            if a.attribValue("type") == "distance":
                d = np.linalg.norm(np.diff(rest[i], axis=0))
                assert abs(b.attribValue("restlength") - d) < 1e-6
        geo = acquire(mix)
        assert not any(geo.pointStringAttribValues("collisionignore")[n:])
        mass = np.asarray(geo.pointFloatAttribValues("mass"))[n:]
        assert (mass > 0).all() and abs(mass.sum() * 1000 - 70.86) < 0.02
        print("Free tee", len(mass), mass.sum() * 1000, total, flush=True)
        frozen = code("frozen_constraints", "g.merge(hou.session.joint)")
        aim = np.broadcast_to(yup(start), (len(target), len(start), 3))
        return [(mix, 0), (frozen, 0)], np.concatenate([target, aim], axis=1), np.r_[locked, grip]

    def record(self, geo):
        Dense.record(self, geo)
        assert self.samples[-1] == 0  # fixed pelvis, no synthetic lift
        if self.dressed:
            shirt = np.frombuffer(geo.pointFloatAttribValuesAsString("P"), "f").reshape(-1, 3)[self.n :]
            with open("bounds.csv", "a") as f:
                print(
                    len(self.samples) - 1,
                    shirt[:, 1].min() * 1000,
                    shirt[:, 1].max() * 1000,
                    sep=",",
                    file=f,
                )


if __name__ == "__main__":
    case = sys.argv[1]
    assert case in ("tee", "bare")
    trial = Lift(case)
    run("strong_dense", trial)
    np.save("acceleration.npy", trial.samples)
