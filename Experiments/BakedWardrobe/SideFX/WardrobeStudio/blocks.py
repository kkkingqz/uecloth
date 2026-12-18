"""Delta-coded positions. Store identical blocks only once across clips."""

import gzip
import hashlib
import json
from pathlib import Path
import numpy as np


class BlockWriter:
    def __init__(self, out, name):
        self.out = Path(out)
        self.name = name
        self.index = {}
        self.out.mkdir(exist_ok=True)

    def store(self, key, block):
        digest = hashlib.sha256(block).hexdigest()
        path = self.out / digest
        if not path.exists():
            path.write_bytes(block)
        self.index[key] = digest

    def add(self, key, a, kind):
        x = np.ascontiguousarray(a, dtype="<" + kind)
        self.store(key, gzip.compress(x.tobytes(), compresslevel=3, mtime=0))

    def motion(self, key, x):
        quantized = np.rint(x * 20)
        assert np.isfinite(x).all() and abs(quantized).max() < 32767
        values = quantized.astype("<i2")
        values[1:] = np.diff(values, axis=0)
        self.add(key, values.reshape(-1).view("u1").reshape(-1, 2).T, "u1")

    def save(self, **meta):
        (self.out / (self.name + ".json")).write_text(
            json.dumps(dict(**meta, blocks=self.index), separators=(",", ":"))
        )
