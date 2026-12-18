"""Paired pressure, vertical excitation and skirt retention tests on dense Anny S."""

import json
import os
import sys
from pathlib import Path

import hou
import numpy as np

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent / "DenseCompression"))
from simulate_press import Test, code, geometry, reserve, rig, run, yup
from textile import sheet

# isort: split
from partition import split
from skirt import AROUND, OPENING, skirt


class Contact(Test):
    def __init__(self, name):
        super().__init__(name, False)
        self.settled_start = name in OPENING
        self.pressure_count = 3 if name.startswith("split") else 1
        self.pulse = name in ("pulse", "weighted") or self.settled_start

    def partition(self, x, t, m):
        if self.case.startswith(("split", "rim")):
            return split(x, t, m, self.pressure_count == 3)
        return x, t, m

    def garment(self):
        if self.settled_start:
            return skirt(self.case)
        return sheet("front" if self.case.endswith("front") else "strip")

    def colliders(self):
        if not self.settled_start:
            return super().colliders()
        f = rig["faces"]
        p = rig["vertices_cm"] * 0.01
        pick = (rig["mobility"][f] == 0).all(1) & (p[f, 2].min(1) < 0.2)
        ids, index = np.unique(f[pick], return_inverse=True)
        v = np.vstack([reserve["v"] * 0.001, p[ids]])
        tri = np.vstack([reserve["f"], index.reshape(-1, 3) + len(reserve["v"])])
        hou.session.colliders = geometry(yup(v), tri, np.zeros(len(v), bool))
        return code("rigid", "g.merge(hou.session.colliders)")

    def animate(self, inputs, settings, ids, t, x, fixed):
        if self.case == "smooth":
            settings.update(static_threshold=0.0, dynamic_scale=0.0, selffriction=0, friction=0)
        parts, targets, locked = super().animate(inputs, settings, ids, t, x, fixed)
        if self.case in ("light", "tape"):
            from solve import acquire

            start = len(x)
            edge = start + 5 * AROUND
            m = np.asarray(acquire(*parts[0]).pointFloatAttribValues("mass"))
            before = m[start:].copy()
            if self.case == "light":
                m[edge:] *= 0.2
                hou.session.light_panel = m.astype("f").tobytes()
                op = code(
                    "light_panel",
                    'g.setPointFloatAttribValuesFromString("mass",hou.session.light_panel)',
                    [parts[0]],
                )
                parts[0] = (op, 0)
            else:
                with np.load("garment.npz") as d:
                    rest = d["rest"][: 5 * AROUND].reshape(5, AROUND, 3)
                hou.session.link_lengths = (
                    np.linalg.norm(rest - np.roll(rest, -5, axis=1), axis=2).flatten().tolist()
                )
                op = code(
                    "longitudinal_tape",
                    f"""
base={start}
width={AROUND}
for c in g.prims():
    if c.attribValue("type")=="distance" and min(p.number() for p in c.points())>=base:
        attrs=[(a.name(),c.attribValue(a)) for a in g.primAttribs()]
        break
assert c.attribValue("stiffness")==1000.
points=g.points()
for i,d in enumerate(hou.session.link_lengths):
    line=g.createPolygon(is_closed=False)
    line.addVertex(points[base+i])
    line.addVertex(points[base+i//width*width+(i+5)%width])
    for key,value in attrs:
        if key in ("restlength","restlengthorig"):
            value=d
        line.setAttribValue(key,value)
    assert abs(line.attribValue("restlength")-d)<1e-6
""",
                    [parts[1]],
                )
                assert len(acquire(op).prims()) - len(acquire(*parts[1]).prims()) == 5 * AROUND
                parts[1] = (op, 0)
            after = np.asarray(acquire(*parts[0]).pointFloatAttribValues("mass"))[start:]
            np.testing.assert_allclose(after, m[start:], rtol=1e-6)
            Path("panel.json").write_text(
                json.dumps(
                    {
                        "links": 520 if self.case == "tape" else 0,
                        "original_g": before.sum() * 1000,
                        "total_g": after.sum() * 1000,
                    }
                )
            )
        if self.case in ("band", "firm"):
            # Change circumferential springs on the upper five rings only.
            # No seam point is fixed, no change to density, shape or rest lengths.
            from solve import acquire

            belt = code(
                "reinforced_band",
                f"""
base = {len(x)}
width = {AROUND}
edges = set()
for c in g.prims():
    if c.attribValue("type")!="distance":
        continue
    i,j=sorted(p.number()-base for p in c.points())
    if i<0 or j>=5*width or i//width != j//width:
        continue
    assert j-i in (1,width-1) and abs(c.attribValue("stiffness")-1000.)<0.01
    c.setAttribValue("stiffness",1000000.)
    assert c.attribValue("stiffness")==1000000.
    edges.add((i,j))
assert len(edges)==5*width,len(edges)
""",
                [parts[1]],
            )
            acquire(belt)
            parts[1] = (belt, 0)
            Path("reinforcement.json").write_text(
                json.dumps({"edges": 5 * AROUND, "stiffness": 1000000})
            )
        if not self.pulse:
            return parts, targets, locked
        # In the body frame, apply a common vertical acceleration to fabric and skin.
        # Only the added soft-tissue drive is scaled. Grips and all fixed points stay fixed.
        with np.load("../targets.npz") as track:
            root = list(rig["labels"]).index("root")
            mat = track["m"]
            pivot = rig["bone_heads_cm"][root] / 100
            pos = mat[:, root, :, :3] @ pivot + mat[:, root, :, 3] / 100
        from_frame = 86 if self.settled_start else 66
        accel = np.zeros(self.steps + 1)
        accel[from_frame + 1 : from_frame + 37] = (-np.diff(pos[:, 2], n=2) * 3600)[120:156]
        if self.settled_start:
            accel *= 0.35
        gain = np.zeros((len(locked), 3), "f")
        if not self.settled_start:
            source = (
                Path("../inertia") if self.case == "weighted" else Path(os.environ["MATERIAL"]) / "main"
            )
            with np.load(source / "drive.npz") as data:
                gain[: len(x), 0] = data["attrs"][:, 2]
                gain[: len(x), 1] = (
                    np.load(source / "inertia_factor.npy") if self.case == "weighted" else 1.0
                )
                expected = data["acc"][121:157, :, 2].T
                computed = (
                    np.clip(gain[: len(ids), 0, None] * accel[None, 67:103], -30, 30)
                    * gain[: len(ids), 1, None]
                )
                np.testing.assert_allclose(expected, computed, atol=5.0e-6)
        # x is the extra acceleration gain, y its multiplier after the safety limit.
        hou.session.contact_drive = gain.tobytes()
        src = code(
            "impulse_samples",
            """
g.addAttrib(hou.attribType.Point,'trp_pulse',(0.,0.,0.))
g.setPointFloatAttribValuesFromString('trp_pulse',hou.session.contact_drive)
""",
            [parts[0]],
        )
        parts[0] = (src, 0)
        self.begin = from_frame
        self.accel = accel
        self.n = len(x)
        self.observed = []
        np.savez("input.npz", common=accel, gain=gain, begin=from_frame, n=len(x))
        return parts, targets, locked

    def configure_solver(self, op):
        if not self.pulse:
            return
        path = op.node("dopnet1/forces")
        wrangle = path.createNode("popwrangle", "vertical_load")
        curve = ",".join(f"{x:.8f}" for x in self.accel)
        body = f"""
float a[]=array({curve});
float t=clamp(@Frame-1,0.0,{self.steps}.0);
int k=min(int(floor(t)),{self.steps - 1});
float l=a[k],r=a[k+1];
vector amp=v@trp_pulse;
l+=clamp(clamp(l*amp.x,-30.,30.)*amp.y,-30.,30.);
r+=clamp(clamp(r*amp.x,-30.,30.)*amp.y,-30.,30.);
f@load_y=lerp(l,r,t-k);
v@force+=set(0.,f@mass*f@load_y,0.);
"""
        wrangle.parm("snippet").set(body)
        path.node("FORCE").setInput(0, wrangle)
        Path("load.vfl").write_text(body)

    def record(self, geo):
        if self.pulse:
            values = (
                np.frombuffer(geo.pointFloatAttribValuesAsString("load_y"), "f")
                if geo.findPointAttrib("load_y")
                else np.zeros(geo.intrinsicValue("pointcount"), "f")
            )
            self.observed.append(values.copy())


if __name__ == "__main__":
    trial = Contact(sys.argv[1])
    run("strong_dense", trial)
    if trial.pulse:
        np.save("observed.npy", trial.observed)
