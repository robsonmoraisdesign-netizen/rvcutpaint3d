"""Interactive surface curves. Anchors and both handles live in model coordinates."""

import numpy as np
import native_masks
from painting import conform, curve_steps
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
    return np.vstack((points.reshape(-1, nodes.shape[-1]), a[0 if closed else -1]))


def visible(view, xyz, steps=1, lengths=None):
    pick = view.picker
    b = view.basis()
    arr = (xyz - view.m.center) * pick.scale
    hit = pick.cast(arr, b[:, 2], True)
    gap = (160 - hit["tfar"]) / pick.scale
    tol = max(view.factor() * 1.8, 0.0003 / pick.scale)
    touched = hit["primID"] >= 0
    valid = ~touched | (gap <= tol)
    if steps <= 1 or valid.all():
        return valid
    # A chord between two surface anchors can lie inside a convex part.
    # Bridge a shallow continuous arc, never a depth jump or a hidden anchor.
    gap[~touched] = 1e30
    offset = 0
    for count in lengths or [len(xyz)]:
        end = offset + count
        if count > 1:
            span = slice(offset, end - 1, steps)
            other = slice(offset + steps, end, steps)
            anchors = valid[offset:end:steps] & touched[offset:end:steps]
            chord = np.linalg.norm(xyz[span] - xyz[other], axis=1)
            depth = np.lib.stride_tricks.sliding_window_view(
                gap[offset:end], steps + 1
            )[::steps]
            safe = anchors[:-1] & anchors[1:] & (depth.max(1) <= 0.12 * chord + tol)
            safe &= (
                np.max(np.abs(np.diff(depth, axis=1)), axis=1)
                <= 2 * chord / steps + tol
            )
            valid[offset : end - 1].reshape(-1, steps)[safe] = True
        offset = end
    return valid


