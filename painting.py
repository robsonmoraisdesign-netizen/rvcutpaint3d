"""Geometric hits, projection and surface loops. No colour-buffer picking."""

import numpy as np
from embreex.rtcore_scene import EmbreeScene
from embreex.mesh_construction import TriangleMesh
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components, dijkstra
from scipy.spatial import cKDTree
from core import edgekeys
import native_masks


class Picker:
    def __init__(self, m):
        self.m = m
        # Normalise the model to keep ray precision on displaced print plates.
        self.center = m.center.astype(float)
        self.scale = 100 / m.size
        self.vertices = np.ascontiguousarray(
            (m.p - self.center) * self.scale, np.float32
        )
        self.scene = EmbreeScene()
        self.triangles = TriangleMesh(self.scene, self.vertices, m.f)
        self.centers = None

    def cast(self, points, normal, details=False):
        start = np.ascontiguousarray(points + normal * 160, dtype="f")
        directions = np.repeat((-normal).astype("f")[None, :], len(start), axis=0)
        return self.scene.run(start, directions, output=1 if details else None)

    def hit(self, uv, basis):
        result = self.cast(
            (uv @ basis[:, :2].T * self.scale)[None, :], basis[:, 2], True
        )
        face = int(result["primID"][0])
        if face < 0 or face >= len(self.m.f):
            return None
        u, v = float(result["u"][0]), float(result["v"][0])
        weights = np.array([1 - u - v, u, v])
        return face, weights @ self.m.p[self.m.f[face]]

    def project(self, basis, mask, through=False, bounds=None):
        """Apply mask to projected centres, optionally restricted to an inclusive UV box."""
        if bounds is not None:
            box = np.asarray(bounds, float)
            if (
                box.shape != (2, 2)
                or not np.isfinite(box).all()
                or (box[0] > box[1]).any()
            ):
                raise ValueError("Limites de projeção inválidos.")
            (x0, y0), (x1, y1) = box
        if self.centers is None:
            self.centers = np.empty((len(self.m.f), 3), np.float32)
            for i in range(0, len(self.m.f), 100000):
                f = self.m.f[i : i + 100000]
                a, b, c = f.T
                self.centers[i : i + len(f)] = (
                    self.vertices[a] + self.vertices[b] + self.vertices[c]
                ) / 3
        selected = []
        uv = basis[:, :2].astype("f") / self.scale
        for i in range(0, len(self.centers), 131072):
            c = self.centers[i : i + 131072]
            points = c @ uv
            if bounds is None:
                j = np.flatnonzero(mask(points))
            else:
                x, y = points.T
                j = np.flatnonzero((x >= x0) & (x <= x1) & (y >= y0) & (y <= y1))
                if not len(j):
                    continue
                j = j[np.flatnonzero(mask(points[j]))]
            if len(j) and not through:
                first = self.cast(c[j], basis[:, 2])
                j = j[first == i + j]
            selected.append((i + j).astype(np.int32))
        return np.concatenate(selected) if selected else np.empty(0, dtype="i")


def join_band(a, b):
    score = lambda path: (
        np.linalg.norm(a[-1] - path[0]) + np.linalg.norm(a[0] - path[-1])
    )
    return np.vstack([a, min((b, b[::-1]), key=score)])


def polygon_test(points, poly):
    result = native_masks.classify(points, poly)
    return _polygon_numpy(points, poly) if result is None else result


def _polygon_numpy(points, poly):
    poly = np.asarray(poly, dtype=float)
    if len(poly) < 3:
        return np.zeros(len(points), bool)
    # Ray parity. Sort only candidate ordinates, including self-crossing polygons.
    low, high = poly.min(0), poly.max(0)
    result = np.zeros(len(points), bool)
    cand = np.flatnonzero(((points >= low) & (points <= high)).all(1))
    if not len(cand):
        return result
    idx = cand[np.argsort(points[cand, 1])]
    x, y = points[idx].T
    a, b = poly, np.roll(poly, -1, axis=0)
    ends = np.searchsorted(y, np.stack([a[:, 1], b[:, 1]]))
    inside = np.zeros(len(idx), bool)
    for k in np.flatnonzero(ends[0] != ends[1]):
        lo, hi = sorted(ends[:, k])
        dx, dy = b[k] - a[k]
        inside[lo:hi] ^= x[lo:hi] < a[k, 0] + (y[lo:hi] - a[k, 1]) * dx / dy
    result[idx] = inside
    return result


