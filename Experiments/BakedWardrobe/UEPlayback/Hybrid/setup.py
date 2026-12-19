"""Choose collision faces from the recorded skin, in the same vertex numbering as UE1.0."""

from pathlib import Path
import sys
import numpy as np
from support import write_support
from bands import rows

src, p0, room = map(Path, sys.argv[1:4])
dense = "--dense" in sys.argv
g = np.load(src / "W49.npz")
h = rows(g)
assert np.all(np.isfinite(h))
print(*write_support(src, p0, room, "W49", h - 180, 40, dense))
