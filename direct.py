"""Interactive surface curves. Anchors and both handles live in model coordinates."""

import numpy as np
from PySide6.QtCore import Qt, QPointF, QLineF
from PySide6.QtGui import QColor, QPen
from painting import polygon_test, Picker, _refine_near
from scipy.spatial import cKDTree
from core import Mark

MIME = "application/x-rv-color"


def slot_from(event, count):
    try:
        val = int(bytes(event.mimeData().data(MIME)))
        if 0 <= val < count:
            return val
    except (ValueError, OverflowError):
        pass


def sample(nodes, closed, steps=12):
    a, _, b = nodes.transpose(1, 0, 2)
    d, c, _ = np.roll(nodes, -1, axis=0).transpose(1, 0, 2)
    t = np.arange(steps)[None, :, None] / steps
    u = 1 - t
    points = (
        u**3 * a[:, None]
        + 3 * u * u * t * b[:, None]
        + 3 * u * t * t * c[:, None]
        + t**3 * d[:, None]
    )
    if not closed:
        points = points[:-1]
    return np.vstack((points.reshape(-1, 3), a[0 if closed else -1]))


def visible(view, xyz):
    pick = view.picker
    b = view.basis()
    arr = (xyz - view.m.center) * pick.scale
    hit = pick.cast(arr, b[:, 2], True)
    return (hit["primID"] < 0) | (
        hit["tfar"] >= 160 - max(view.factor() * 1.8 * pick.scale, 0.0003)
    )


def overlay(v, p):
    if not v.curves:
        return
    # Batch depth tests and cache the result until camera or geometry changes.
    key = (
        v.yaw,
        v.pitch,
        v.mag,
        *v.pan,
        v.width(),
        v.height(),
        id(v.curves),
        id(v.picker),
    )
    if v.cached_key != key:
        count = sum(map(len, v.curves))
        steps = 12 if count < 2500 else 4 if count < 30000 else 1
        lines = [sample(ns, cl, steps) for ns, cl in zip(v.curves, v.loop_flags)]
        xyz = np.concatenate(lines)
        xy = v.project(xyz)
        valid = visible(v, xyz)
        valid &= (
            (xy[:, 0] >= -10)
            & (xy[:, 1] >= -10)
            & (xy[:, 0] <= v.width() + 10)
            & (xy[:, 1] <= v.height() + 10)
        )
        ok = valid[1:] & valid[:-1]
        ok[np.cumsum(list(map(len, lines)))[:-1] - 1] = False
        v.segments = [QLineF(*xy[j], *xy[j + 1]) for j in np.flatnonzero(ok)]
        coords = []
        idx = 0
        v.handles = {}
        occupied = set()
        for k, (ns, line) in enumerate(zip(v.curves, lines)):
            for j in np.flatnonzero(valid[idx : idx + len(ns) * steps : steps]):
                pt = xy[idx + j * steps]
                cell = tuple((pt / 12).astype(int))
                if cell in occupied and v.anchor != (k, j):
                    continue
                occupied.add(cell)
                v.handles[k, int(j)] = pt
                coords.append(QPointF(*pt))
            idx += len(line)
        v.dots = coords
        v.cached_key = key
    for color, width in [("#150E26", 3.6), ("#53FAD4", 1.7)]:
        p.setPen(QPen(QColor(color), width))
        if v.segments:
            p.drawLines(v.segments)
    p.setBrush(Qt.white)
    p.setPen(QPen(QColor("#231838"), 1.2))
    for pt in v.dots:
        p.drawEllipse(pt, 3.6, 3.6)
    if v.anchor in v.handles:
        k, j = v.anchor
        a, b, c = map(lambda xy: QPointF(*xy), v.project(v.curves[k][j]))
        for h in (b, c):
            p.setPen(QPen(QColor("#FFCC5F"), 1.6))
            p.drawLine(a, h)
            p.setPen(QPen(QColor("#38271C"), 1))
            p.setBrush(QColor("#FFCF68"))
            p.drawEllipse(h, 5, 5)
        p.setBrush(QColor("#58FAD0"))
        p.drawEllipse(a, 5, 5)


def set_curves(v, doc, show=True):
    v.curves = []
    v.loop_flags = []
    v.cached_key = None
    v.handles = {}
    v.anchor = None
    if show and doc and doc.get("kind") == "surface":
        v.curves = [np.array(r, float) for r in doc["paths"]]
        v.loop_flags = doc["closed"]
    v.update()


