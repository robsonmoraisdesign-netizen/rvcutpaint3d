"""Geometria em milímetros, índices 32 bits, máscaras independentes da câmera."""

import json, re
from safeio import atomic_file
from bisect import bisect_left
from dataclasses import dataclass, field
import numpy as np
import manifold3d as md
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import breadth_first_order

COLORS = ["#DBE4EF", "#12B294", "#FF7849", "#374365", "#F5BA48", "#975FDB"]


@dataclass
class Mark:
    name: str
    op: int
    ids: np.ndarray

    def __post_init__(self):
        # Face IDs represent a set. Queries use binary search, including on
        # older projects where flood-fill results were stored in visit order.
        ids = np.asarray(self.ids)
        if ids.ndim == 1 and ids.dtype.kind in "iu" and np.any(ids[1:] <= ids[:-1]):
            ids = np.unique(ids)
        self.ids = ids


@dataclass
class Layer:
    name: str
    slot: int
    visible: bool = True
    marks: list = field(default_factory=list)

    vector: dict | None = None
    under: list = field(default_factory=list)
    folder: str = ""
    filled: bool = True
    origin: bool = False

    def contains(self, face):
        """Query a single face without allocating a model-sized mask."""
        inverted = False
        for mark in reversed(self.marks):
            ids = mark.ids
            i = bisect_left(ids, face)
            if i < len(ids) and ids[i] == face:
                if mark.op != 2:
                    return (mark.op == 0) != inverted
                inverted = not inverted
        return inverted

    def _write_mask(self, a):
        if len(self.marks) == 1 and self.marks[0].op == 0:
            a[self.marks[0].ids] = True
            return
        for m in self.marks:
            if m.op == 2:
                a[m.ids] ^= True
            else:
                a[m.ids] = m.op == 0

    def mask(self, n):
        a = np.zeros(n, bool)
        self._write_mask(a)
        return a


MAX_SURFACE_NODES = 500_000


def _folder_options(folders, options, layer_count, native):
    if (
        type(native) is not bool
        or not isinstance(folders, list)
        or any(not isinstance(name, str) or not name.strip() for name in folders)
        or len(set(folders)) != len(folders)
        or not isinstance(options, list)
        or len(options) != layer_count
    ):
        raise ValueError("Pastas de camadas inválidas.")
    valid = set(folders) | {""}
    for item in options:
        if (
            not isinstance(item, list)
            or len(item) != 3
            or not isinstance(item[0], str)
            or item[0] not in valid
            or type(item[1]) is not bool
            or type(item[2]) is not bool
        ):
            raise ValueError("Pasta ou preenchimento de camada inválido.")


def _save_vector(arrays, i, doc, budget):
    if not isinstance(doc, dict):
        raise ValueError("Dados vetoriais inválidos.")
    if doc.get("kind") != "surface":
        from vectors import validate

        validate(doc)
        arrays[f"vector_{i}"] = json.dumps(doc, allow_nan=False)
        return budget
    # Keep all absolute XYZ control points at full precision in one numerical
    # array. A large JSON string would occupy four bytes per character in NPZ.
    paths, closed = doc.get("paths"), doc.get("closed")
    if (
        not isinstance(paths, list)
        or not isinstance(closed, list)
        or len(paths) != len(closed)
        or len(paths) > budget // 2
        or any(type(c) is not bool for c in closed)
    ):
        raise ValueError("Lista de curvas ou fechamentos inválida.")
    rings = []
    for path in paths:
        if (
            not isinstance(path, (list, np.ndarray))
            or (isinstance(path, np.ndarray) and not path.ndim)
            or not 2 <= len(path) <= budget
        ):
            raise ValueError("Quantidade de nós inválida ou limite excedido.")
        ring = np.asarray(path)
        if (
            ring.shape != (len(path), 3, 3)
            or ring.dtype.kind not in "fiu"
            or not np.isfinite(ring).all()
        ):
            raise ValueError("Coordenadas vetoriais inválidas.")
        budget -= len(path)
        rings.append(ring)
    arrays[f"nodes_{i}"] = (
        np.concatenate(rings, dtype=np.float64) if rings else np.empty((0, 3, 3))
    )
    arrays[f"lengths_{i}"] = np.asarray([len(r) for r in rings], dtype=np.int32)
    arrays[f"closed_{i}"] = np.asarray(closed, dtype=bool)
    metadata = {k: v for k, v in doc.items() if k not in ("paths", "closed")}
    arrays[f"vector_{i}"] = json.dumps(metadata, allow_nan=False)
    return budget


