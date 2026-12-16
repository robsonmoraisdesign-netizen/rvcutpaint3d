"""Editable 3D colour interfaces extracted directly from mesh connectivity."""

import numpy as np

from core import MAX_SURFACE_NODES, edgekeys


def _interfaces(faces, slots):
    """Per colour, separate interfaces from the physical rims of an open mesh."""
    keys = edgekeys(faces)
    order = np.argsort(keys)
    edges = keys[order]
    labels = slots[order % len(faces)]
    del keys, order

    # Retain every distinct colour for edges shared by three or more facets.
    # A boundary can occur with an even number of incident facets of that colour.
    starts = np.r_[0, np.flatnonzero(edges[1:] != edges[:-1]) + 1]
    degree = np.diff(starts, append=len(edges))
    rim = degree == 1
    mixed = np.minimum.reduceat(labels, starts) != np.maximum.reduceat(labels, starts)
    outer = starts[rim]
    inner = np.repeat(mixed, degree)
    return edges[inner], labels[inner], edges[outer], labels[outer]


def _chains(keys):
    """Trace each edge once. Never guess which branch to follow at junctions."""
    graph = {}
    for a, b in zip((keys >> 32).tolist(), (keys & 0xFFFFFFFF).tolist()):
        if a != b:
            graph.setdefault(a, []).append(b)
            graph.setdefault(b, []).append(a)
    junctions = {a for a, adj in graph.items() if len(adj) != 2}
    # Visit endpoints and junctions first. The remaining components are rings.
    for start in [*sorted(junctions), *graph]:
        while graph[start]:
            chain = [start]
            a = start
            while True:
                b = graph[a].pop()
                graph[b].remove(a)
                if b == start:
                    yield chain, True
                    break
                chain.append(b)
                if b in junctions:
                    yield chain, False
                    break
                a = b


def _simplify(p, closed, tol):
    """Douglas-Peucker in 3D with fixed endpoints and an explicit ring split."""
    if len(p) <= 3:
        return p
    if closed:
        far = int(np.argmax(np.sum((p - p[0]) ** 2, axis=1)))
        p = np.vstack((p, p[0]))
        stack = [(0, far), (far, len(p) - 1)]
        keep = {0, far}
    else:
        stack = [(0, len(p) - 1)]
        keep = {0, len(p) - 1}
    while stack:
        a, b = stack.pop()
        if b - a < 2:
            continue
        v = p[b] - p[a]
        q = p[a + 1 : b] - p[a]
        projection = np.clip(q @ v / max(v @ v, 1e-30), 0, 1)
        diff = q - projection[:, None] * v
        d2 = np.einsum("ij,ij->i", diff, diff)
        j = int(d2.argmax())
        if d2[j] > tol * tol:
            j += a + 1
            keep.add(j)
            stack.extend(((a, j), (j, b)))
    if closed and len(keep) < 3:
        return p[:-1]
    return p[sorted(keep)]


def _controls(p, closed):
    """Smooth ordinary turns with a shared tangent, preserving sharp corners."""
    nodes = np.repeat(p[:, None, :], 3, axis=1)
    if len(p) < 3:
        return nodes
    a = p - np.roll(p, 1, axis=0)
    b = np.roll(p, -1, axis=0) - p
    u = np.linalg.norm(a, axis=1)
    v = np.linalg.norm(b, axis=1)
    smooth = (a * b).sum(1) > 0.55 * u * v
    if not closed:
        smooth[[0, -1]] = False
    tangent = a / np.maximum(u[:, None], 1e-15) + b / np.maximum(v[:, None], 1e-15)
    tangent /= np.maximum(np.linalg.norm(tangent, axis=1)[:, None], 1e-15)
    handles = tangent * (np.minimum(u, v) / 3)[:, None]
    nodes[smooth, 1] -= handles[smooth]
    nodes[smooth, 2] += handles[smooth]
    return nodes