def stroke_test(points, poly, r):
    r = float(r)
    if not np.isfinite(r) or r < 0:
        raise ValueError("O raio precisa ser finito e não negativo.")
    result = native_masks.classify(points, poly, r)
    return _stroke_numpy(points, poly, r) if result is None else result


def _stroke_numpy(points, poly, r):
    poly = np.asarray(poly, dtype=float)
    if not len(poly):
        return np.zeros(len(points), bool)
    result = np.zeros(len(points), bool)
    bounds = np.flatnonzero(
        ((points >= poly.min(0) - r) & (points <= poly.max(0) + r)).all(1)
    )
    if not len(bounds):
        return result
    points = points[bounds]
    valid = np.zeros(len(points), bool)
    for a, b in zip(poly, np.vstack([poly[1:], poly[-1]])):
        d = b - a
        j = np.flatnonzero(
            (points[:, 0] >= min(a[0], b[0]) - r)
            & (points[:, 0] <= max(a[0], b[0]) + r)
            & (points[:, 1] >= min(a[1], b[1]) - r)
            & (points[:, 1] <= max(a[1], b[1]) + r)
        )
        if not len(j):
            continue
        v = points[j] - a
        x, y = v.T
        dot = x * d[0] + y * d[1]
        length = d[0] * d[0] + d[1] * d[1]
        cross = x * d[1] - y * d[0]
        ex, ey = (points[j] - b).T
        valid[j] |= np.where(
            dot <= 0,
            x * x + y * y <= r * r,
            np.where(
                dot >= length,
                ex * ex + ey * ey <= r * r,
                cross * cross <= r * r * length,
            ),
        )
    result[bounds] = valid
    return result


def curve_steps(controls, tolerance, minimum=1):
    """Bound chord error with max |B''| / (8 n²) per cubic segment."""
    anchors, incoming, outgoing = np.asarray(controls).transpose(1, 0, 2)
    ends = np.roll(anchors, -1, axis=0)
    handles = np.roll(incoming, -1, axis=0)
    if np.array_equal(anchors, outgoing) and np.array_equal(ends, handles):
        return minimum
    second = np.vstack((anchors - 2 * outgoing + handles, outgoing - 2 * handles + ends))
    n = np.sqrt(.75 * np.linalg.norm(second, axis=1).max() / tolerance)
    return int(np.clip(np.ceil(n), minimum, 256))


def cubic(a, b, curved=True, tolerance=None):
    u, h = a[:2]
    v, k = b[:2]
    if not curved or not (h.any() or k.any()):
        return np.array([u, v])
    steps = 40
    if tolerance is not None:
        controls = np.array([[u, u, u + h], [v, v - k, v]])
        steps = curve_steps(controls, tolerance, 40)
    t = np.linspace(0, 1, steps + 1)[:, None]
    return (
        (1 - t) ** 3 * u
        + 3 * (1 - t) ** 2 * t * (u + h)
        + 3 * (1 - t) * t**2 * (v - k)
        + t**3 * v
    )