def _load_vector(z, i, budget):
    doc = json.loads(str(z[f"vector_{i}"]))
    if not isinstance(doc, dict):
        raise ValueError("Dados vetoriais inválidos.")
    if doc.get("kind") != "surface":
        from vectors import validate

        validate(doc)
        return doc, budget
    try:
        lengths = z[f"lengths_{i}"]
        closed = z[f"closed_{i}"]
        if (
            lengths.ndim != 1
            or lengths.dtype.kind not in "iu"
            or len(lengths) > budget // 2
            or np.any(lengths < 2)
            or np.any(lengths > budget)
            or closed.shape != lengths.shape
            or closed.dtype.kind != "b"
        ):
            raise ValueError("Lista de curvas ou fechamentos inválida.")
        count = int(lengths.sum(dtype=np.int64))
        if count > budget:
            raise ValueError("Limite de nós do projeto excedido.")
        nodes = z[f"nodes_{i}"]
        if (
            nodes.shape != (count, 3, 3)
            or nodes.dtype.kind not in "fiu"
            or not np.isfinite(nodes).all()
        ):
            raise ValueError("Coordenadas vetoriais inválidas.")
    except KeyError as exc:
        raise ValueError("Faltam dados da curva de superfície.") from exc
    doc["paths"] = []
    doc["closed"] = closed.tolist()
    start = 0
    for length in lengths:
        end = start + int(length)
        doc["paths"].append(nodes[start:end].tolist())
        start = end
    return doc, budget - count


