"""Where does Tee-A01 approach the chest? Matched anatomical zones and undeformed material points."""

import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import torch
from model import norm, table
from shape import Probe

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / p) for p in ("ChestResponse", "../PPFTee")]
from measure_response import surface_change


def evaluate(src, case):
    k = case[0]
    d = Path(case)
    source = np.load(src / k / "input.npz")
    reference = np.load(src / "S/input.npz")["body"][0]
    tri = source["tri"].astype("i")
    probe = Probe(Path.cwd(), SimpleNamespace(tri=tri))
    r = np.load(d / "trajectory.npz")
    ids, free = r["ids"], r["free"]
    z = reference[ids, 2]
    zones = {
        "all": free,
        "upper": free & (z > 0.29),
        "middle": free & (z >= 0.225) & (z <= 0.29),
        "lower": free & (z < 0.225),
    }
    target = (
        np.load(k + ("_bare_six" if "six" in case else "_bare") + "/trajectory.npz")["skin"][42:].astype(
            float
        )
        * 100
    )
    skin = r["skin"].astype(float) * 100
    tee = r["shirt"].astype(float) * 100
    assert tee.shape[1] == 1615
    patch = np.load(d / "shell.npz")["faces"][:680]
    assert patch.max() < len(ids)
    rows = []
    for i in (30, 75, 120, 165, 210):
        s = skin[i]
        p, _ = probe.planes(tee[i], torch.from_numpy(s))
        distance = norm(s - p.numpy()) * 10
        delta = (s - target[i]) * 10
        swept = surface_change(target[i, patch], s[patch])
        for label, mask in zones.items():
            rows.append(
                dict(
                    case=case,
                    phase=i - 30,
                    zone=label,
                    n=int(mask.sum()),
                    near4=int((distance[mask] <= 4).sum()),
                    minimum=distance[mask].min(),
                    median=np.median(distance[mask]),
                    z_median=np.median(delta[mask, 2]),
                    inward_max=delta[mask, 1].max(),
                    inward_median=np.median(delta[mask, 1]),
                    **(swept if label == "all" else {}),
                )
            )
    return rows


if __name__ == "__main__":
    values = []
    for k in sys.argv[2:]:
        if "bare" not in k and "hard" not in k:
            values.extend(evaluate(Path(sys.argv[1]), k))
    table(
        Path("contact.csv"),
        [
            {k: round(float(v), 5) if isinstance(v, (float, np.floating)) else v for k, v in r.items()}
            for r in values
        ],
    )