class Surface:
    """Follow mesh edges near the drawn curve. Partition the dual graph at each loop."""

    def __init__(self, m):
        self.m = m
        keys = edgekeys(m.f)
        order = keys.argsort()
        eq = keys[order[1:]] == keys[order[:-1]]
        self.shared = keys[order[:-1][eq]]
        self.fa = (order[:-1][eq] % len(m.f)).astype("i")
        self.fb = (order[1:][eq] % len(m.f)).astype("i")
        edges = keys[order[np.r_[True, ~eq]]]
        self.u = (edges >> 32).astype("i")
        self.v = (edges & 0xFFFFFFFF).astype("i")
        self.dist = np.linalg.norm(m.p[self.u] - m.p[self.v], axis=1)
        self.tree = cKDTree(m.p)
        self.step = max(np.median(self.dist), m.size / 10000)
        self.cache = {}

    def vertex(self, node):
        f = self.m.f[node[2]]
        return int(f[np.argmin(np.linalg.norm(self.m.p[f] - node[0], axis=1))])

    def segment(self, a, b, curved):
        start, end = self.vertex(a), self.vertex(b)
        if start == end:
            return [start]
        path = cubic(a, b, curved)
        key = (start, end, path.tobytes())
        if key in self.cache:
            return self.cache[key]
        # Local corridor first. Widen if the two points lie on a curved shell.
        radius = max(np.linalg.norm(np.diff(path, axis=0), axis=1).sum(), self.step)
        center = (a[0] + b[0]) / 2
        for reach in [radius * 1.15 + 5 * self.step, self.m.size * 2]:
            vertices = np.asarray(self.tree.query_ball_point(center, reach), dtype="i")
            lookup = np.full(len(self.m.p), -1, "i")
            lookup[vertices] = np.arange(len(vertices))
            idx = np.flatnonzero((lookup[self.u] >= 0) & (lookup[self.v] >= 0))
            if not len(idx):
                continue
            u, v = self.u[idx], self.v[idx]
            mid = (self.m.p[u] + self.m.p[v]) * 0.5
            if len(path) == 2:
                d = path[1] - path[0]
                delta = mid - path[0]
                error = np.linalg.norm(
                    delta - np.clip(delta @ d / max(d @ d, 1e-18), 0, 1)[:, None] * d,
                    axis=1,
                )
            else:
                error = cKDTree(path).query(mid)[0]
            cost = self.dist[idx] * (
                1 + np.minimum(error / max(self.step, radius / 60), 10) ** 2
            )
            graph = csr_matrix(
                (cost, (lookup[u], lookup[v])), shape=(len(vertices),) * 2
            )
            dist, pred = dijkstra(
                graph, indices=lookup[start], directed=False, return_predecessors=True
            )
            j = lookup[end]
            if not np.isfinite(dist[j]):
                continue
            ids = [end]
            while j != lookup[start]:
                j = pred[j]
                if j < 0:
                    raise ValueError("Caminho interrompido.")
                ids.append(int(vertices[j]))
            ids.reverse()
            if len(self.cache) > 1024:
                self.cache.clear()
            self.cache[key] = ids
            return ids
        raise ValueError(
            "Os pontos estão em peças desconectadas. Trace na mesma malha."
        )

    def trace(self, nodes, curved, closed):
        route = []
        for a, b in zip(nodes, nodes[1:] + (nodes[:1] if closed else [])):
            route.extend(self.segment(a, b, curved)[:-1])
        route.append(self.vertex(nodes[0] if closed else nodes[-1]))
        return np.array(route, dtype="i")

    def regions(self, loops):
        boundaries = []
        for path in loops:
            a, b = path[:-1].astype("int64"), path[1:].astype("int64")
            if len(a) < 3 or path[0] != path[-1]:
                raise ValueError(
                    "Feche o contorno em pelo menos três vértices distintos."
                )
            keys, counts = np.unique(
                (np.minimum(a, b) << 32) | np.maximum(a, b), return_counts=True
            )
            boundary = np.isin(self.shared, keys[counts % 2 == 1])
            if not boundary.any():
                raise ValueError(
                    "Contorno sem área. Aumente o desenho ou refine a malha."
                )
            boundaries.append(boundary)
        keep = ~np.logical_or.reduce(boundaries)
        n = len(self.m.f)
        graph = csr_matrix(
            (np.ones(keep.sum(), np.uint8), (self.fa[keep], self.fb[keep])),
            shape=(n, n),
        )
        count, labels = connected_components(graph, directed=False)
        regions = []
        for boundary in boundaries:
            a, b = labels[self.fa[boundary]], labels[self.fb[boundary]]
            if np.any(a == b):
                raise ValueError(
                    "O traçado não isolou a região. Aproxime os pontos ou revise as junções."
                )
            regions.append(np.unique(np.r_[a, b]))
        if len(loops) == 2:
            common = np.intersect1d(*regions)
            if not len(common) or any(
                len(np.setdiff1d(r, common)) == 0 for r in regions
            ):
                raise ValueError(
                    "Use dois contornos separados sobre a mesma superfície."
                )
            included = np.isin(labels, common)
        else:
            # Two-colour components across the border, including self-intersections.
            parity = {int(a[0]): 0}
            edges = np.unique(np.column_stack([a, b]), axis=0)
            for _ in range(len(edges) + 1):
                old = len(parity)
                for u, v in edges:
                    if u in parity:
                        parity[v] = 1 - parity[u]
                    elif v in parity:
                        parity[u] = 1 - parity[v]
                if len(parity) == old:
                    break
            if len(parity) != len(regions[0]) or any(
                parity[u] == parity[v] for u, v in edges
            ):
                raise ValueError("Contorno ambíguo. Ajuste os cruzamentos.")
            side = np.full(count, -1, "i")
            for k, t in parity.items():
                side[k] = t
            side = side[labels]
            tri = self.m.p[self.m.f]
            area = np.linalg.norm(
                np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1
            )
            included = side == int(area[side == 1].sum() < area[side == 0].sum())
            self.other_side = np.flatnonzero((side >= 0) & ~included).astype("i")
        return np.flatnonzero(included).astype("i")


