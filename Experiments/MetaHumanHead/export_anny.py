"""Export Anny women A-E for MetaHuman From Custom Mesh, Body Only mode.

Usage: export_anny.py OUT_DIR [PROFILE ...]

For every profile the script writes
  Anny_<P>_Body.glb  metres, glTF axes (Y up, front +Z); primary file for Unreal
  Anny_<P>_Body.obj  the same surface in centimetres with the same axes
  Anny_<P>_rig.npz   the full Anny rest data in the Anny frame for later steps
and manifest.json with the measures and checks.

The figure stands on the floor (lowest point at height 0), centred left-right.
The pose is Anny's own rest pose. It is already an A-pose: the upper arms point
about 48 degrees below horizontal. Nothing is re-posed, so no skinning error
enters the shape that MetaHuman conforms to. Only the body skin goes out: the
separate eyeballs and the mouth interior are dropped, because From Custom Mesh
wants one connected surface.
"""
import json
import sys
from importlib.metadata import version
from pathlib import Path

import anny
import numpy as np
import torch
from anny.shape_distribution import SimpleShapeDistribution

sys.path.insert(0, str(Path(__file__).parent))
import meshtools as mt  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
WOMEN = ROOT / "Experiments/Anny/women.json"


def profile_rest(model, measure, age, style):
    """Same phenotype and height fit as Automation/anny-women.py."""
    params = dict(age=age, gender=1.)
    params.update((k, style[k]) for k in ("weight", "muscle", "proportions", "cupsize", "firmness"))
    local = style["local_changes"]

    def compute(h):
        return model(phenotype_kwargs={**params, "height": h}, local_changes_kwargs=local)

    low, high = (float(measure.height(compute(t)["rest_vertices"])) * 100 for t in (0., 1.))
    params["height"] = (style["height_cm"] - low) / (high - low)
    assert 0 < params["height"] < 1
    data = compute(params["height"])
    return params, data


def main(out, selected):
    torch.set_grad_enabled(False)
    torch.set_num_threads(4)
    model = anny.Anny(rig="anny", topology="anny", skinning_method="lbs",
                      phenotypes="all", local_changes="default").float()
    measure = anny.Anthropometry(model)
    mapping = SimpleShapeDistribution(model).morphological_age_mapping
    age = float(mapping.morphological_to_anny_age(torch.tensor([25.])))
    faces = model.faces.numpy()
    labels = list(model.bone_labels)
    config = json.loads(WOMEN.read_text())
    profiles = selected or list(config["profiles"])
    manifest = dict(anny=version("anny"), morphological_age=25, frame=dict(
        rig_npz="Anny: metres, Z up, front -Y, own left +X, origin near the pelvis. "
                "glb/obj = rig + floor_offset_m, so the feet stand at height 0.",
        glb="glTF: metres, Y up, front +Z (x, y, z)_glTF = (x, z, -y)_Anny",
        obj="as glb, centimetres"), profiles={})
    for name in profiles:
        style = config["profiles"][name]
        params, data = profile_rest(model, measure, age, style)
        v = data["rest_vertices"][0].numpy().astype(float)
        heads = data["rest_bone_heads"][0].numpy().astype(float)
        poses = data["rest_bone_poses"][0].numpy().astype(float)
        height = float(np.ptp(v[:, 2]) * 100)
        assert abs(height - style["height_cm"]) < .05, height
        label = mt.components(len(v), faces)
        body_root = np.bincount(label).argmax()
        keep_faces = label[faces[:, 0]] == body_root
        bv, bf, used = mt.compact(v, faces, keep_faces)
        loops = mt.boundary_loops(bf)
        if loops:
            raise ValueError(f"{name}: body skin is not closed ({len(loops)} holes)")
        normals = mt.vertex_normals(bv, bf)
        # Stand on the floor like the MetaHuman template: lowest skin point at height 0.
        floor = np.array([0., 0., -bv[:, 2].min()])
        gv, gn = (bv + floor) @ mt.ANNY_TO_GLTF.T, normals @ mt.ANNY_TO_GLTF.T
        stem = f"Anny_{name}_Body"
        mt.write_glb(out / f"{stem}.glb", gv, bf, gn, name=stem)
        mt.write_obj(out / f"{stem}.obj", gv, bf, gn, scale=100.,
                     comment=f"{stem}: Anny {version('anny')}, profile {name}, rest A-pose\n"
                             "centimetres, Y up, front +Z")
        rv, rf = mt.read_glb(out / f"{stem}.glb")
        glb_error = float(np.abs(rv - gv).max())
        assert glb_error < 1e-6 and np.array_equal(rf, bf)
        arm = heads[labels.index("lowerarm01.L")] - heads[labels.index("upperarm01.L")]
        arm_deg = float(np.degrees(np.arctan2(-arm[2], np.hypot(arm[0], arm[1]))))
        np.savez_compressed(out / f"Anny_{name}_rig.npz", vertices_m=v, faces=faces,
                            body_vertices=used, body_faces=bf, bone_labels=np.array(labels),
                            bone_parents=np.array(model.bone_parents), bone_heads_m=heads,
                            rest_bone_poses_m=poses, floor_offset_m=floor, weights=model.vertex_bone_weights.numpy(),
                            indices=model.vertex_bone_indices.numpy(), uv=model.texture_coordinates.numpy(),
                            uv_faces=model.face_texture_coordinate_indices.numpy())
        manifest["profiles"][name] = dict(
            description=style["description"], phenotype_kwargs=params, local_changes_kwargs=style["local_changes"],
            height_cm=round(height, 2), body_vertices=len(bv), body_triangles=len(bf),
            dropped_vertices=int(len(v) - len(bv)), floor_offset_m=floor.round(6).tolist(), upper_arm_below_horizontal_deg=round(arm_deg, 1),
            glb_readback_max_error_m=glb_error)
        print(name, manifest["profiles"][name], flush=True)
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2:])