def grab(v, pos, shift):
    if v.anchor in v.handles:
        k, j = v.anchor
        pts = v.project(v.curves[k][j])
        for side in (1, 2):
            if (
                np.linalg.norm(pts[side] - pts[0]) > 5
                and np.linalg.norm(pts[side] - pos) < 8
            ):
                v.drag = ("control", k, j, side, v.curves[k].copy())
                return True
    if not v.handles:
        return False
    key = min(v.handles, key=lambda pair: np.linalg.norm(v.handles[pair] - pos))
    if np.linalg.norm(v.handles[key] - pos) > 8:
        return False
    v.anchor = key
    k, j = key
    v.drag = ("control", k, j, 3 if shift else 0, v.curves[k].copy())
    v.update()
    return True


def move(v, pos):
    _, k, j, side, old = v.drag
    node = v.curves[k][j]
    if side == 0:
        hit = v.picker.hit(v.local(pos), v.basis())
        if hit is None:
            return
        node[:] = old[j] + (hit[1] - old[j, 0])
    else:
        delta = v.basis()[:, :2] @ (v.local(pos) - v.local(v.project(node[0])))
        if side == 3:
            node[1], node[2] = node[0] - delta, node[0] + delta
        else:
            node[side] = node[0] + delta
    v.cached_key = None
    v.update()


def update_mask(v, index, k, old, new):
    """Apply the swept strip only, preserving hidden and unrelated surface patches."""
    from surface_paths import extract
    from copy import copy

    m = v.m
    b = v.basis()
    closed = v.loop_flags[k]

    def proj(r):
        return (sample(r, closed, 18) - m.center) @ b[:, :2]

    a, c = map(proj, (old, new))
    # Cancel unchanged segments. Group each changed segment into its own swept patch.
    if len(new) > len(old):
        strips = []
    elif len(a) == len(c):
        changed = np.any(a != c, axis=1)
        js = np.flatnonzero(changed[1:] | changed[:-1])
        strips = [np.array([a[j], a[j + 1], c[j + 1], c[j]]) for j in js]
    else:
        strips = [np.vstack((a, c[::-1]))]

    def delta(uv):
        result = np.zeros(len(uv), bool)
        if not strips:
            return result
        bounds = np.vstack(strips)
        js = np.flatnonzero(((uv >= bounds.min(0)) & (uv <= bounds.max(0))).all(1))
        for patch in strips:
            result[js] ^= polygon_test(uv[js], patch)
        return result

    out = m
    if strips and len(m.f) < 2000000:
        tol = max(v.factor(), m.size / 6000)
        segments = c if len(a) != len(c) else c[np.unique(np.r_[js, js + 1])]
        out = _refine_near(m, b, cKDTree(segments), tol, 65000, rounds=7)
    if out is m:
        out = copy(m)
        out.layers = [copy(l) for l in m.layers]
    pick = v.picker if out is not m and out.f is m.f else Picker(out)
    ids = pick.project(b, delta) if strips else np.array([], dtype="i")
    target = out.layers[index]
    mask = target.mask(len(out.f))
    if len(ids):
        # Restrict the stroke to the depth neighbourhood of the edited curve.
        xyz = pick.centers[ids] / pick.scale
        both = np.vstack([sample(old, closed, 18), sample(new, closed, 18)]) - m.center
        distance = cKDTree(both).query(xyz)[0]
        reach = (
            max(4 * v.factor(), np.max(np.linalg.norm(new - old, axis=2)) * 1.6)
            if len(new) == len(old)
            else m.size
        )
        ids = ids[distance <= reach]
        if target.origin and len(ids):
            # Transfer the strip to/from the adjoining imported mask.
            removed = ids[mask[ids]]
            added = ids[~mask[ids]]
            affected = {}
            for i, other in enumerate(out.layers):
                if i == index or not other.origin:
                    continue
                om = other.mask(len(out.f))
                if om[added].any():
                    om[added] = False
                    affected[i] = om
            if len(removed):
                owners = np.full(len(out.f), -1, "i")
                for i, other in enumerate(out.layers):
                    if i != index and other.origin:
                        owners[other.mask(len(out.f))] = i
                candidates = np.flatnonzero(owners >= 0)
                if len(candidates):
                    nearest = cKDTree(pick.centers[candidates]).query(
                        pick.centers[removed]
                    )[1]
                    dest = owners[candidates[nearest]]
                    for i in np.unique(dest):
                        om = affected.get(i, out.layers[i].mask(len(out.f)))
                        om[removed[dest == i]] = True
                        affected[i] = om
                else:
                    ids = added
            for i, om in affected.items():
                other = out.layers[i]
                other.marks = [
                    Mark("Borda compartilhada", 0, np.flatnonzero(om).astype("i"))
                ]
                other.vector = extract(out, om)
        mask[ids] ^= True
        target.marks = [Mark("Curva 3D", 0, np.flatnonzero(mask).astype("i"))]
    doc = dict(target.vector)
    doc["paths"] = doc["paths"].copy()
    doc["paths"][k] = new.tolist()
    target.vector = doc
    return out


