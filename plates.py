"""Persist aligned cut snapshots. Plate translations never affect the assembly."""
from dataclasses import dataclass
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

import manifold3d as md
import numpy as np

from core import Model
from formats import write3mf, write_parts
from safeio import atomic_file


@dataclass(frozen=True, eq=False)
class Piece:
    name: str
    slot: int
    p: np.ndarray
    f: np.ndarray

    def solid(self):
        return md.Manifold(md.Mesh(self.p, self.f.astype("I")))


def pieces(parts, slots):
    result = []
    for name, solid in parts.items():
        mesh = solid.to_mesh()
        result.append(Piece(name, int(slots[name]), mesh.vert_properties[:, :3].copy(),
                            mesh.tri_verts.astype("i")))
    return result


def validate(name, slot, palette):
    if (not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", name)
            or type(slot) is not int or not 0 <= slot < len(palette)):
        raise ValueError("Nome ou filamento inválido no corte.")


def save_parts(arrays, parts, palette):
    arrays["cut_parts"] = json.dumps([[p.name, p.slot] for p in parts])
    for i, piece in enumerate(parts):
        validate(piece.name, piece.slot, palette)
        arrays[f"cut_p{i}"] = piece.p
        arrays[f"cut_f{i}"] = piece.f


def load_parts(z, palette):
    records = json.loads(str(z["cut_parts"]))
    if not isinstance(records, list) or not 1 <= len(records) <= 15:
        raise ValueError("Lista de peças inválida.")
    result = []
    for i, record in enumerate(records):
        if not isinstance(record, list) or len(record) != 2:
            raise ValueError("Peça inválida.")
        name, slot = record
        validate(name, slot, palette)
        if any(piece.name.casefold() == name.casefold() for piece in result):
            raise ValueError("Peças duplicadas.")
        p, f = z[f"cut_p{i}"], z[f"cut_f{i}"]
        if (p.ndim != 2 or f.ndim != 2 or p.shape[1] != 3 or f.shape[1] != 3
                or p.dtype != np.float32 or f.dtype != np.int32 or not len(f)
                or not np.isfinite(p).all() or f.min() < 0 or f.max() >= len(p)):
            raise ValueError("Malha de corte inválida.")
        piece = Piece(name, slot, p, f)
        solid = piece.solid()
        if solid.status() != md.Error.NoError or not solid.volume() > 0:
            raise ValueError("A peça salva não é um sólido fechado.")
        result.append(piece)
    return result


def groups(model):
    return {s: [p for p in model.parts if p.slot == s]
            for s in sorted({p.slot for p in model.parts})}


def layout(model, key):
    """Pack disconnected shells by XY bounds, maintaining their orientation."""
    vertices, triangles, colors, beds = [], [], [], []
    count = 0

    def append(p, f, slot):
        nonlocal count
        vertices.append(p)
        triangles.append(f + count)
        colors.append(np.full(len(f), slot, dtype="B"))
        count += len(p)

    if key == "assembly":
        for part in model.parts:
            append(part.p, part.f, part.slot)
    else:
        offset = 0.
        for s, items in groups(model).items():
            if key != "all" and key != s:
                continue
            x, width = 5., 0.
            for part in items:
                bodies = part.solid().decompose()
                if any(b.volume() <= 0 for b in bodies):
                    bodies = [part.solid()]
                for body in bodies:
                    mesh = body.to_mesh()
                    p = mesh.vert_properties[:, :3]
                    span = np.ptp(p, axis=0)
                    append(p - p.min(0) + [offset+x, 5., 0.], mesh.tri_verts.astype("i"), s)
                    x += float(span[0]) + 5
                    width = max(width, float(span[1]) + 10)
            beds.append((offset, x, width, s))
            offset += x + 12
    return Model(np.vstack(vertices), np.vstack(triangles), np.concatenate(colors),
                 model.colors), beds


def export_plates(m, path):
    with TemporaryDirectory() as root, atomic_file(path) as out, ZipFile(
            out, "w", ZIP_DEFLATED) as z:
        for i, slot in enumerate(groups(m), 1):
            plate, _ = layout(m, slot)
            name = f"Mesa_{i:02}_F{slot+1:02}_{m.colors[slot][1:]}"
            file = Path(root) / (name + ".3mf")
            write3mf(plate, file)
            z.write(file, file.name)
        file = Path(root) / "aligned.zip"
        write_parts({p.name: p.solid() for p in m.parts}, file)
        with ZipFile(file) as aligned:
            for name in aligned.namelist():
                z.writestr("Montagem/" + name, aligned.read(name))


def grid(view, beds):
    from vtkmodules.vtkFiltersSources import vtkPlaneSource
    from vtkmodules.vtkRenderingCore import vtkPolyDataMapper, vtkActor

    for actor in getattr(view, "bed_actors", []):
        view.r.RemoveActor(actor)
    view.bed_actors = []
    for offset, width, height, slot in beds:
        plane = vtkPlaneSource()
        plane.SetOrigin(offset, 0, -.04)
        plane.SetPoint1(offset + width, 0, -.04)
        plane.SetPoint2(offset, height, -.04)
        plane.SetResolution(min(100, max(4, round(width/10))), min(100, max(4, round(height/10))))
        mapper = vtkPolyDataMapper()
        mapper.SetInputConnection(plane.GetOutputPort())
        actor = vtkActor()
        actor.SetMapper(mapper)
        prop = actor.GetProperty()
        prop.SetRepresentationToWireframe()
        prop.SetColor(.53, .59, .72)
        prop.SetOpacity(.55)
        prop.LightingOff()
        view.r.AddActor(actor)
        view.bed_actors.append(actor)
