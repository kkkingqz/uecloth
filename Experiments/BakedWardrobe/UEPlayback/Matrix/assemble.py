"""Assemble a body only after validating all fifteen baked pairs and the SF7 identities."""

from pathlib import Path
import sys
import json
import numpy as np
from prepare import figure
from verify import verify
from catalog import catalog
from measure import measure, items


def assemble(root, p0, key):
    src = root / key
    out = root / "UE" / key
    room = out / "Room"
    assert figure(src) == key and key in ("B", "T")
    for code in items:
        current = np.load(src / (code + ".npz"))
        original = np.load(root / "S" / (code + ".npz"))
        assert current.files == original.files
        for attr in original.files:
            if attr != "start":
                np.testing.assert_array_equal(current[attr], original[attr])
        for block in range(3):
            assert (src / f"block{block}" / code / "bake.ok").is_file()
    if not (out / "bands.ok").is_file():
        measure(src, out)
        (out / "bands.ok").touch()
    if not (room / "wardrobe.txt").is_file():
        failed = json.loads(Path(__file__).with_name("fit.json").read_text()).get(key, {})
        overrides = json.loads(Path(__file__).with_name("zones.json").read_text()).get(key, {})
        catalog(src, p0, room, contact=out, failed=failed, overrides=overrides)
    for code in items:
        verify(src, room / code, code)
    assert (room / "wardrobe.txt").read_bytes() == (root / "Room/S/wardrobe.txt").read_bytes()
    link = root / "Room" / key
    if not link.exists():
        link.symlink_to(room.resolve(), target_is_directory=True)
    assert link.resolve() == room.resolve()
    entries = [
        k + "|Anny " + k for k in ("S", "B", "T") if (root / "Room" / k / "wardrobe.txt").exists()
    ]
    new = root / "Room/bodies.tmp"
    new.write_text("\n".join(entries) + "\n")
    new.replace(root / "Room/bodies.txt")


if __name__ == "__main__":
    assemble(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3])
