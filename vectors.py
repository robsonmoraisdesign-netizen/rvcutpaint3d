"""Contornos Bézier no plano ortográfico. Somente diferenças visíveis viram marcas."""

import numpy as np
from scipy.ndimage import distance_transform_edt
from core import Layer, Mark
from painting import Picker, _refine_near, polygon_test
from scipy.spatial import cKDTree


def sample(picker, basis, pan, step, w, h):
    """Primeiro triângulo em cada pixel, sem ler iluminação ou cores da tela."""
    result = np.full((h, w), -1, "i")
    for y in range(0, h, 64):
        yy, xx = np.indices((min(h - y, 64), w))
        uv = (
            np.column_stack((xx.ravel() + 0.5 - w / 2, h / 2 - y - yy.ravel() - 0.5))
            * step
            + pan
        )
        ids = picker.cast((uv @ basis[:, :2].T * picker.scale).astype("f"), basis[:, 2])
        result[y : y + 64] = ids.reshape(-1, w)
    return result


def simplify(p, tol):
    # Douglas-Peucker com uma divisão inicial para o anel fechado.
    j = int(np.argmax(((p - p[0]) ** 2).sum(1)))
    p = np.vstack((p, p[0]))
    keep = {0, j}
    todo = [(0, j), (j, len(p) - 1)]
    while todo:
        i, k = todo.pop()
        if k <= i + 1:
            continue
        v = p[k] - p[i]
        a = p[i + 1 : k] - p[i]
        t = np.clip(a @ v / max(v @ v, 1e-15), 0, 1)
        d = ((a - t[:, None] * v) ** 2).sum(1)
        b = int(d.argmax())
        if d[b] > tol * tol:
            b += i + 1
            keep.add(b)
            todo.extend(((i, b), (b, k)))
    return p[sorted(keep)]


def trace(mask):
    mask = np.asarray(mask, bool)
    pad = np.pad(mask, 1)
    edges = {}
    total = 0
    for dy, dx in ((0, 1), (1, 0), (0, -1), (-1, 0)):
        # Clockwise outlines, opposite winding for holes.
        ys, xs = np.nonzero(mask & ~np.roll(pad, (-dy, -dx), (0, 1))[1:-1, 1:-1])
        total += len(xs)
        if total > 250000:
            raise ValueError("Muitas bordas. Aproxime a área de interesse.")
        for x, y in zip(xs.tolist(), ys.tolist()):
            start = (x + int(dx + dy > 0), y + int(dy - dx > 0))
            edges.setdefault(start, []).append((start[0] - dy, start[1] + dx))
    loops = []
    while edges:
        start = pt = next(reversed(edges))
        ring = []
        while True:
            choices = edges[pt]
            if len(choices) > 1 and ring:
                dx, dy = pt[0] - ring[-1][0], pt[1] - ring[-1][1]
                nxt = (pt[0] - dy, pt[1] + dx)
                if nxt in choices:
                    choices.remove(nxt)
                else:
                    nxt = choices.pop()
            else:
                nxt = choices.pop()
            if not choices:
                del edges[pt]
            ring.append(pt)
            pt = nxt
            if pt == start:
                break
        p = np.array(ring, float)
        p = np.roll(p, -np.lexsort((p[:, 0], p[:, 1]))[0], axis=0)
        q = simplify(p, 1.35)
        if len(q) < 3:
            q = simplify(p, 0.3)
        if len(q) < 3:
            continue
        nodes = np.repeat(q[:, None, :], 3, axis=1)
        a = q - np.roll(q, 1, axis=0)
        b = np.roll(q, -1, axis=0) - q
        u = np.linalg.norm(a, axis=1)
        v = np.linalg.norm(b, axis=1)
        smooth = (a * b).sum(1) > 0.55 * u * v
        tangent = (a + b) / np.maximum((u + v)[:, None], 1e-9)
        nodes[smooth, 1] -= (tangent * u[:, None] / 3)[smooth]
        nodes[smooth, 2] += (tangent * v[:, None] / 3)[smooth]
        loops.append(nodes)
        if len(loops) > 1500:
            raise ValueError("Muitas ilhas. Aproxime uma região menor.")
    if not loops:
        raise ValueError("Esta cor não aparece na vista. Gire ou aproxime o modelo.")
    return sorted(loops, key=lambda x: np.prod(np.ptp(x[:, 0], axis=0)), reverse=True)


def flatten(nodes):
    a, _, b = nodes.transpose(1, 0, 2)
    d, c, _ = np.roll(nodes, -1, axis=0).transpose(1, 0, 2)
    t = np.arange(16)[None, :, None] / 16
    u = 1 - t
    return (
        u**3 * a[:, None]
        + 3 * u * u * t * b[:, None]
        + 3 * u * t * t * c[:, None]
        + t**3 * d[:, None]
    ).reshape(-1, 2)


