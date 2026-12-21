"""Mesh helpers shared by the Anny + MetaHuman head scripts. Pure NumPy.

Works both in .venv-anny and inside Blender's Python, so the geometry can be
checked without Blender and the Blender script stays thin.
"""
import json
import struct
from pathlib import Path

import numpy as np


def vertex_normals(v, f):
    """Area-weighted unit vertex normals."""
    n = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
    out = np.zeros_like(v)
    for k in range(3):
        np.add.at(out, f[:, k], n)
    length = np.linalg.norm(out, axis=1, keepdims=True)
    return out / np.where(length > 0, length, 1)


def face_normals(v, f):
    n = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-30)


def components(n, f):
    """Connected component label of every vertex (union-find over faces)."""
    parent = np.arange(n)

    def find(i):
        root = i
        while parent[root] != root:
            root = parent[root]
        while parent[i] != root:
            parent[i], i = root, parent[i]
        return root

    for a, b, c in f:
        ra, rb, rc = find(a), find(b), find(c)
        parent[rb] = ra
        parent[find(rc)] = ra
    return np.array([find(i) for i in range(n)])


def boundary_loops(f):
    """Closed loops of edges used by exactly one triangle, as ordered vertex lists.

    Loops follow the triangle winding, so every loop of a consistently
    oriented open mesh runs the same way around its hole.
    """
    directed = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
    key = np.sort(directed, axis=1)
    _, inverse, counts = np.unique(key, axis=0, return_inverse=True, return_counts=True)
    border = directed[counts[inverse.ravel()] == 1]
    following = {}
    for a, b in border:
        if a in following:
            raise ValueError(f"Vertex {a} starts two boundary edges (non-manifold border)")
        following[int(a)] = int(b)
    loops, seen = [], set()
    for start in following:
        if start in seen:
            continue
        loop, i = [], start
        while i not in seen:
            seen.add(i)
            loop.append(i)
            i = following[i]
        if i != start:
            raise ValueError("Open boundary chain")
        loops.append(np.array(loop))
    return loops


def compact(v, f, keep_faces):
    """Drop faces and unused vertices. Returns new arrays and the old index of each vertex."""
    f = f[keep_faces]
    used = np.unique(f)
    remap = -np.ones(len(v), int)
    remap[used] = np.arange(len(used))
    return v[used], remap[f], used


def write_obj(path, v, f, normals=None, scale=1.0, comment=""):
    with open(path, "w") as out:
        for line in comment.splitlines():
            out.write(f"# {line}\n")
        np.savetxt(out, v * scale, fmt="v %.6f %.6f %.6f")
        if normals is not None:
            np.savetxt(out, normals, fmt="vn %.6f %.6f %.6f")
            np.savetxt(out, np.repeat(f + 1, 2, axis=1), fmt="f %d//%d %d//%d %d//%d")
        else:
            np.savetxt(out, f + 1, fmt="f %d %d %d")


def read_obj(path):
    v, f = [], []
    for line in open(path):
        if line.startswith("v "):
            v.append([float(x) for x in line.split()[1:4]])
        elif line.startswith("f "):
            idx = [int(t.split("/")[0]) - 1 for t in line.split()[1:]]
            for k in range(1, len(idx) - 1):
                f.append([idx[0], idx[k], idx[k + 1]])
    return np.array(v, float), np.array(f, int)


def write_glb(path, v, f, normals, name="Anny"):
    """Minimal glTF 2.0 binary: one mesh, positions, normals and indices, metres, Y up."""
    pos = np.ascontiguousarray(v, "<f4")
    nor = np.ascontiguousarray(normals, "<f4")
    ind = np.ascontiguousarray(f.ravel(), "<u4")
    blobs = [pos.tobytes(), nor.tobytes(), ind.tobytes()]
    offsets, binary = [], b""
    for blob in blobs:
        offsets.append(len(binary))
        binary += blob + b"\0" * (-len(blob) % 4)
    gltf = {
        "asset": {"version": "2.0", "generator": "TRP MetaHumanHead export_anny.py"},
        "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0, "name": name}],
        "meshes": [{"name": name, "primitives": [{"attributes": {"POSITION": 0, "NORMAL": 1}, "indices": 2}]}],
        "buffers": [{"byteLength": len(binary)}],
        "bufferViews": [
            {"buffer": 0, "byteOffset": offsets[0], "byteLength": len(blobs[0]), "target": 34962},
            {"buffer": 0, "byteOffset": offsets[1], "byteLength": len(blobs[1]), "target": 34962},
            {"buffer": 0, "byteOffset": offsets[2], "byteLength": len(blobs[2]), "target": 34963}],
        "accessors": [
            {"bufferView": 0, "componentType": 5126, "count": len(pos), "type": "VEC3",
             "min": pos.min(0).tolist(), "max": pos.max(0).tolist()},
            {"bufferView": 1, "componentType": 5126, "count": len(nor), "type": "VEC3"},
            {"bufferView": 2, "componentType": 5125, "count": len(ind), "type": "SCALAR"}],
    }
    text = json.dumps(gltf, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    body = struct.pack("<II", len(text), 0x4E4F534A) + text + struct.pack("<II", len(binary), 0x004E4942) + binary
    Path(path).write_bytes(struct.pack("<III", 0x46546C67, 2, 12 + len(body)) + body)


def read_glb(path):
    """Read back positions and indices of the first primitive written by write_glb."""
    data = Path(path).read_bytes()
    magic, version, length = struct.unpack_from("<III", data)
    assert magic == 0x46546C67 and version == 2 and length == len(data)
    size, kind = struct.unpack_from("<II", data, 12)
    gltf = json.loads(data[20:20 + size])
    binary = data[20 + size + 8:]
    prim = gltf["meshes"][0]["primitives"][0]

    def accessor(i, dtype, width):
        acc = gltf["accessors"][i]
        view = gltf["bufferViews"][acc["bufferView"]]
        raw = np.frombuffer(binary, dtype, acc["count"] * width, view.get("byteOffset", 0))
        return raw.reshape(-1, width) if width > 1 else raw

    v = accessor(prim["attributes"]["POSITION"], "<f4", 3).astype(float)
    f = accessor(prim["indices"], "<u4", 1).astype(int).reshape(-1, 3)
    return v, f


# Anny native frame (metres, Z up, front -Y, own left +X) equals the Blender scene
# frame after a glTF import. glTF itself is Y up with the front towards +Z.
ANNY_TO_GLTF = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]], float)
