"""Replace Anny's neck and head bones with the MetaHuman ones.

The MetaHuman head mesh is skinned to MetaHuman joints. In Unreal it copies the
pose of the body bones that have the same names, in component space. So the
body skeleton must contain neck_01, neck_02 and head with exactly the rest
transforms of the head's own skeleton, and any other non-facial joint that the
head mesh uses (for example spine_05) as a helper bone that follows the
nearest Anny spine bone.

Anny has three neck bones (neck01, neck02, neck03) and head; MetaHuman has
neck_01, neck_02 and head. Neck weights are moved from four Anny bones to the
MetaHuman ones by where each bone sits along the neck: every vertex keeps its
position along the chain, measured from the lowest neck joint to the head
joint. Spine, clavicle and other weights stay as they are.

Matrices are 4x4, world rest transforms in the Anny frame (metres), with the
bone's Y axis along the bone (Blender and Anny convention).
"""
import numpy as np

ANNY_NECK = ["neck01", "neck02", "neck03", "head"]
MH_NECK = ["neck_01", "neck_02", "head"]


def _subtree(labels, parents, root):
    out, stack = set(), [labels.index(root)]
    while stack:
        i = stack.pop()
        out.add(i)
        stack.extend(np.flatnonzero(np.asarray(parents) == i).tolist())
    return out


def _chain_centres(points):
    """Arc-length position (0..1) of the middle of each segment of a joint chain."""
    seg = np.linalg.norm(np.diff(points, axis=0), axis=1)
    total = seg.sum()
    start = np.concatenate([[0.], np.cumsum(seg)[:-1]])
    return (start + seg / 2) / total


def _segment_distance(p, a, b):
    ab = b - a
    t = np.clip((p - a) @ ab / max(ab @ ab, 1e-12), 0, 1)
    return np.linalg.norm(p - (a + t * ab))


def rebuild(labels, parents, rest_m, mh, keep_vertex_weights=None):
    """Build the new skeleton.

    labels, parents, rest_m: Anny bones and world rest matrices.
    mh: {name: (4x4 world matrix, length)} for neck_01, neck_02, head and
        any helper joints the head mesh is skinned to (facial joints excluded).
    Returns dict(names, parents, matrices, lengths, kind, removed, remap) where
    remap(indices, weights) converts Anny weights to the new bone indices.
    """
    labels = list(labels)
    missing = [n for n in MH_NECK if n not in mh]
    if missing:
        raise ValueError(f"MetaHuman joints missing: {missing}")
    removed = set().union(*(_subtree(labels, parents, n) for n in ("neck01",)))
    kept = [i for i in range(len(labels)) if i not in removed]
    names = [labels[i] for i in kept]
    new_index = {old: k for k, old in enumerate(kept)}
    new_parents = [new_index.get(parents[i], -1) if parents[i] >= 0 else -1 for i in kept]
    matrices = [np.asarray(rest_m[i], float) for i in kept]
    heads = np.array([m[:3, 3] for m in rest_m])
    children = {i: np.flatnonzero(np.asarray(parents) == i) for i in range(len(labels))}
    lengths = []
    for i in kept:
        ch = [c for c in children[i] if c not in removed]
        lengths.append(float(np.linalg.norm(heads[ch[0]] - heads[i])) if ch else .05)
    kind = ["anny"] * len(kept)
    spine_top = parents[labels.index("neck01")]
    names += MH_NECK
    new_parents += [new_index[spine_top], len(kept), len(kept) + 1]
    for n in MH_NECK:
        matrices.append(np.asarray(mh[n][0], float))
        lengths.append(float(mh[n][1]))
        kind.append("metahuman")
    # Helper joints, e.g. spine_05: follow the closest kept Anny bone rigidly.
    for n, (m, length) in mh.items():
        if n in MH_NECK:
            continue
        p = np.asarray(m)[:3, 3]
        best, parent = np.inf, -1
        for i in kept:
            ch = [c for c in children[i] if c not in removed]
            tip = heads[ch[0]] if ch else heads[i]
            d = _segment_distance(p, heads[i], tip)
            if d < best:
                best, parent = d, new_index[i]
        names.append(n)
        new_parents.append(parent)
        matrices.append(np.asarray(m, float))
        lengths.append(float(length))
        kind.append("helper")
    anny_chain = heads[[labels.index(n) for n in ANNY_NECK]]
    mh_chain = np.array([np.asarray(mh[n][0])[:3, 3] for n in MH_NECK])
    anny_c = dict(zip(ANNY_NECK[:3], _chain_centres(anny_chain)))
    mh_c = _chain_centres(mh_chain)        # centres of neck_01 and neck_02
    centres = np.array([mh_c[0], mh_c[1], 1.])
    mh_ids = [names.index(n) for n in MH_NECK]

    def position(old):
        name = labels[old]
        return anny_c.get(name, 1.)        # head, eyes and anything above: top

    def remap(indices, weights):
        """indices, weights: (V, K) Anny influences -> (V, K2) new influences."""
        out_i, out_w = [], []
        for row_i, row_w in zip(indices, weights):
            acc = {}
            neck_w, neck_pos = 0., 0.
            for i, w in zip(row_i, row_w):
                if w <= 0:
                    continue
                if i in removed:
                    neck_w += w
                    neck_pos += w * position(i)
                else:
                    acc[new_index[i]] = acc.get(new_index[i], 0.) + w
            if neck_w > 0:
                u = neck_pos / neck_w
                share = np.interp(u, centres, [0, 1, 2])
                low = int(min(np.floor(share), 1))
                frac = share - low
                for k, w in ((low, 1 - frac), (low + 1, frac)):
                    if w > 0:
                        acc[mh_ids[k]] = acc.get(mh_ids[k], 0.) + neck_w * w
            total = sum(acc.values())
            out_i.append(list(acc))
            out_w.append([w / total for w in acc.values()])
        width = max(len(r) for r in out_i)
        I = np.zeros((len(out_i), width), int)
        W = np.zeros((len(out_i), width))
        for r, (ri, rw) in enumerate(zip(out_i, out_w)):
            I[r, :len(ri)], W[r, :len(rw)] = ri, rw
        return I, W

    return dict(names=names, parents=new_parents, matrices=np.array(matrices), lengths=np.array(lengths),
                kind=kind, removed=sorted(labels[i] for i in removed), remap=remap)


def combine_sources(src_idx, src_w, indices, weights):
    """Per-vertex Anny influences of output vertices that mix up to four input vertices."""
    n, k = len(src_idx), indices.shape[1]
    I = indices[src_idx].reshape(n, -1)
    W = (weights[src_idx] * src_w[:, :, None]).reshape(n, -1)
    out_i = np.zeros((n, 4 * k), int)
    out_w = np.zeros((n, 4 * k))
    for r in range(n):
        acc = {}
        for i, w in zip(I[r], W[r]):
            if w > 0:
                acc[int(i)] = acc.get(int(i), 0.) + float(w)
        out_i[r, :len(acc)] = list(acc)
        out_w[r, :len(acc)] = list(acc.values())
    width = max(1, int((out_w > 0).sum(1).max()))
    return out_i[:, :width], out_w[:, :width]


def limit(indices, weights, count=8):
    """Keep the strongest influences per vertex (Unreal default is 8) and renormalise."""
    order = np.argsort(-weights, axis=1)[:, :count]
    I = np.take_along_axis(indices, order, 1)
    W = np.take_along_axis(weights, order, 1)
    W /= W.sum(1, keepdims=True)
    return I, W
