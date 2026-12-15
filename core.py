"""Geometria em milímetros, índices 32 bits, máscaras independentes da câmera."""

import json, re
from safeio import atomic_file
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


@dataclass
class Layer:
    name: str
    slot: int
    visible: bool = True
    marks: list = field(default_factory=list)

    vector: dict | None = None
    under: list = field(default_factory=list)

    def mask(self, n):
        a = np.zeros(n, bool)
        for m in self.marks:
            if m.op == 2:
                a[m.ids] ^= True
            else:
                a[m.ids] = m.op == 0
        return a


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
        self.groups = {}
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
        for l in self.layers:
            if l.visible:
                for patch in l.under:
                    s[patch.ids] = patch.op
                s[l.mask(len(s))] = l.slot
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
        layers = []
        for i, l in enumerate(self.layers):
            marks = []
            for j, m in enumerate(l.marks):
                key = f"m{i}_{j}"
                arrays[key] = m.ids
                marks.append([m.name, m.op, key])
            if l.vector is not None:
                arrays[f"vector_{i}"] = json.dumps(l.vector, allow_nan=False)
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
            for i, layer in enumerate(m.layers):
                if f"vector_{i}" in z:
                    from vectors import validate

                    layer.vector = json.loads(str(z[f"vector_{i}"]))
                    validate(layer.vector)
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
            m.slots()
            return m


def edgekeys(f):
    a = f.T.astype(np.int64)
    b = np.roll(a, -1, axis=0)
    return ((np.minimum(a, b) << 32) | np.maximum(a, b)).ravel()


def split(model, paths, frame, mode):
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
        return section.extrude(2 * d).translate([0, 0, -d]).transform(frame)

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
    return parts