class Model:
    def __init__(self, p, f, base=None, palette=None):
        self.p = np.ascontiguousarray(p, np.float32).reshape(-1, 3)
        self.f = np.ascontiguousarray(f, np.int32).reshape(-1, 3)
        if (
            not self.f.size
            or not np.isfinite(self.p).all()
            or self.f.min() < 0
            or self.f.max() >= len(self.p)
        ):
            raise ValueError("Malha inválida ou vazia")
        self.base = (
            np.zeros(len(self.f), np.uint8)
            if base is None
            else np.asarray(base, np.uint8)
        )
        self.colors = list(palette or COLORS)[:15]
        while len(self.colors) <= min(14, self.base.max()):
            self.colors.append(COLORS[len(self.colors) % 6])
        if len(self.base) != len(self.f):
            raise ValueError("Número inválido de cores por face")
        self.layers = [Layer("Camada 1", 0 if np.all(self.base == 1) else 1)]
        self.parts = []
        self.groups = {}
        self.folders = []
        self.native = False
        if len(self.colors) == 1:
            self.colors.append(COLORS[1])
        self.center = (self.p.min(0) + self.p.max(0)) * 0.5
        self.size = float(np.linalg.norm(np.ptp(self.p, axis=0)))
        if not self.size:
            raise ValueError("Modelo sem extensão")
        self.edges = None
        self.warning = ""

    def slots(self):
        s = self.base.copy()
        s[s >= len(self.colors)] = 0
        scratch = None
        for layer in self.layers:
            if not layer.visible or not layer.filled:
                continue
            for patch in layer.under:
                s[patch.ids] = patch.op
            marks = layer.marks
            if not marks:
                continue
            if len(marks) == 1:
                if marks[0].op in (0, 2):
                    s[marks[0].ids] = layer.slot
                continue
            if all(mark.op == 0 for mark in marks):
                for mark in marks:
                    s[mark.ids] = layer.slot
                continue
            # Subtractions and inversions affect their own layer only. Reuse
            # a single scratch mask and clear only touched faces on sparse edits.
            if scratch is None:
                scratch = np.zeros(len(s), bool)
            layer._write_mask(scratch)
            if sum(len(mark.ids) for mark in marks) < len(s) // 8:
                for mark in marks:
                    ids = mark.ids
                    s[ids[scratch[ids]]] = layer.slot
                    scratch[ids] = False
            else:
                s[scratch] = layer.slot
                scratch.fill(False)
        return s

    def refine(self):
        # Uma aresta compartilhada recebe um único vértice, evitando fendas.
        n = len(self.f)
        keys = edgekeys(self.f)
        e, idx = np.unique(keys, return_inverse=True)
        mid = (self.p[e >> 32] + self.p[e & 0xFFFFFFFF]) * 0.5
        a, b, c = self.f.T
        x, y, z = idx.reshape(3, n).astype(np.int32) + len(self.p)
        faces = np.column_stack((a, x, z, x, b, y, z, y, c, x, y, z)).reshape(-1, 3)
        pts = np.vstack((self.p, mid))
        for l in self.layers:
            for m in l.marks + l.under:
                m.ids = (4 * m.ids[:, None] + np.arange(4, dtype=np.int32)).ravel()
        self.groups = {
            k: (4 * ids[:, None] + np.arange(4, dtype=np.int32)).ravel()
            for k, ids in self.groups.items()
        }
        self.p, self.f, self.base, self.edges = pts, faces, self.base.repeat(4), None

    def flood(self, seed, angle=180, block=None):
        if self.edges is None:
            k = edgekeys(self.f)
            i = k.argsort()
            eq = k[i[1:]] == k[i[:-1]]
            self.edges = (
                i[:-1][eq].astype(np.int32) % len(self.f),
                i[1:][eq].astype(np.int32) % len(self.f),
            )
        a, b = self.edges
        if block is not None:
            keep = ~(block[a] | block[b])
            a, b = a[keep], b[keep]
        if angle < 180:
            v = self.p[self.f]
            ns = np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0])
            ns /= np.maximum(np.linalg.norm(ns, axis=1, keepdims=True), 1e-20)
            keep = (
                np.einsum("ij,ij->i", ns[a], ns[b]) >= np.cos(np.radians(angle)) - 1e-6
            )
            a, b = a[keep], b[keep]
        graph = csr_matrix(
            (np.ones(len(a), np.uint8), (a, b)), shape=(len(self.f),) * 2
        )
        return breadth_first_order(
            graph, seed, directed=False, return_predecessors=False
        ).astype(np.int32)

    def save(self, path):
        arrays = dict(p=self.p, f=self.f, base=self.base)
        if self.parts:
            from plates import save_parts
            save_parts(arrays, self.parts, self.colors)
        options = [[l.folder, l.filled, l.origin] for l in self.layers]
        _folder_options(self.folders, options, len(self.layers), self.native)
        arrays["native"] = json.dumps(self.native)
        arrays["folders"] = json.dumps(self.folders)
        arrays["layer_options"] = json.dumps(options)
        budget = MAX_SURFACE_NODES
        layers = []
        for i, l in enumerate(self.layers):
            marks = []
            for j, m in enumerate(l.marks):
                key = f"m{i}_{j}"
                arrays[key] = m.ids
                marks.append([m.name, m.op, key])
            if l.vector is not None:
                budget = _save_vector(arrays, i, l.vector, budget)
                arrays[f"under_{i}"] = np.array([t.op for t in l.under], dtype="i")
                for j, t in enumerate(l.under):
                    arrays[f"patch_{i}_{j}"] = t.ids
            layers.append([l.name, l.slot, l.visible, marks])
        arrays["group_names"] = json.dumps(list(self.groups))
        for i, ids in enumerate(self.groups.values()):
            arrays[f"group_{i}"] = ids
        with atomic_file(path) as out:
            np.savez_compressed(out, meta=json.dumps([self.colors, layers]), **arrays)

    @staticmethod
    def load(path):
        with np.load(path, allow_pickle=False) as z:
            colors, layers = json.loads(str(z["meta"]))
            if (
                not isinstance(colors, list)
                or not 1 <= len(colors) <= 15
                or any(
                    not isinstance(c, str) or not re.fullmatch("#[0-9a-fA-F]{6}", c)
                    for c in colors
                )
            ):
                raise ValueError("Paleta inválida.")
            p, f, base = z["p"], z["f"], z["base"]
            if (
                p.ndim != 2
                or p.shape[1] != 3
                or p.dtype.kind not in "fiu"
                or f.ndim != 2
                or f.shape[1] != 3
                or f.dtype.kind not in "iu"
                or not len(f)
                or f.max() >= len(p)
                or f.min() < 0
                or base.shape != (len(f),)
                or base.dtype.kind not in "iu"
                or base.max() >= len(colors)
                or base.min() < 0
            ):
                raise ValueError("Dados de malha ou filamentos inválidos.")
            m = Model(p, f, base, colors)
            m.layers = [
                Layer(n, s, v, [Mark(t, o, z[k]) for t, o, k in ms])
                for n, s, v, ms in layers
            ]
            if not m.layers or any(
                type(l.slot) != int or not 0 <= l.slot < len(colors) for l in m.layers
            ):
                raise ValueError("Projeto inválido")
            fields = ("native", "folders", "layer_options")
            if any(field in z for field in fields):
                if not all(field in z for field in fields):
                    raise ValueError("Estrutura de pastas incompleta.")
                m.native = json.loads(str(z["native"]))
                m.folders = json.loads(str(z["folders"]))
                options = json.loads(str(z["layer_options"]))
                _folder_options(m.folders, options, len(m.layers), m.native)
                for layer, (folder, filled, origin) in zip(m.layers, options):
                    layer.folder, layer.filled, layer.origin = folder, filled, origin
            budget = MAX_SURFACE_NODES
            for i, layer in enumerate(m.layers):
                if f"vector_{i}" in z:
                    layer.vector, budget = _load_vector(z, i, budget)
                    slots = z[f"under_{i}"]
                    if (
                        slots.ndim != 1
                        or slots.dtype.kind not in "iu"
                        or len(slots) > len(colors)
                    ):
                        raise ValueError("Cores de fundo inválidas.")
                    for j, s in enumerate(slots):
                        ids = z[f"patch_{i}_{j}"]
                        if (
                            not 0 <= s < len(colors)
                            or ids.ndim != 1
                            or ids.dtype.kind not in "iu"
                            or np.any(ids < 0)
                            or np.any(ids >= len(f))
                        ):
                            raise ValueError("Fundo vetorial inválido.")
                        layer.under.append(
                            Mark("Repor vizinha", int(s), ids.astype("i"))
                        )
                if (
                    not isinstance(layer.name, str)
                    or type(layer.slot) != int
                    or type(layer.visible) != bool
                ):
                    raise ValueError("Camada inválida.")
                for mark in layer.marks:
                    ids = mark.ids
                    if (
                        type(mark.op) != int
                        or mark.op not in (0, 1, 2)
                        or not isinstance(mark.name, str)
                        or ids.ndim != 1
                        or ids.dtype.kind not in "iu"
                        or np.any(ids < 0)
                        or np.any(ids >= len(f))
                    ):
                        raise ValueError("Marcação inválida.")
                    mark.ids = ids.astype(np.int32, copy=False)
            if "group_names" in z:
                for i, name in enumerate(json.loads(str(z["group_names"]))):
                    ids = z[f"group_{i}"]
                    if (
                        ids.ndim != 1
                        or ids.dtype.kind not in "iu"
                        or np.any(ids < 0)
                        or np.any(ids >= len(m.f))
                    ):
                        raise ValueError("Grupo inválido.")
                    m.groups[name] = ids.astype("i")
            if "cut_parts" in z:
                from plates import load_parts
                m.parts = load_parts(z, colors)
            m.slots()
            return m