def validate(doc):
    try:
        w, h = doc["size"]
        pose = np.asarray(doc["basis"], float)
        pan = np.asarray(doc["pan"], float)
        step = float(doc["step"])
        if not (
            type(w) == type(h) == int
            and 1 <= w <= 8192
            and 1 <= h <= 8192
            and w * h <= 6000000
            and pose.shape == (3, 3)
            and np.allclose(pose.T @ pose, np.eye(3), atol=1e-6)
            and pan.shape == (2,)
            and np.all(np.abs(pan) < 1e10)
            and 0 < step < 1e8
        ):
            raise ValueError
        for key in ("source", "paths"):
            if not 1 <= len(doc[key]) <= 1500 or sum(map(len, doc[key])) > 24000:
                raise ValueError
            for ring in doc[key]:
                a = np.asarray(ring, float)
                if (
                    a.shape != (len(ring), 3, 2)
                    or len(a) < 3
                    or not np.all(np.abs(a) <= 8 * max(w, h))
                ):
                    raise ValueError
    except (IndexError, KeyError, ValueError, TypeError, OverflowError):
        raise ValueError("Contorno vetorial inválido ou muito complexo.")


def documents(v, slots):
    w, h = v.width(), v.height()
    if w * h > 6000000 or max(w, h) > 8192:
        raise ValueError("Reduza o tamanho da janela para vetorizar.")
    ids = sample(v.picker, v.basis(), v.pan, v.factor(), w, h)
    mapped = v.m.slots()[ids]
    result = {}
    for slot in slots:
        mask = (ids >= 0) & (mapped == slot)
        if mask.any():
            result[slot] = make_doc(v, w, h, mask)
    return result


def document(v, slot):
    result = documents(v, [slot])
    if not result:
        raise ValueError("Esta cor não aparece na vista. Gire ou aproxime o modelo.")
    return result[slot]


def make_doc(v, w, h, mask):
    paths = [x.tolist() for x in trace(mask)]
    doc = dict(
        size=[w, h],
        step=v.factor(),
        pan=v.pan.tolist(),
        basis=v.basis().tolist(),
        source=paths,
        paths=paths,
    )
    validate(doc)
    return doc


def apply(m, doc, slot, index=None):
    """Rebuild only this vector's correction, keeping the underlying layers intact."""
    from copy import copy

    validate(doc)
    if index is not None and m.layers[index].vector == doc:
        return m, index
    b = np.array(doc["basis"], float)
    pan = np.array(doc["pan"], float)
    step = float(doc["step"])
    w, h = doc["size"]
    origin = np.array([w, h]) / 2
    out = copy(m)
    out.layers = m.layers.copy()
    if index is None:
        index = len(out.layers)
    else:
        out.layers.pop(index)
    layer = Layer(f"Vetor · cor {slot + 1:02}", slot, vector=doc)
    if doc["source"] != doc["paths"]:

        def contours(key):
            return [
                (flatten(np.array(r)) - origin) * [step, -step] + pan for r in doc[key]
            ]

        old, new = contours("source"), contours("paths")
        # Equal islands cancel in the symmetric difference.
        pairs = [(a, c) for a, c in zip(old, new) if not np.array_equal(a, c)]
        delta = [v for pair in pairs for v in pair] + old[len(new) :] + new[len(old) :]

        def inside(uv, paths):
            mask = np.zeros(len(uv), bool)
            for path in paths:
                mask ^= polygon_test(uv, path)
            return mask

        if len(m.f) < 2000000:
            # Only sample cubic segments whose control points changed.
            previous = (
                doc["source"]
                if index == len(m.layers)
                else m.layers[index].vector["paths"]
            )
            samples = []
            total = 0
            tol = max(step, m.size / 6000)
            for i, path in enumerate(new):
                prior = flatten(np.array(previous[i])) if i < len(previous) else None
                changed = np.ones(len(path), bool)
                if prior is not None and len(prior) == len(path):
                    changed = (prior != path).any(1)
                for j in np.flatnonzero(changed | np.roll(changed, -1)):
                    a, c = path[j], path[(j + 1) % len(path)]
                    n = max(1, int(np.ceil(np.linalg.norm(c - a) / tol)))
                    total += n
                    if total > 160000:
                        raise ValueError("Edite menos nós de cada vez.")
                    samples.append(np.linspace(a, c, n, endpoint=False))
            if samples:
                out = _refine_near(
                    out, b, cKDTree(np.vstack(samples)), tol, 90000, rounds=8
                )
        picker = Picker(out)
        ids = picker.project(b, lambda uv: inside(uv, delta))
        if len(ids):
            uv = picker.centers[ids] @ b[:, :2] / picker.scale
            add = inside(uv, new)
            if add.any():
                layer.marks.append(Mark("Expandir borda", 0, ids[add]))
            slots = out.slots()
            cut = (~add) & (slots[ids] == slot)
            if cut.any():
                # Imported surfaces have no hidden paint. Extend their nearest visible neighbour.
                faces = sample(picker, b, pan, step, w, h)
                other = (faces >= 0) & (slots[faces] != slot)
                if not other.any():
                    raise ValueError(
                        "Aproxime outra cor na vista para preencher a área removida."
                    )
                near = distance_transform_edt(
                    ~other, return_distances=False, return_indices=True
                )
                x, y = (
                    np.clip(
                        (uv[cut] - pan) * [1 / step, -1 / step] + origin,
                        0,
                        [w - 1, h - 1],
                    )
                    .astype(int)
                    .T
                )
                colors = slots[faces[tuple(near[:, y, x])]]
                for s in np.unique(colors):
                    layer.under.append(
                        Mark("Repor vizinha", int(s), ids[cut][colors == s])
                    )
    if index < len(m.layers):
        layer.name = m.layers[index].name
        layer.visible = m.layers[index].visible
    out.layers.insert(index, layer)
    return out, index
