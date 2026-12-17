"""Split each G1 face in four, retaining its local thread axes and original vertex IDs."""
import numpy as np


def split(data, g):
    tri = data['tri']
    edges = np.stack((tri, np.roll(tri, -1, axis=1)), axis=2).reshape(-1, 2)
    unique, inv = np.unique(np.sort(edges, axis=1), axis=0, return_inverse=True)
    ab, bc, ca = inv.reshape(-1, 3).T + len(data['rest'])
    a, b, c = tri.T
    refined = np.stack([[a, ab, ca], [ab, b, bc], [ca, bc, c], [ab, bc, ca]], axis=-1)
    faces = np.ascontiguousarray(refined.transpose(1, 2, 0).reshape(-1, 3), dtype="i")
    uv = g['rest_uv_cm'].astype(float)
    mids = (uv+np.roll(uv, -1, axis=1))/2
    local = np.concatenate([uv, mids], axis=1)[:, [[0,3,5],[3,1,4],[5,4,2],[3,4,5]]]
    local -= local[:, :, :1]
    assert (np.linalg.det(local[:, :, 1:]) > 0).all()
    np.testing.assert_allclose(np.linalg.det(local[:, :, 1:]).sum(1), np.linalg.det(uv[:, 1:]))
    def extend(points):
        return np.vstack([points, points[unique].mean(1)])
    result = dict(data, tri=faces, rest=extend(data['rest']), start=extend(data['start']))
    pattern = dict(g, faces=faces, form_cm=extend(g['form_cm']), rest_uv_cm=local.reshape(-1, 3, 2))
    return result, pattern