def local_refine(m, basis, paths, tolerance, budget=220000):
    """Conforming edge splits near projected contours. Keep the original for undo."""
    paths = [np.asarray(path, float) for path in paths if len(path)]
    if not paths:
        return m
    points = np.vstack(paths)
    delta = np.vstack([np.roll(path, -1, axis=0) - path for path in paths])
    lengths = np.linalg.norm(delta, axis=1)
    if len(points) > 150000:
        raise ValueError("Contorno muito longo. Divida o desenho em partes.")
    step = max(tolerance, lengths.sum() / max(1, 150000 - len(points)))
    counts = np.maximum(1, np.ceil(lengths / step).astype(int))
    i = np.repeat(np.arange(len(points)), counts)
    t = (np.arange(len(i)) - (counts.cumsum() - counts)[i]) / counts[i]
    samples = points[i] + t[:, None] * delta[i]
    return _refine_near(m, basis, cKDTree(samples), tolerance, budget,
                        padding=.55 * (lengths / counts).max(), rounds=16)


def align_boundary(m, basis, mask, budget=120000):
    """Split mixed triangles along shared boundary crossings after local refinement."""
    uv = (m.p.astype(float) - m.center) @ basis[:, :2]
    inside = mask(uv)
    flags = inside[m.f]
    mixed = flags.any(1) & ~flags.all(1)
    parents = np.flatnonzero(mixed)
    if not len(parents) or 2 * len(parents) > budget:
        return m
    # Rotate each triangle to put its lone inside (or outside) vertex first.
    flags = flags[mixed]
    turn = (flags == (flags.sum(1) == 1)[:, None]).argmax(1)
    a, b, c = m.f[parents[:, None], (turn[:, None] + np.arange(3)) % 3].T
    u, v = np.tile(a, 2), np.r_[b, c]
    keys = (np.minimum(u, v).astype("int64") << 32) | np.maximum(u, v)
    keys, index = np.unique(keys, return_inverse=True)
    u, v = keys >> 32, keys & 0xffffffff
    lo = np.zeros(len(keys))
    hi = np.ones(len(keys))
    start, delta = uv[u], uv[v] - uv[u]
    for _ in range(11):
        t = (lo + hi) * .5
        same = mask(start + t[:, None] * delta) == inside[u]
        lo[same], hi[~same] = t[same], t[~same]
    # Reuse endpoints near a vertex instead of creating float32 slivers.
    insert = (lo > .002) & (hi < .998)
    crossings = np.where(lo <= .002, u, v)
    crossings[insert] = len(m.p) + np.arange(insert.sum())
    t = ((lo + hi) * .5)[insert, None]
    xyz = (1 - t) * m.p[u[insert]] + t * m.p[v[insert]]
    points = np.vstack((m.p, xyz.astype(m.p.dtype)))
    x, y = crossings[index].reshape(2, -1)
    # If x coincides with a, the diagonal x-c lies on the original edge.
    # Connect b-y instead so both incident triangles use the new vertex y.
    d = np.where(x == a, y, c)
    e = np.where(x == a, b, x)
    faces = np.vstack([np.column_stack(tri) for tri in
                       ((a, x, y), (x, b, d), (e, c, y))]).astype("i")
    valid = (faces != np.roll(faces, 1, axis=1)).all(1)
    faces, children = faces[valid], np.tile(parents, 3)[valid]
    def normals(p, f):
        i, j, k = p[f].astype(float).transpose(1, 0, 2)
        return np.cross(j - i, k - i)
    if not ((normals(points, faces) * normals(m.p, m.f[children])).sum(1) > 0).all():
        return m
    return _inherit(m, points, np.vstack((m.f[~mixed], faces)), ~mixed, children)