def _document(m, inner, outer, budget):
    paths = []
    closed = []
    for keys in (np.unique(inner), outer):
        # Every incident branch at a junction must contribute an anchor.
        # Reject highly fragmented masks before building a large Python graph.
        if len(keys) > budget // 2:
            _, counts = np.unique(
                np.r_[keys >> 32, keys & 0xFFFFFFFF], return_counts=True
            )
            if counts[counts != 2].sum() > 2 * budget:
                raise ValueError("Bordas muito fragmentadas. Selecione menos cores.")
        for ids, ring in _chains(keys):
            p = m.p[ids].astype(float)
            if len(p) > 1:
                p = p[np.r_[True, np.any(p[:-1] != p[1:], axis=1)]]
            if ring and np.array_equal(p[-1], p[0]):
                p = p[:-1]
            if len(p) < (3 if ring else 2):
                continue
            # Use a local bound so small islands survive on very large models.
            tol = min(m.size / 650, np.ptp(p, axis=0).max() / 75, 0.25)
            anchors = _simplify(p, ring, tol)
            budget -= len(anchors)
            if budget < 0:
                raise ValueError(
                    "Contornos com mais de 500.000 nós. Selecione menos cores."
                )
            paths.append(_controls(anchors, ring).tolist())
            closed.append(ring)
    return {"kind": "surface", "paths": paths, "closed": closed}, budget


def extract(m, mask):
    """Return absolute anchor, incoming and outgoing handle coordinates in mm."""
    mask = np.asarray(mask, dtype=bool)
    if mask.shape != (len(m.f),):
        raise ValueError("Máscara incompatível com o modelo.")
    if not mask.any():
        return {"kind": "surface", "paths": [], "closed": []}
    inner, labels, outer, rim_labels = _interfaces(m.f, mask)
    return _document(m, inner[labels], outer[rim_labels], MAX_SURFACE_NODES)[0]


def extract_all(m, slots=None):
    """Trace visible colour slots in one sort, including back and inside faces."""
    colors = m.slots()
    inner, labels, outer, rim_labels = _interfaces(m.f, colors)
    wanted = set(np.unique(colors).tolist())
    if slots is not None:
        wanted.intersection_update(slots)
    docs = {}
    budget = MAX_SURFACE_NODES

    def add(owners, edges, rims):
        nonlocal budget
        owners = wanted.intersection(owners)
        if not owners:
            return
        # A single simplification per interface prevents mismatched handles at junctions.
        doc, remaining = _document(m, edges, rims, budget)
        budget -= (budget - remaining) * len(owners)
        if budget < 0:
            raise ValueError("Mais de 500.000 nós de contorno.")
        if doc["paths"]:
            for slot in sorted(owners):
                target = docs.setdefault(
                    slot, dict(kind="surface", paths=[], closed=[])
                )
                target["paths"].extend(doc["paths"])
                target["closed"].extend(doc["closed"])

    if len(inner):
        starts = np.r_[0, np.flatnonzero(inner[1:] != inner[:-1]) + 1]
        degree = np.diff(starts, append=len(inner))
        groups = {}
        for j in np.flatnonzero(degree != 2):
            i = starts[j]
            owners = tuple(sorted(set(labels[i : i + degree[j]].tolist())))
            groups.setdefault(owners, []).append(inner[i])
        i = starts[degree == 2]
        if len(i):
            pair = np.sort(
                np.stack((labels[i], labels[i + 1]), 1).astype("int64"), axis=1
            )
            keys = (pair[:, 0] << 32) | pair[:, 1]
            order = np.argsort(keys)
            for g in np.split(order, np.flatnonzero(np.diff(keys[order])) + 1):
                owners = tuple(pair[g[0]].tolist())
                edges = inner[i[g]]
                if owners in groups:
                    edges = np.concatenate(
                        [edges, np.asarray(groups.pop(owners), dtype=inner.dtype)]
                    )
                add(owners, edges, outer[:0])
        for owners, keys in groups.items():
            add(owners, np.asarray(keys, dtype=inner.dtype), outer[:0])
    for slot in sorted(wanted):
        add([slot], inner[:0], outer[rim_labels == slot])
    return docs
