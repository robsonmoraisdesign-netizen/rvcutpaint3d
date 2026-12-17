"""Partição por filamento dos sólidos ou pela projeção da pintura visível."""

import manifold3d as md
import numpy as np

from core import Model
from painting import Picker


def _check(solid):
    if (solid.status() != md.Error.NoError or solid.is_empty()
            or not np.isfinite(solid.volume()) or solid.volume() <= 0):
        raise ValueError("A separação por cores exige sólidos fechados e orientados para fora.")


def _partition(solid, basis, add):
    mesh = solid.to_mesh()
    slots = np.asarray(mesh.face_id)
    if len(slots) != len(mesh.tri_verts):
        raise ValueError("Não foi possível identificar as cores de todas as faces.")
    if slots.min() == slots.max():
        add(int(slots[0]), solid)
        return
    m = Model(mesh.vert_properties[:, :3].copy(), mesh.tri_verts.copy())
    ids = Picker(m).project(basis, lambda uv: np.ones(len(uv), bool))
    if len(ids) > 250000:
        raise ValueError("Mais de 250 mil faces visíveis. Reduza a malha antes de separar.")
    uv = ((m.p.astype(float) - m.center) @ basis[:, :2])[m.f[ids]]
    u, v = uv[:, 1] - uv[:, 0], uv[:, 2] - uv[:, 0]
    positive = u[:, 0] * v[:, 1] > u[:, 1] * v[:, 0]
    visible = slots[ids][positive]
    uv = uv[positive]
    sections = []
    for slot in np.unique(visible):
        section = md.CrossSection(uv[visible == slot], md.FillRule.Positive)
        if not section.is_empty():
            sections.append((section.area(), int(slot), section))
    if not sections:
        raise ValueError("Nenhuma face visível. Gire o modelo e tente outra vista.")
    # The largest visible patch takes the residual volume. Splitting the
    # remainder avoids creating any intersections or dropping thin features.
    sections.sort(key=lambda item: item[:2])
    frame = np.column_stack((basis, m.center))
    d = m.size * 2
    rest = solid
    for _, slot, section in sections[:-1]:
        tool = section.extrude(2*d).translate([0, 0, -d]).transform(frame)
        part, rest = rest.split(tool)
        _check(part)
        _check(rest)
        add(slot, part)
    add(sections[-1][1], rest)


def separate_colors(m, basis):
    """Keep isolated monochrome bodies, cut mixed ones through the current view."""
    basis = np.asarray(basis, float)
    if (basis.shape != (3, 3) or not np.isfinite(basis).all()
            or not np.allclose(basis.T @ basis, np.eye(3), atol=1e-6)
            or np.linalg.det(basis) < 0):
        raise ValueError("Vista inválida para a separação.")
    if len(m.f) > 2000000:
        raise ValueError("Reduza para até 2 milhões de faces antes de separar as cores.")
    colors = m.slots()
    if colors.min() == colors.max():
        raise ValueError("Pinte pelo menos duas cores ou escolha um corte desenhado.")
    mesh = md.Mesh(m.p.copy(), m.f.astype('I'), face_id=colors.astype('I'))
    mesh.merge()
    solid = md.Manifold(mesh)
    _check(solid)
    bodies = solid.decompose()
    if len(bodies) > 512:
        raise ValueError("Muitos corpos. Separe até 512 de cada vez.")
    # An inward-facing shell is a cavity, not an independent printable body.
    if any(body.volume() <= 0 for body in bodies):
        bodies = [solid]
    groups = {}

    def add(slot, piece):
        groups.setdefault(slot, []).append(piece)

    for body in bodies:
        _partition(body, basis, add)
    if len(groups) < 2:
        raise ValueError("Só uma cor visível. Gire para mostrar outra cor e tente novamente.")
    parts, slots = {}, {}
    for slot, group in sorted(groups.items()):
        name = f"Cor_{slot + 1:02d}"
        part = group[0] if len(group) == 1 else md.Manifold.compose(group)
        _check(part)
        parts[name], slots[name] = part, slot
    if not np.isclose(sum(p.volume() for p in parts.values()), solid.volume(), rtol=1e-5, atol=1e-9):
        raise ValueError("A soma dos volumes mudou. Experimente outra vista.")
    return parts, slots