def refine_stroke(m, basis, ps, radius, tolerance, budget=160000):
    """Refine only near the outline of a projected open stroke, including its caps."""
    ps = np.asarray(ps, dtype=float)
    if not ps.size or budget < 1:
        return m
    if (
        ps.ndim != 2
        or ps.shape[1] != 2
        or not np.isfinite(ps).all()
        or not np.isfinite([radius, tolerance]).all()
        or min(radius, tolerance) <= 0
    ):
        raise ValueError("Traço, raio ou precisão do pincel inválidos.")

    # Limit both the sampling cost and the number of generated faces. The
    # maximum actual sample interval bounds the distance error at sharp turns.
    limit = 120000
    if len(ps) > limit:
        raise ValueError("Traço muito longo. Desenhe em partes menores.")
    # Midpoints must remain distinguishable even on displaced print plates.
    resolution = np.spacing(np.float32(np.abs(m.center).max() + m.size))
    tolerance = max(min(tolerance, radius / 5), m.size * 1e-6, 4 * resolution)
    delta = np.diff(ps, axis=0)
    lengths = np.linalg.norm(delta, axis=1)
    samples = ps
    padding = 0.0
    if lengths.size and lengths.max() > 0:
        step = max(tolerance, lengths.sum() / max(1, limit - len(ps)))
        counts = np.maximum(1, np.ceil(lengths / step).astype("i"))
        starts = np.cumsum(counts) - counts
        i = np.repeat(np.arange(len(counts)), counts)
        t = (np.arange(len(i)) - starts[i]) / counts[i]
        samples = np.vstack((ps[i] + t[:, None] * delta[i], ps[-1]))
        padding = 0.5 * (lengths / counts).max()
    return _refine_near(
        m, basis, cKDTree(samples), tolerance, budget, radius, padding, rounds=16
    )


def _face_limits(uv, faces):
    """Projected bounding boxes without gathering a large array of triangles."""
    a, b, c = faces.T
    x, y = uv.T
    xa, xb, xc = x[a], x[b], x[c]
    ya, yb, yc = y[a], y[b], y[c]
    return (
        np.minimum(np.minimum(xa, xb), xc),
        np.minimum(np.minimum(ya, yb), yc),
        np.maximum(np.maximum(xa, xb), xc),
        np.maximum(np.maximum(ya, yb), yc),
    )