def overlay(v, p):
    if not v.curves:
        return
    # Batch depth tests and cache the result until camera or geometry changes.
    active = v.drag[1:3] if v.drag and v.drag[0] == "control" else None
    key = (
        active,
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
        steps = 16 if count < 2500 else 4 if count < 30000 else 1
        lines = [sample(ns, cl, steps) for ns, cl in zip(v.curves, v.loop_flags)]
        xyz = np.concatenate(lines)
        xy = v.project(xyz)
        valid = visible(v, xyz, steps, list(map(len, lines)))
        on_screen = valid & (
            (xy[:, 0] >= -10)
            & (xy[:, 1] >= -10)
            & (xy[:, 0] <= v.width() + 10)
            & (xy[:, 1] <= v.height() + 10)
        )
        # Clip segments, not endpoints. A line may cross the entire viewport.
        ok = valid[1:] & valid[:-1]
        for axis, size in enumerate((v.width(), v.height())):
            x = xy[:, axis]
            ok &= (np.maximum(x[:-1], x[1:]) >= -10) & (
                np.minimum(x[:-1], x[1:]) <= size + 10
            )
        ok[np.cumsum(list(map(len, lines)))[:-1] - 1] = False
        if active is not None:
            k, j = active
            offset = sum(map(len, lines[:k]))
            for i in (j - 1, j):
                if v.loop_flags[k] or 0 <= i < len(v.curves[k]) - 1:
                    start = offset + (i % len(v.curves[k])) * steps
                    ok[start : start + steps] = False
        v.segments = [QLineF(*xy[j], *xy[j + 1]) for j in np.flatnonzero(ok)]
        coords = []
        idx = 0
        v.handles = {}
        occupied = set()
        for k, (ns, line) in enumerate(zip(v.curves, lines)):
            for j in np.flatnonzero(on_screen[idx : idx + len(ns) * steps : steps]):
                pt = xy[idx + j * steps]
                cell = tuple((pt / 12).astype(int))
                if cell in occupied and v.anchor != (k, j):
                    continue
                occupied.add(cell)
                v.handles[k, int(j)] = pt
                if active != (k, j):
                    coords.append(QPointF(*pt))
            idx += len(line)
        v.dots = coords
        v.cached_key = key
    moving = []
    if active is not None:
        k, j = active
        ns = v.curves[k]
        indices = np.arange(j - 1, j + 2)
        indices = (
            indices % len(ns)
            if v.loop_flags[k]
            else indices[(indices >= 0) & (indices < len(ns))]
        )
        pts = sample(ns[indices], False, 24)
        xy = v.project(pts)
        vis = visible(v, pts, 24)
        moving = [
            QLineF(*xy[i], *xy[i + 1]) for i in np.flatnonzero(vis[1:] & vis[:-1])
        ]
        v.handles[active] = v.project(ns[j, 0])
    for color, width in [("#150E26", 3.6), ("#53FAD4", 1.7)]:
        p.setPen(QPen(QColor(color), width))
        if v.segments:
            p.drawLines(v.segments)
        if moving:
            p.drawLines(moving)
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
    v.free_sketch = bool(doc and doc.get("free"))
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
        if v.magnet:
            pos = magnetic(v, pos, old[j, 0])
        hit = v.picker.hit(v.local(pos), v.basis())
        if hit is None:
            if not v.free_sketch:
                return
            node[:] = old[j] + v.basis()[:, :2] @ (
                v.local(pos) - v.local(v.project(old[j, 0]))
            )
        else:
            node[:] = old[j] + (hit[1] - old[j, 0])
    else:
        delta = v.basis()[:, :2] @ (v.local(pos) - v.local(v.project(node[0])))
        if side == 3:
            node[1], node[2] = node[0] - delta, node[0] + delta
        else:
            node[side] = node[0] + delta
    v.update()


def _replace(layer, k, new):
    doc = dict(layer.vector)
    doc["paths"] = doc["paths"].copy()
    doc["paths"][k] = new.tolist()
    layer.vector = doc


def _splice(p, closed, old, new, eps):
    """Insert/delete the same interior anchor on a shared sub-arc."""
    inserting = len(new) > len(old)
    long, short = (new, old) if inserting else (old, new)
    diff = np.flatnonzero(np.any(long[:-1, 0] != short[:, 0], axis=1))
    j = int(diff[0]) if len(diff) else len(short)
    a, b = long[j - 1, 0], long[(j + 1) % len(long), 0]
    for i in np.flatnonzero(np.max(np.abs(p[:, 0] - a), axis=1) < eps):
        for step in (1, -1):
            t = i + step * (1 if inserting else 2)
            if not closed and not 0 <= t < len(p):
                continue
            t %= len(p)
            if np.linalg.norm(p[t, 0] - b) > eps:
                continue
            if not inserting:
                mid = (i + step) % len(p)
                if (
                    len(p) <= (3 if closed else 2)
                    or np.linalg.norm(p[mid, 0] - long[j, 0]) > eps
                ):
                    continue
                return np.delete(p, mid, axis=0)
            p[i, 2 if step == 1 else 1] = long[j - 1, 2]
            p[t, 1 if step == 1 else 2] = long[(j + 1) % len(long), 1]
            node = long[j] if step == 1 else long[j, [0, 2, 1]]
            return np.insert(p, (i if step == 1 else t) + 1, node, axis=0)


def _link(out, index, k, old, new):
    """Copy-on-write. The two sides can run in opposite directions."""
    target = out.layers[index]
    same = len(old) == len(new)
    changed = np.flatnonzero(np.any(old != new, axis=(1, 2))) if same else []
    mates = set()
    eps = out.size * 1e-6
    for i, other in enumerate(out.layers):
        if not other.vector or other.vector.get("kind") != "surface":
            continue
        for h, r in enumerate(other.vector["paths"]):
            if i == index and h == k:
                continue
            if len(r) == len(old) and np.array_equal(r, old):
                _replace(other, h, new)
                if i != index:
                    mates.add(i)
                continue
            if not same:
                if target.vector["closed"][k] or (
                    len(new) > len(old)
                    or (
                        np.array_equal(old[0, 0], new[0, 0])
                        and np.array_equal(old[-1, 0], new[-1, 0])
                    )
                ):
                    updated = _splice(
                        np.array(r, float), other.vector["closed"][h], old, new, eps
                    )
                    if updated is not None:
                        _replace(other, h, updated)
                        if i != index:
                            mates.add(i)
                continue
            p = np.array(r, float)
            modified = False
            for a in changed:
                hits = np.flatnonzero(np.max(np.abs(p[:, 0] - old[a, 0]), axis=1) < eps)
                for j in hits:
                    p[j] += new[a, 0] - p[j, 0]
                    modified = True
                    for sign in (-1, 1):
                        if not target.vector["closed"][k] and not 0 <= a + sign < len(
                            old
                        ):
                            continue
                        for way in (-1, 1):
                            if not other.vector["closed"][h] and not 0 <= j + way < len(
                                p
                            ):
                                continue
                            z = (j + way) % len(p)
                            b = (a + sign) % len(old)
                            if np.linalg.norm(p[z, 0] - old[b, 0]) < eps:
                                p[j, 2 if way > 0 else 1] = new[a, 2 if sign > 0 else 1]
                                p[z, 1 if way > 0 else 2] = new[b, 1 if sign > 0 else 2]
                                if i != index:
                                    mates.add(i)
            if modified:
                _replace(other, h, p)
    _replace(target, k, new)
    return mates


def _local_paths(old, new, closed):
    # Restrict the work to the edited cubic arcs, including both endpoints.
    if len(old) == len(new):
        j = np.flatnonzero(np.any(old != new, axis=(1, 2)))
        if len(j) == 1:
            indices = np.arange(j[0] - 1, j[0] + 2)
            indices = (
                indices % len(old)
                if closed
                else indices[(indices >= 0) & (indices < len(old))]
            )
            return old[indices], new[indices], False
    elif len(old) == len(new) + 1:
        diff = np.flatnonzero(np.any(old[:-1, 0] != new[:, 0], axis=1))
        j = int(diff[0]) if len(diff) else len(new)
        if closed or 0 < j < len(old) - 1:
            a, b = j - 1, (j + 1) % len(old)
            return old[[a, j, b]], new[[a if j else -1, j % len(new)]], False
    return old, new, closed


def _side(points, path):
    a = path[:-1]
    d = np.diff(path, axis=0)
    ok = np.sum(d * d, 1) > 1e-20
    a, d = a[ok], d[ok]
    if not len(a):
        raise ValueError("O segmento ficou sem comprimento.")
    near = (
        cKDTree(a + d * 0.5).query(points, k=min(4, len(a)))[1].reshape(len(points), -1)
    )
    q = points[:, None] - a[near]
    u = d[near]
    t = np.clip((u * q).sum(2) / (u * u).sum(2), 0, 1)
    distances = ((q - u * t[:, :, None]) ** 2).sum(2)
    idx = (np.arange(len(q)), distances.argmin(1))
    cross = u[:, :, 0] * q[:, :, 1] - u[:, :, 1] * q[:, :, 0]
    return cross[idx] >= 0, np.sqrt(distances[idx]), t[idx], near[idx], len(a)


def update_mask(v, index, k, old, new):
    from copy import copy

    m = v.m
    basis = v.basis()
    closed = v.loop_flags[k]
    prev, next_, ring = _local_paths(old, new, closed)
    precision = v.detail_mm
    steps = max(2, min(max(curve_steps(path, precision / 8, 48)
                           for path in (prev, next_)), 60000 // len(prev)))
    source = sample(prev, ring, steps) - m.center
    dest = sample(next_, ring, steps) - m.center
    a, c = source @ basis[:, :2], dest @ basis[:, :2]
    border = np.vstack([a, c[::-1]])
    tol = max(precision, m.size * 1e-6)
    width = max(3 * tol, min(m.size / 280, 0.6))
    out = m
    if len(new) <= len(old) and native_masks.surface is not None:
        out = conform(m, basis, [c], closed=False)
    elif len(new) <= len(old) and len(m.f) < 2000000:
        counts = np.clip(
            np.ceil(np.linalg.norm(np.diff(c, axis=0), axis=1) / tol), 1, 1024
        ).astype(int)
        if counts.sum() < 150000:
            j = np.repeat(np.arange(len(counts)), counts)
            frac = (
                np.arange(len(j)) - np.repeat(counts.cumsum() - counts, counts)
            ) / counts[j]
            dots = c[j] + np.diff(c, axis=0)[j] * frac[:, None]
            out = _refine_near(
                m, basis, cKDTree(np.vstack((dots, c[-1]))), tol, 65000, rounds=16
            )
    if out is m:
        out = copy(m)
        out.layers = [copy(layer) for layer in m.layers]
    pick = v.picker if out.f is m.f else Picker(out)
    v.prepared_picker = pick
    mates = _link(out, index, k, old, new)
    if len(new) > len(old) or (
        out.layers[index].vector.get("free") and not out.layers[index].filled
    ):
        return out
    target = out.layers[index]
    mask = target.mask(len(out.f))
    sketch = target.vector.get("sketch") and closed
    if sketch:
        # Use the entire silhouette for a simple sketch facing the camera.
        density = min(curve_steps(new, precision / 8, 48), max(1, 60000 // len(new)))
        r = sample(new, True, density)
        silhouette = (r - m.center) @ basis[:, :2]
        if visible(v, r, density).all() and not target.origin:
            bounds = np.vstack(
                [silhouette, (sample(old, True, steps) - m.center) @ basis[:, :2]]
            )
            ids = pick.project(
                basis,
                lambda p: np.ones(len(p), bool),
                bounds=(bounds.min(0) - width, bounds.max(0) + width),
            )
            if not len(ids) and target.filled:
                raise ValueError("Nenhuma superfície visível para a pintura.")
            uv = pick.centers[ids] @ basis[:, :2] / pick.scale
            inside = polygon_test(uv, silhouette)
            for h, path in enumerate(target.vector["paths"]):
                if h != k:
                    other_ring = sample(np.asarray(path), True, density)
                    inside ^= polygon_test(uv, (other_ring - m.center) @ basis[:, :2])
            mask[ids] = inside
            target.marks = [Mark("Curva 3D", 0, np.flatnonzero(mask).astype("i"))]
            for i in mates:
                other = out.layers[i]
                if (
                    not other.origin
                    and other.vector.get("sketch")
                    and len(other.vector["paths"]) == 1
                ):
                    path = sample(np.asarray(other.vector["paths"][0]), True, steps)
                    om = other.mask(len(out.f))
                    om[ids] = polygon_test(uv, (path - m.center) @ basis[:, :2])
                    other.marks = [
                        Mark("Borda compartilhada", 0, np.flatnonzero(om).astype("i"))
                    ]
            return out
    ids = pick.project(
        basis,
        lambda p: np.ones(len(p), bool),
        bounds=(border.min(0) - width, border.max(0) + width),
    )
    if not len(ids):
        raise ValueError("Borda sem região visível. Gire a peça e tente novamente.")
    xyz = pick.centers[ids] / pick.scale
    reach = (
        max(5 * width, np.max(np.linalg.norm(new - old, axis=2)) * 1.8)
        if len(new) == len(old)
        else max(5 * width, np.linalg.norm(np.ptp(source, axis=0)))
    )
    ok = cKDTree(np.vstack([source, dest])).query(xyz)[0] <= reach
    ids, uv = ids[ok], xyz[ok] @ basis[:, :2]
    if not len(ids):
        raise ValueError("Borda sem região visível. Gire a peça e tente novamente.")
    # Classify from the final boundary. Never invert a strip of already
    # approximated triangles. Infer which side belongs to the selected colour.
    side, dist, t, j, n = _side(uv, a)
    after, gap, tt, jj, nn = _side(uv, c)
    local = (dist < width) & ~(((j == 0) & (t == 0)) | ((j == n - 1) & (t == 1)))
    near = (gap < width) & ~(((jj == 0) & (tt == 0)) | ((jj == nn - 1) & (tt == 1)))
    swept = polygon_test(uv, border)
    change = swept | local | near
    linked = [i for i in mates if out.layers[i].origin == target.origin]
    if target.origin and not linked:
        linked = [
            i
            for i, l in enumerate(out.layers)
            if l.origin and i != index and l.mask(len(out.f))[ids[local]].any()
        ]
    if target.origin and not linked:
        raise ValueError("Borda sem região visível. Gire a peça e tente novamente.")
    if linked:
        owners = np.full(len(ids), -1, int)
        for i in linked:
            owners[out.layers[i].mask(len(out.f))[ids]] = i
        change &= (owners >= 0) | mask[ids]
    votes = local & change
    if not votes.any():
        votes = change
    if not votes.any():
        raise ValueError("Borda sem região visível. Gire a peça e tente novamente.")
    sign = np.mean(side[votes] == mask[ids[votes]]) >= 0.5
    desired = after == sign
    if linked:
        removed = change & mask[ids] & ~desired
        if len(linked) == 1:
            owners[removed] = linked[0]
        elif removed.any():
            candidates = np.flatnonzero(owners >= 0)
            if not len(candidates):
                raise ValueError(
                    "Borda sem região visível. Gire a peça e tente novamente."
                )
            owners[removed] = owners[
                candidates[cKDTree(uv[candidates]).query(uv[removed])[1]]
            ]
        for i in linked:
            sel = change & (owners == i)
            om = out.layers[i].mask(len(out.f))
            om[ids[sel]] = ~desired[sel]
            out.layers[i].marks = [
                Mark("Borda compartilhada", 0, np.flatnonzero(om).astype("i"))
            ]
    mask[ids[change]] = desired[change]
    target.marks = [Mark("Curva 3D", 0, np.flatnonzero(mask).astype("i"))]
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


def magnetic(v, pos, exclude=None):
    key = (id(v.m), v.yaw, v.pitch, v.mag, *v.pan, v.width(), v.height())
    if getattr(v, "snap_key", None) != key:
        paths = [
            np.asarray(path)[:, 0]
            for layer in v.m.layers
            if layer.visible and layer.vector and layer.vector.get("kind") == "surface"
            for path in layer.vector["paths"]
        ]
        points = np.vstack(paths) if paths else np.empty((0, 3))
        screen = v.project(points)
        ids = np.flatnonzero(
            ((screen >= -9) & (screen <= [v.width() + 9, v.height() + 9])).all(1)
        )
        if len(ids):
            ids = ids[visible(v, points[ids])]
        v.snap_xyz = points[ids]
        v.snap_tree = cKDTree(screen[ids])
        v.snap_key = key
    ids = v.snap_tree.query_ball_point(pos, 9)
    if exclude is not None:
        ids = [
            i for i in ids if np.linalg.norm(v.snap_xyz[i] - exclude) > v.m.size * 1e-7
        ]
    if not ids:
        return pos
    xy = v.snap_tree.data[ids]
    return xy[np.linalg.norm(xy - pos, axis=1).argmin()]


def lift(v, uv):
    b = v.plane
    rel = uv @ b[:, :2].T
    hit = v.picker.cast(rel * v.picker.scale, b[:, 2], True)
    ok = hit["primID"] >= 0
    depths = np.where(
        ok, (160.0 - hit["tfar"].astype(float)) / v.picker.scale, v.offset
    )
    return v.m.center + rel + depths[:, None] * b[:, 2], ok


def drawn_path(v):
    if v.tool == 0 and getattr(v, "ink", None) and not v.invert and not v.through:
        paths = []
        for ring in v.ink:
            xyz, ok = lift(v, ring)
            if not ok.all() and not v.blank:
                return
            paths.append(np.repeat(xyz[:, None], 3, axis=1).tolist())
        return dict(kind="surface", paths=paths, closed=[True] * len(paths),
                    sketch=True, free=bool(v.blank and not v.snap))
    if (
        v.cut >= 0
        or v.multi
        or v.invert
        or v.through
        or v.tool not in (1, 2, 3, 4, 5)
        or not v.nodes
        or v.anchored
    ):
        return
    if v.tool in (4, 5):
        controls = v.shape_controls(v.nodes)
    else:
        pt = np.array([n[0] for n in v.nodes])
        tangent = np.array([n[1] for n in v.nodes])
        controls = np.stack([pt, pt - tangent, pt + tangent], axis=1)
    if len(controls) < 3:
        return
    xyz, ok = lift(v, controls[:, 0])
    if not ok.all() and not v.blank:
        return
    nodes = xyz[:, None] + (controls - controls[:, :1]) @ v.plane[:, :2].T
    # Subdivide curved surfaces with de Casteljau. Preserve the exact UV shape.
    for _ in range(6):
        if len(nodes) > 20000:
            break
        a, _, b = nodes.transpose(1, 0, 2)
        d, c, _ = np.roll(nodes, -1, axis=0).transpose(1, 0, 2)
        mid = (a + 3 * b + 3 * c + d) / 8
        surf, hits = lift(v, (mid - v.m.center) @ v.plane[:, :2])
        split = hits & (np.linalg.norm(mid - surf, axis=1) > v.detail_mm * 0.65)
        if not split.any():
            break
        i = np.flatnonzero(split)
        left = (a + 2 * b + c) / 4
        right = (b + 2 * c + d) / 4
        nodes[i, 2] = (a[i] + b[i]) / 2
        nodes[(i + 1) % len(nodes), 1] = (c[i] + d[i]) / 2
        extra = np.stack([surf, surf + left - mid, surf + right - mid], axis=1)
        nodes = np.insert(nodes, i + 1, extra[i], axis=0)
    return dict(
        kind="surface",
        paths=[nodes.tolist()],
        closed=[True],
        sketch=True,
        free=bool(v.blank and not v.snap),
    )