def edgekeys(f):
    a = f.T.astype(np.int64)
    b = np.roll(a, -1, axis=0)
    return ((np.minimum(a, b) << 32) | np.maximum(a, b)).ravel()


def region_paths(model, seed, basis):
    """Connected patch of the displayed colour. Project front-facing facets."""
    slots = model.slots()
    ids = model.flood(seed, block=slots != slots[seed])
    tri = (model.p[model.f[ids]].astype(float) - model.center) @ basis
    u, v = tri[:, 1, :2] - tri[:, 0, :2], tri[:, 2, :2] - tri[:, 0, :2]
    tri = tri[u[:, 0] * v[:, 1] > u[:, 1] * v[:, 0]]
    if not len(tri) or len(tri) > 250000:
        raise ValueError("Gire a região para a câmera ou escolha uma região menor.")
    section = md.CrossSection(tri[:, :, :2].copy(), md.FillRule.Positive)
    paths = [np.vstack((p, p[0])) for p in section.to_polygons() if len(p) >= 3]
    if not paths:
        raise ValueError("Nenhuma área projetada.")
    return paths, float(tri[:, :, 2].max())


def split(model, paths, frame, mode, depth=None, front=None):
    frame = np.asarray(frame, float)
    if (
        mode not in (0, 1, 2, 3)
        or frame.shape != (3, 4)
        or not np.isfinite(frame).all()
        or not paths
        or (mode in (0, 2) and len(paths) != 2)
        or (mode == 1 and len(paths) > 2)
    ):
        raise ValueError("Confira o modo e a quantidade de contornos.")
    paths = [np.asarray(p, float) for p in paths]
    if any(
        p.ndim != 2
        or p.shape[1] != 2
        or len(p) < (2 if mode == 0 else 3)
        or not np.isfinite(p).all()
        for p in paths
    ):
        raise ValueError("Contorno incompleto ou inválido.")
    if depth is not None and (
        not np.isfinite(depth)
        or depth <= 0
        or (front is not None and not np.isfinite(front))
    ):
        raise ValueError("Profundidade inválida.")
    mesh = md.Mesh(model.p.copy(), model.f.astype(np.uint32))
    mesh.merge()
    solid = md.Manifold(mesh)
    if solid.status() != md.Error.NoError or solid.volume() <= 0:
        raise ValueError("O corte precisa de uma malha fechada e orientada para fora.")

    def tool(lines):
        section = (
            md.CrossSection.even_odd(lines)
            if hasattr(md.CrossSection, "even_odd")
            else md.CrossSection(lines, md.FillRule.EvenOdd)
        )
        if section.is_empty():
            raise ValueError("Contorno sem área.")
        d = model.size * 2
        bottom = -d
        if depth is not None:
            top = (
                front
                if front is not None
                else ((model.p - model.center) @ frame[:, 2]).max()
            )
            bottom = max(-d, top - depth)
        return section.extrude(d - bottom).translate([0, 0, bottom]).transform(frame)

    if mode == 2:
        a, rest = solid.split(tool(paths[:1]))
        b, middle = rest.split(tool(paths[1:]))
        parts = dict(meio=middle, lado_A=a, lado_B=b)
    else:
        if mode == 0:
            a, b = paths
            distance = lambda c: (
                np.linalg.norm(a[-1] - c[0]) + np.linalg.norm(a[0] - c[-1])
            )
            paths = [np.vstack([a, min([b, b[::-1]], key=distance)])]
        inside, outside = solid.split(tool(paths))
        parts = dict(recorte=inside, restante=outside)
    if any(
        p.is_empty() or p.status() != md.Error.NoError or p.volume() <= 0
        for p in parts.values()
    ):
        raise ValueError("Uma peça ficou vazia. Reposicione os contornos.")
    if not np.isclose(
        sum(p.volume() for p in parts.values()), solid.volume(), rtol=1e-5
    ):
        raise ValueError("A soma dos volumes mudou. Revise o corte.")
    return parts