def _local_faces(uv, faces, low, high):
    # Children cannot extend beyond their original face. Include all neighbours
    # of these faces so a split on an outer edge reaches every incident face,
    # including non-manifold or open meshes. One scan per edit, not per round.
    near = np.zeros(len(uv), bool)
    for i in range(0, len(faces), 100000):
        batch = faces[i : i + 100000]
        x0, y0, x1, y1 = _face_limits(uv, batch)
        hit = (x1 >= low[0]) & (y1 >= low[1]) & (x0 <= high[0]) & (y0 <= high[1])
        near[batch[hit]] = True
    if not near.any():
        return np.empty(0, dtype="i")
    a, b, c = faces.T
    return np.flatnonzero(near[a] | near[b] | near[c]).astype("i")


def _refine_near(
    m, basis, boundary, tolerance, budget, radius=0.0, padding=None, rounds=5
):
    """Conforming subdivision of faces near an offset of a sampled path."""
    if padding is None:
        padding = 0.55 * tolerance
    low = boundary.mins - radius
    high = boundary.maxes + radius
    p = m.p
    plane = basis[:, :2].astype("f")
    uv = (p - m.center) @ plane
    # Guard against float32 midpoint rounding at the projection boundary.
    margin = 8 * np.spacing(np.float32(np.abs(m.center).max() + m.size))
    local = _local_faces(uv, m.f, low - margin, high + margin)
    if not len(local):
        return m
    parent = local
    f = m.f[local]
    limit = len(f) + budget
    original = len(f)
    for _ in range(rounds):
        candidates = []
        for i in range(0, len(f), 100000):
            x0, y0, x1, y1 = _face_limits(uv, f[i : i + 100000])
            extent = np.maximum(x1 - x0, y1 - y0)
            check = np.flatnonzero(
                (extent > tolerance)
                & (x1 >= low[0])
                & (y1 >= low[1])
                & (x0 <= high[0])
                & (y0 <= high[1])
            )
            if check.size:
                center = (
                    np.column_stack((x0[check] + x1[check], y0[check] + y1[check]))
                    * 0.5
                )
                d = boundary.query(center)[0]
                # Distance to the centreline changes by at most the half
                # diagonal within this box. Ignore solid interiors and voids.
                reach = 0.72 * extent[check]
                candidates.append(
                    i + check[(d >= radius - reach) & (d <= radius + reach + padding)]
                )
        if not candidates:
            break
        ids = np.concatenate(candidates)
        if not len(ids) or len(ids) * 3 + len(f) > limit:
            break
        keys = edgekeys(f[ids])
        if radius:
            # Avoid quartering every slender triangle. Split long edges first.
            tri = uv[f[ids]]
            spans = np.abs(tri - np.roll(tri, -1, axis=1)).max(2)
            keys = keys[(spans > 0.55 * spans.max(1)[:, None]).T.ravel()]
        marked = np.unique(keys)
        edge = edgekeys(f)
        pos = np.searchsorted(marked, edge)
        splitmask = (pos < len(marked)) & (
            marked[np.minimum(pos, len(marked) - 1)] == edge
        )
        if len(f) + splitmask.sum() > limit:
            break
        a, b = p[marked >> 32], p[marked & 0xFFFFFFFF]
        mid = (a + b) * 0.5
        if (mid == a).all(1).any() or (mid == b).all(1).any():
            break
        mid_idx = np.where(splitmask, pos + len(p), -1).reshape(3, -1).T.astype("i")
        if p is m.p:
            # Reserve once. Every new midpoint consumes at least one extra face.
            storage = np.empty((len(p) + budget, 3), dtype=p.dtype)
            projected = np.empty((len(p) + budget, 2), dtype=uv.dtype)
            storage[: len(p)] = p
            projected[: len(p)] = uv
        end = len(p) + len(mid)
        storage[len(p) : end] = mid
        projected[len(p) : end] = (mid - m.center) @ plane
        p = storage[:end]
        uv = projected[:end]
        flags = splitmask.reshape(3, -1).T
        code = flags[:, 0] * 1 + flags[:, 1] * 2 + flags[:, 2] * 4
        batches = []
        parents = []
        original -= np.count_nonzero(code[:original])
        for key in range(8):
            j = np.flatnonzero(code == key)
            if not len(j):
                continue
            if key == 0:
                batches.append(f[j])
                parents.append(parent[j])
                continue
            turn = {1: 0, 2: 1, 4: 2, 3: 0, 6: 1, 5: 2, 7: 0}[key]
            a, b, c = np.roll(f[j], -turn, axis=1).T
            x, y, z = np.roll(mid_idx[j], -turn, axis=1).T
            if key == 7:
                parts = [(a, x, z), (x, b, y), (z, y, c), (x, y, z)]
            elif key in (1, 2, 4):
                parts = [(a, x, c), (x, b, c)]
            else:
                parts = [(a, x, c), (x, b, y), (x, y, c)]
            for part in parts:
                batches.append(np.column_stack(part))
                parents.append(parent[j])
        f = np.vstack(batches)
        parent = np.concatenate(parents)
    if p is m.p:
        return m
    # Preserve the global face ordering of the previous full-mesh algorithm:
    # unchanged originals in input order, followed by all generated children.
    keep = np.ones(len(m.f), bool)
    keep[local] = False
    keep[parent[:original]] = True
    survivors = np.flatnonzero(keep).astype("i")
    children = parent[original:]
    f = np.vstack((m.f[survivors], f[original:]))
    return _inherit(m, p.copy(), f, keep, children)


