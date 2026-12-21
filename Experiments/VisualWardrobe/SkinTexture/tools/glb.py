import numpy as np, pygltflib
def load(path):
    g = pygltflib.GLTF2().load(path); blob = g.binary_blob()
    p = g.meshes[0].primitives[0]
    def acc(i):
        a = g.accessors[i]; bv = g.bufferViews[a.bufferView]
        dt = {5126: np.float32, 5125: np.uint32, 5123: np.uint16}[a.componentType]
        n = {'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4}[a.type]
        off = (bv.byteOffset or 0) + (a.byteOffset or 0)
        stride = bv.byteStride or n*np.dtype(dt).itemsize
        raw = np.frombuffer(blob, dtype=np.uint8, count=stride*(a.count-1)+n*np.dtype(dt).itemsize, offset=off)
        arr = np.lib.stride_tricks.as_strided(raw.view(dt) if stride==n*np.dtype(dt).itemsize else raw, shape=(a.count,n), strides=(stride, np.dtype(dt).itemsize)) if stride==n*np.dtype(dt).itemsize else None
        if arr is None:
            arr = np.stack([np.frombuffer(blob, dt, n, off+i*stride) for i in range(a.count)])
        return np.array(arr).reshape(a.count, n) if n>1 else np.array(arr).reshape(-1)
    at = p.attributes
    return dict(V=acc(at.POSITION).astype(np.float64), N=acc(at.NORMAL).astype(np.float64),
                T=acc(at.TANGENT).astype(np.float64), UV=acc(at.TEXCOORD_0).astype(np.float64),
                F=acc(p.indices).reshape(-1,3).astype(np.int64))