def insert(v, pos):
    best = None
    for k, (nodes, closed) in enumerate(zip(v.curves, v.loop_flags)):
        path = sample(nodes, closed, 32)
        d = np.linalg.norm(v.project(path) - pos, axis=1)
        j = int(d.argmin())
        if (
            d[j] < 9
            and j % 32
            and (best is None or d[j] < best[0])
            and visible(v, path[j : j + 1])[0]
        ):
            best = (d[j], k, j // 32, (j % 32) / 32)
    if best is None:
        return
    _, k, i, t = best
    old = v.curves[k]
    j = (i + 1) % len(old)
    a, b = old[i, 0], old[i, 2]
    c, d = old[j, 1], old[j, 0]
    s = 1 - t
    ab, bc, cd = s * a + t * b, s * b + t * c, s * c + t * d
    left, right = s * ab + t * bc, s * bc + t * cd
    new = old.copy()
    new[i, 2], new[j, 1] = ab, cd
    new = np.insert(new, i + 1, [s * left + t * right, left, right], axis=0)
    v.anchor = (k, i + 1)
    v.curve_edit.emit(k, old, new)


def drawn_path(v):
    """Preserve authored control points when a projected closed shape lies on the surface."""
    if (
        v.cut >= 0
        or v.multi
        or v.invert
        or v.through
        or v.tool not in (1, 2, 4, 5)
        or not v.nodes
    ):
        return
    if v.anchored:
        if v.review is not None:
            return
        return
    else:
        if v.tool == 4:
            a, b = v.nodes[0][0], v.nodes[-1][0]
            center = (a + b) / 2
            r = (b - a) / 2
            t = np.arange(8) * np.pi / 4
            pt = center + np.column_stack([np.cos(t), np.sin(t)]) * r
            tangent = (
                np.column_stack([-np.sin(t), np.cos(t)])
                * r
                * (4 / 3 * np.tan(np.pi / 16))
            )
        elif v.tool == 5:
            pt = v.points(v.nodes, True)[:-1]
            tangent = np.zeros_like(pt)
        else:
            pt = np.array([a for a, d, _ in v.nodes])
            tangent = np.array([d for a, d, _ in v.nodes])
        anchors = [v.picker.hit(p, v.plane) for p in pt]
        if any(a is None for a in anchors):
            return
        xyz = np.array([a[1] for a in anchors])
        delta = tangent @ v.plane[:, :2].T
        nodes = np.stack((xyz, xyz - delta, xyz + delta), axis=1)
        # Fit control depth to the surface tangent without disturbing the authored projection.
        for i, (p, t) in enumerate(zip(pt, tangent)):
            ahead = v.picker.hit(p + t * 0.1, v.plane)
            behind = v.picker.hit(p - t * 0.1, v.plane)
            if ahead and behind:
                handle = (ahead[1] - behind[1]) * 5
                nodes[i, 1] = xyz[i] - handle
                nodes[i, 2] = xyz[i] + handle
        # Long chords can run through a curved object. Fall back to the traced boundary there.
        samples = sample(nodes, True, 5)
        coords = (samples - v.m.center) @ v.plane[:, :2]
        for p, q in zip(coords, samples):
            hit = v.picker.hit(p, v.plane)
            if hit is None or np.linalg.norm(hit[1] - q) > 1.5 * v.factor():
                return
    return dict(kind="surface", paths=[nodes.tolist()], closed=[True])