def _inherit(m, p, f, keep, children):
    from core import Model, Layer, Mark

    survivors = np.flatnonzero(keep).astype("i")
    parent = np.concatenate((survivors, children))
    out = Model(p, f, m.base[parent], m.colors)
    out.parts = m.parts
    out.warning = m.warning
    out.native = m.native
    out.folders = m.folders.copy()

    # One lookup for every original face. A small mark should only pay for
    # its own IDs and the newly created triangles, not the entire mesh.
    renumber = np.cumsum(keep, dtype="i") - 1
    touched = np.zeros(len(m.f), bool)

    def remap(ids):
        if not len(ids):
            return np.empty(0, dtype="i")
        ids = np.asarray(ids)
        if not (ids[1:] > ids[:-1]).all():
            ids = np.unique(ids)
        untouched = renumber[ids[keep[ids]]]
        touched[ids] = True
        extra = np.flatnonzero(touched[children]).astype("i") + len(survivors)
        touched[ids] = False
        return np.concatenate((untouched, extra))

    out.layers = [
        Layer(
            l.name,
            l.slot,
            l.visible,
            [Mark(t.name, t.op, remap(t.ids)) for t in l.marks],
            l.vector,
            [Mark(t.name, t.op, remap(t.ids)) for t in l.under],
            l.folder,
            l.filled,
            l.origin,
        )
        for l in m.layers
    ]
    out.groups = {key: remap(ids) for key, ids in m.groups.items()}
    return out


def conform(m, basis, paths, closed=True):
    """Create a separate triangulation carrying the same surface and ownership."""
    pieces = []
    for path in paths:
        p = np.asarray(path, float)
        if p.ndim != 2 or p.shape[1] != 2 or not np.isfinite(p).all():
            raise ValueError("Traçado inválido.")
        if len(p) < 2:
            continue
        if closed and not np.array_equal(p[0], p[-1]):
            p = np.vstack((p, p[0]))
        pieces.append(np.stack((p[:-1], p[1:]), axis=1))
    if not pieces:
        return m
    lines = np.concatenate(pieces)
    lines = lines[np.any(lines[:, 0] != lines[:, 1], axis=1)]
    if not len(lines):
        return m
    if native_masks.surface is None:
        raise ValueError("Instale o núcleo Rust 0.8 para recortar a superfície.")
    uv = np.ascontiguousarray((m.p.astype(float) - m.center) @ basis[:, :2])
    local = _local_faces(uv, m.f, lines.min((0, 1)), lines.max((0, 1)))
    if not len(local):
        return m
    w, tris = native_masks.patch(uv, m.f[local], lines)
    if not len(tris):
        return m
    face = m.f[local[w[:, 0].astype(int)]]
    weights = np.column_stack((1 - w[:, 1:].sum(1), w[:, 1:]))
    xyz = np.einsum("ij,ijk->ik", weights, m.p[face]).astype("f")
    p = np.vstack((m.p, xyz))
    children = local[tris[:, 0]]
    new = tris[:, 1:].astype("i")

    # Reject orientation inversions and collapsed triangles after f32 rounding.
    def normals(points, faces):
        a, b, c = points[faces].astype(float).transpose(1, 0, 2)
        return np.cross(b - a, c - a)

    dots = (normals(p, new) * normals(m.p, m.f[children])).sum(1)
    if not (dots > 0).all():
        raise ValueError(
            "A borda ficou próxima demais de um vértice. Desloque o traço ligeiramente."
        )
    keep = np.ones(len(m.f), bool)
    keep[children] = False
    return _inherit(m, p, np.vstack((m.f[keep], new)), keep, children)


def canvas_step(path, radius=None):
    """Physical sampling from stroke width or drawing bounds, never from zoom."""
    extent = np.ptp(path, axis=0)
    feature = 2 * radius if radius is not None else float(extent.min())
    # Leave room for boundary alignment on large perimeters.
    length = np.linalg.norm(np.diff(path, axis=0), axis=1).sum()
    return max(float(np.clip(feature / 50, .008, .08)), length / 4000)


def brush_paths(points, radius, pixel):
    """Union of round sweeps. Keep holes when a stroke loops back on itself."""
    import manifold3d as md

    p = np.asarray(points, float)
    if (p.ndim != 2 or p.shape[1] != 2 or not 0 < len(p) <= 30000
            or not np.isfinite(p).all() or not 0 < radius < 1e6 or not pixel > 0):
        raise ValueError("Traço de pincel inválido ou longo demais.")
    # The caller supplies a physical sampling scale in millimetres.
    tol = min(pixel * .10, radius * .0005)
    half = int(np.clip(np.ceil(np.pi * np.sqrt(radius / (8 * tol))), 20, 256))
    # Use the same polygon for every dab. Adjacent endpoints coincide exactly,
    # even when the mouse reverses direction or crosses a previous segment.
    angles = np.arange(2 * half) * np.pi / half
    disk = radius * np.column_stack([np.cos(angles), np.sin(angles)])
    p = p[np.r_[True, np.linalg.norm(np.diff(p, axis=0), axis=1) > tol * .01]]
    if len(p) == 1:
        return [p[0] + disk]
    delta = np.diff(p, axis=0)
    angle = np.arctan2(delta[:, 1], delta[:, 0])
    start = np.rint((angle / np.pi - .5) * half).astype(int)
    arc = start[:, None] + np.arange(half + 1)
    paths = []
    for i in range(0, len(arc), 512):
        j = min(i + 512, len(arc))
        caps = np.concatenate((p[i+1:j+1, None] + disk[arc[i:j] % (2*half)],
                               p[i:j, None] - disk[arc[i:j] % (2*half)]), axis=1)
        paths.extend(md.CrossSection(caps, md.FillRule.Positive).to_polygons())
    section = md.CrossSection(paths, md.FillRule.Positive).simplify(tol * .45)
    loops = [np.asarray(r) for r in section.to_polygons() if len(r) >= 3]
    if not loops:
        raise ValueError("Pincel sem área. Aumente o diâmetro.")
    return loops


def inside_paths(uv, paths):
    result = np.zeros(len(uv), bool)
    for path in paths:
        result ^= polygon_test(uv, path)
    return result
