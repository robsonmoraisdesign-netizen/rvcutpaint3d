import math
import direct
import native_masks
from shapes import shape_nodes
import numpy as np
from PySide6.QtCore import Qt, QPointF, Signal
from PySide6.QtGui import QImage, QPainter, QPainterPath, QPen, QColor
from PySide6.QtWidgets import QWidget
import vtkmodules.vtkRenderingOpenGL2  # noqa: F401 - registra o backend OpenGL do VTK
from vtkmodules.vtkFiltersCore import vtkPolyDataNormals
from vtkmodules.vtkRenderingCore import (
    vtkRenderer,
    vtkRenderWindow,
    vtkPolyDataMapper,
    vtkActor,
    vtkWindowToImageFilter,
)
from vtkmodules.util.numpy_support import vtk_to_numpy, numpy_to_vtk
from formats import polydata
from painting import (
    Picker,
    Surface,
    polygon_test,
    stroke_test, brush_paths, inside_paths,
    join_band,
    cubic,
    local_refine, align_boundary, curve_steps, canvas_step,
    conform,
    refine_stroke,
)

left, right = Qt.LeftButton, Qt.RightButton


def xy(q):
    return np.array([q.x(), q.y()])


def point(a):
    return QPointF(*a)


def length(v):
    return np.linalg.norm(v)


class View(QWidget):
    picked_face = Signal(int)
    dropped = Signal(int, int)
    curve_edit = Signal(int, object, object)
    selected = Signal(object, bool)
    clicked = Signal(int)
    notice = Signal(str)
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.setAcceptDrops(True)
        direct.set_curves(self, None)
        self.guides = []
        self.setMinimumSize(400, 350)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.r = vtkRenderer()
        self.w = vtkRenderWindow()
        self.w.SetOffScreenRendering(1)
        self.w.SetMultiSamples(0)
        self.r.UseFXAAOn()
        self.coverage = None
        self.coverage_image = None
        self.w.AddRenderer(self.r)
        self.mapper = vtkPolyDataMapper()
        self.mapper.SetScalarModeToUseCellData()
        self.mapper.SetColorModeToDirectScalars()
        self.actor = vtkActor()
        self.actor.SetMapper(self.mapper)
        self.actor.GetProperty().SetInterpolationToPhong()
        self.r.AddActor(self.actor)
        self.actor.GetProperty().SetAmbient(0.27)
        self.actor.GetProperty().SetDiffuse(0.78)
        self.cam = self.r.GetActiveCamera()
        self.cam.ParallelProjectionOn()
        self.tool = 0
        self.cut = -1
        self.cut_depth = 0
        self.nodes = []
        self.cut_front = None
        self.cut_basis = None
        self.cut_slot = None
        self.paths = []
        self.drag = None
        self.brush_mm = 4.0
        self.isolated = None
        self.through = False
        self.cursorpos = None
        self.img = None
        self.m = None
        self.snap = False
        self.shape_mode = ""
        self.sides = 6
        self.shift = False
        self.blank = False
        self.magnet = False
        self.prepared_picker = None
        self.guide_key = None
        self.offset = 0
        self.multiple = 0
        self.invert = False
        self.plane = None
        self.pending = []
        self.adaptive = True
        self.detail_mm = 0.025
        self.used_fallback = False
        self.prepared = None
        self.surface = None
        self.review = None
        self.feedback = QColor("#12B294")

    def load(self, m, fit=True, picker=None, redraw=True):
        direct.set_curves(self, None)
        self.guides = []
        self.review = None
        self.m = m
        self.prepared = None
        if picker is not None and getattr(self, "picker", None) is picker:
            picker.m = m
        else:
            # Lighting only. Split normals at hard corners on a display copy.
            # Retain cell order so masks, picking and exports stay on m.
            normals = vtkPolyDataNormals()
            normals.SetInputData(polydata(m))
            normals.SetFeatureAngle(35)
            normals.SplittingOn()
            normals.ConsistencyOff()
            normals.ComputePointNormalsOn()
            normals.ComputeCellNormalsOff()
            normals.Update()
            self.poly = normals.GetOutput()
            self.mapper.SetInputData(self.poly)
            self.surface = None
        self.picker = picker or Picker(m)
        self.prepared_picker = None
        self.clear()
        if fit:
            self.yaw, self.pitch = 0, 0.17
            self.mag = 1
            self.pan = np.zeros(2)
        if redraw:
            self.recolor()

    def review_side(self, opposite=False):
        ids, alt, subtract = self.review
        if opposite:
            ids, alt = alt, ids
            self.review = (ids, alt, subtract)
        self.recolor()
        self.notice.emit(
            "Prévia da região · clique no outro lado para trocar · Enter aplica · Esc cancela."
        )
        self.changed.emit()

    def recolor(self):
        self.rgb = np.array([QColor(c).getRgb()[:3] for c in self.m.colors], np.uint8)[
            self.m.slots()
        ]
        if self.isolated is not None:
            self.rgb[self.m.slots() != self.isolated] = [64, 61, 78]
        if self.review is not None:
            ids = self.review[0]
            self.rgb[ids] = self.rgb[ids] * 0.23 + np.array([255, 193, 66]) * 0.77
        self.poly.GetCellData().SetScalars(numpy_to_vtk(self.rgb))
        self.render()

    def basis(self):
        y, p = self.yaw, self.pitch
        x = np.array([math.cos(y), math.sin(y), 0])
        z = np.array(
            [math.sin(y) * math.cos(p), -math.cos(y) * math.cos(p), math.sin(p)]
        )
        return np.column_stack((x, np.cross(z, x), z))

    @property
    def brush(self):
        return self.brush_mm / self.factor()

    def factor(self):
        return self.m.size * 1.02 / min(self.width(), self.height()) / self.mag

    def origin(self):
        return np.array([self.width(), self.height()]) * 0.5

    def local(self, v):
        return (v - self.origin()) * self.factor() * [1, -1] + self.pan

    def screen(self, v):
        return (v - self.pan) * [1, -1] / self.factor() + self.origin()

    def raster(self):
        w, h = self.width(), self.height()
        self.w.SetSize(w, h)
        b = self.basis()
        focus = self.m.center + b[:, :2] @ self.pan
        self.cam.SetFocalPoint(*focus)
        self.cam.SetPosition(*(focus + b[:, 2] * self.m.size * 2))
        self.cam.SetViewUp(*b[:, 1])
        self.cam.SetParallelScale(h * self.factor() / 2)
        self.cam.SetClippingRange(self.m.size * 0.1, self.m.size * 4)
        self.actor.GetProperty().SetLighting(True)
        self.r.SetGradientBackground(True)
        self.r.SetBackground(0.085, 0.105, 0.145)
        self.r.SetBackground2(0.20, 0.24, 0.31)
        self.w.Render()
        self.coverage = self.coverage_image = None
        f = vtkWindowToImageFilter()
        f.SetInput(self.w)
        f.ReadFrontBufferOff()
        f.ShouldRerenderOff()
        f.Update()
        arr = (
            vtk_to_numpy(f.GetOutput().GetPointData().GetScalars())
            .reshape(h, w, 3)[::-1]
            .copy()
        )
        return QImage(arr.data, w, h, 3 * w, QImage.Format_RGB888).copy()

    def surface_coverage(self):
        """Cache the depth silhouette once per render, not once per mouse event."""
        if self.coverage_image is None:
            z = vtkWindowToImageFilter()
            z.SetInput(self.w)
            z.SetInputBufferTypeToZBuffer()
            z.ReadFrontBufferOff()
            z.ShouldRerenderOff()
            z.Update()
            w, h = self.w.GetSize()
            depth = vtk_to_numpy(z.GetOutput().GetPointData().GetScalars()).reshape(h, w)
            self.coverage = np.ascontiguousarray((depth[::-1] < 1).astype("uint8") * 255)
            self.coverage_image = QImage(self.coverage.data, w, h, w, QImage.Format_Alpha8)
        return self.coverage_image

    def paint_on_surface(self, painter, line):
        # Composite the full round stroke once. Repeated passes do not darken
        # it and paint never spills over the background or through open holes.
        coverage = self.surface_coverage()
        bounds = coverage.rect()
        x, y = np.floor(line.min(0) - self.brush / 2 - 2).astype(int)
        x1, y1 = np.ceil(line.max(0) + self.brush / 2 + 2).astype(int)
        bounds.setCoords(max(0, int(x)), max(0, int(y)),
                         min(self.width()-1, int(x1)), min(self.height()-1, int(y1)))
        if bounds.isEmpty():
            return
        ink = QImage(bounds.size(), QImage.Format_ARGB32_Premultiplied)
        ink.fill(Qt.transparent)
        pen = QPainter(ink)
        try:
            pen.setRenderHint(QPainter.Antialiasing)
            pen.translate(-bounds.topLeft())
            self.outline(pen, line, self.feedback, False, self.brush)
            pen.setCompositionMode(QPainter.CompositionMode_DestinationIn)
            pen.drawImage(bounds, coverage, bounds)
        finally:
            pen.end()
        painter.drawImage(bounds.topLeft(), ink)

    def render(self):
        if self.m is None:
            return
        self.img = self.raster()
        self.update()

    def camera(self, y, p):
        self.yaw, self.pitch = y, p
        self.pan[:] = 0
        self.mag = 1
        self.render()

    def resizeEvent(self, event):
        self.render()

    def wheelEvent(self, e):
        a = xy(e.position())
        old = self.local(a)
        self.mag = np.clip(self.mag * 1.16 ** (e.angleDelta().y() / 120), 0.08, 200)
        self.pan += old - self.local(a)
        self.render()

    @property
    def anchored(self):
        return self.cut < 0 and self.snap and self.tool in (1, 2)

    @property
    def multi(self):
        return self.multiple if self.cut < 0 and self.tool in (1, 2, 3, 4, 5) else 0

    def clear(self):
        self.cut_front = None
        self.cut_basis = None
        self.cut_slot = None
        self.paths = []
        self.pending = []
        self.reset()

    def end_review(self):
        if self.review is not None:
            self.review = None
            self.recolor()

    def reset(self):
        self.ink = None
        self.used_fallback = False
        self.end_review()
        self.nodes = []
        self.drag = None
        if not self.pending and not self.paths:
            self.plane = self.cut_basis = None
        self.changed.emit()
        self.update()

    def cancel(self):
        if self.drag and self.drag[0] == "control":
            self.curves[self.drag[1]] = self.drag[-1]
            self.cached_key = None
        self.anchor = None
        self.pending = []
        self.reset()
        self.notice.emit("Traçado cancelado.")

    def undo_point(self):
        if self.cut == 3:
            return self.clear()
        self.end_review()
        if self.nodes:
            self.nodes.pop()
        elif self.pending:
            self.pending = []
        elif self.paths:
            self.paths.pop()
        if not self.pending and not self.nodes and not self.paths:
            self.plane = self.cut_basis = None
        self.changed.emit()
        self.update()

    def project(self, p):
        return self.screen((p - self.m.center) @ self.basis()[:, :2])

    def to_world(self, a):
        if self.anchored:
            return a
        if self.plane is None:
            return self.m.center + a @ self.basis()[:, :2].T
        return self.m.center + self.plane[:, 2] * self.offset + a @ self.plane[:, :2].T

    def input_coord(self, pos):
        if self.magnet:
            pos = direct.magnetic(self, pos)
        uv = self.local(pos)
        if self.snap and not self.anchored and (not self.nodes or self.tool in (0, 3)):
            if self.picker.hit(uv, self.basis()) is None:
                return None
        if self.anchored:
            hit = self.picker.hit(uv, self.basis())
            if hit is None:
                return None
            return [hit[1], np.zeros(3), hit[0]]
        if self.plane is None:
            self.plane = self.basis()
            if self.cut >= 0:
                self.cut_basis = self.plane
                self.cut_front = float(((self.m.p - self.m.center) @ self.plane[:, 2]).max())
        n = self.plane[:, 2]
        direction = self.basis()[:, 2]
        dot = n @ direction
        if abs(dot) < 0.015:
            return None
        origin = self.basis()[:, :2] @ uv
        hit = origin + direction * ((self.offset - n @ origin) / dot)
        return [self.plane[:, :2].T @ hit, np.zeros(2), -1]

    def shape_controls(self, nodes):
        return shape_nodes(
            self.tool,
            self.shape_mode,
            nodes[0][0],
            nodes[-1][0],
            self.sides,
            self.shift,
        )

    def points(self, nodes, closed):
        if self.tool in (4, 5):
            controls = self.shape_controls(nodes)
            if not len(controls):
                return np.array([nodes[0][0]])
            return direct.sample(
                controls, True, curve_steps(controls, self.detail_mm / 8, 48) if np.any(controls[:, 0] != controls[:, 1]) else 1
            )
        if self.tool != 2:
            return np.array([n[0] for n in nodes] + ([nodes[0][0]] if closed else []))
        if len(nodes) < 2:
            return np.array([nodes[0][0]])
        return np.vstack(
            [
                cubic(a, b, tolerance=self.detail_mm / 8)
                for a, b in zip(nodes, nodes[1:] + (nodes[:1] if closed else []))
            ]
        )

    def closed(self):
        return self.tool != 0 and self.cut != 0 and self.multi != 1

    def outline(self, painter, points, color, fill=False, width=2):
        if not len(points):
            return
        if len(points) == 1 and self.tool == 0:
            painter.setPen(Qt.NoPen)
            painter.setBrush(color)
            painter.drawEllipse(point(points[0]), width / 2, width / 2)
            return
        q = QPainterPath()
        q.moveTo(point(points[0]))
        for p in points[1:]:
            q.lineTo(point(p))
        if fill:
            q.closeSubpath()
        painter.setPen(QPen(color, width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        if fill:
            tone = QColor(self.feedback)
            tone.setAlpha(95)
            painter.setBrush(tone)
        else:
            painter.setBrush(Qt.NoBrush)
        painter.drawPath(q)

    def paintEvent(self, event):
        painter = QPainter(self)
        try:
            if self.img:
                painter.drawImage(0, 0, self.img)
            painter.setRenderHint(QPainter.Antialiasing)
            if self.cut < 0:
                if self.guides:
                    key = (
                        id(self.guides),
                        self.yaw,
                        self.pitch,
                        self.mag,
                        *self.pan,
                        self.width(),
                        self.height(),
                    )
                    if self.guide_key != key:
                        self.guide_lines = []
                        for pts in self.guides:
                            vis = direct.visible(self, pts)
                            xy = self.project(pts)
                            for run in np.split(
                                xy, np.flatnonzero(vis[:-1] != vis[1:]) + 1
                            ):
                                if len(run) > 1 and vis[0]:
                                    self.guide_lines.append(run)
                                vis = vis[len(run) :]
                        self.guide_key = key
                    for run in self.guide_lines:
                        self.outline(painter, run, QColor("#FFD66B"), False, 1.6)
                direct.overlay(self, painter)
            if self.cut >= 0 and self.paths and (self.cut != 0 or len(self.paths) == 2):
                loops = self.paths
                if self.cut == 0:
                    loops = [join_band(*loops)]
                area = QPainterPath()
                area.setFillRule(Qt.OddEvenFill)
                for loop in loops:
                    line = self.project(self.to_world(loop))
                    area.moveTo(point(line[0]))
                    for pt in line[1:]:
                        area.lineTo(point(pt))
                    area.closeSubpath()
                painter.fillPath(area, QColor(52, 248, 194, 64))
            for i, ps in enumerate(self.paths):
                self.outline(
                    painter, self.project(self.to_world(ps)), QColor("#68f8cc" if not i else "#ffa86c")
                )
                if self.cut_basis is not None and self.cut_depth and self.cut_front is not None:
                    normal = self.cut_basis[:, 2]
                    base = self.to_world(ps)
                    top = self.project(base + normal * self.cut_front)
                    bottom = self.project(base + normal * (self.cut_front - self.cut_depth))
                    self.outline(painter, top, QColor("#68f8cc"), width=1)
                    self.outline(painter, bottom, QColor("#ffb364"), width=1)
                    for j in range(0, len(ps), max(1, len(ps)//8)):
                        painter.drawLine(point(top[j]), point(bottom[j]))
            if len(self.pending):
                line = (
                    self.m.p[self.pending]
                    if self.anchored
                    else self.to_world(np.array(self.pending))
                )
                self.outline(painter, self.project(line), QColor("#ffb364"), False, 3)
            if self.nodes:
                pts = self.points(self.nodes, self.closed())
                if (
                    self.anchored
                    and len(self.nodes) >= 2
                    and (not self.drag or self.drag[0] != "edit")
                ):
                    try:
                        pts = self.m.p[
                            self.topology().trace(
                                self.nodes, self.tool == 2, self.closed()
                            )
                        ]
                    except ValueError:
                        pass
                line = self.project(self.to_world(pts))
                if self.tool == 0 and self.cut < 0 and self.img is not None:
                    self.paint_on_surface(painter, line)
                else:
                    self.outline(painter, line, QColor("#6af8db"),
                                 self.closed() and not self.anchored and not self.blank)
                if self.tool in (1, 2):
                    for i, (a, d, _) in enumerate(self.nodes):
                        painter.setPen(QPen(QColor("#ffbf76"), 1))
                        painter.setBrush(QColor("#ffbf76"))
                        if length(d):
                            e1, e2 = [
                                point(self.project(self.to_world(a + d * k)))
                                for k in (-1, 1)
                            ]
                            painter.drawLine(e1, e2)
                            for e in (e1, e2):
                                painter.drawEllipse(e, 4, 4)
                        painter.setBrush(Qt.white if i else QColor("#76ffb5"))
                        painter.drawEllipse(
                            point(self.project(self.to_world(a))),
                            5 if not i else 4,
                            5 if not i else 4,
                        )
            if self.cursorpos is not None and self.tool == 0:
                painter.setBrush(Qt.NoBrush)
                painter.setPen(Qt.white)
                painter.drawEllipse(
                    point(self.cursorpos), self.brush / 2, self.brush / 2
                )
        finally:
            painter.end()

    def topology(self):
        if self.surface is None:
            self.surface = Surface(self.m)
        return self.surface

    def finish(self, subtract=False):
        if self.review is not None:
            ids, _, subtract = self.review
            self.review = None
            self.selected.emit(ids, subtract)
            self.reset()
            self.recolor()
            return
        if not self.nodes:
            return
        closed = self.closed()
        if self.tool in (1, 2, 3) and len(self.nodes) < (3 if closed else 2):
            return self.notice.emit("Adicione mais pontos antes de concluir.")
        if self.tool in (4, 5) and len(self.nodes) < 2:
            return self.reset()
        try:
            self.used_fallback = False
            ps = self.points(self.nodes, closed)
            if self.tool in (4, 5) and len(ps) < 4:
                self.reset()
                return self.notice.emit("Arraste para definir uma forma com área.")
            if self.cut >= 0:
                if closed and not np.array_equal(ps[0], ps[-1]):
                    ps = np.vstack((ps, ps[0]))
                self.paths.append(ps)
                self.reset()
                return
            if self.anchored:
                ps = self.topology().trace(self.nodes, self.tool == 2, closed)
            if self.multi and not self.pending:
                self.pending = ps.tolist()
                self.reset()
                self.notice.emit(
                    "Primeiro contorno pronto. Desenhe o segundo para aplicar a cor."
                )
                return
            self.prepared = None
            if self.anchored:
                paths = [ps]
                if self.multi == 2:
                    paths.insert(0, np.asarray(self.pending, dtype="i"))
                elif self.multi == 1:
                    s = self.topology()
                    a = np.asarray(self.pending, dtype="i")
                    b = ps
                    dist = lambda i, j: length(self.m.p[i] - self.m.p[j])
                    if dist(a[-1], b[0]) + dist(a[0], b[-1]) > dist(
                        a[-1], b[-1]
                    ) + dist(a[0], b[0]):
                        b = b[::-1]

                    def bridge(i, j):
                        def node(k):
                            return [
                                self.m.p[k].astype(float),
                                np.zeros(3),
                                int(np.flatnonzero((self.m.f == k).any(1))[0]),
                            ]

                        return s.segment(node(i), node(j), False)[1:-1]

                    paths = [
                        np.asarray(
                            [*a, *bridge(a[-1], b[0]), *b, *bridge(b[-1], a[0]), a[0]],
                            dtype="i",
                        )
                    ]
                surface = self.topology()
                ids = surface.regions(paths)
                if (
                    not self.multi
                    and not self.invert
                    and len(ids)
                    and len(ids) >= len(self.m.f) * 0.2
                ):
                    self.review = (ids, surface.other_side, subtract)
                    self.review_side()
                    return
            else:
                if self.multi == 1:
                    ps = join_band(np.asarray(self.pending), ps)
                if self.tool == 0:
                    radius = self.brush_mm / 2
                    mask = lambda uv: stroke_test(uv, ps, radius)
                elif self.multi == 2:
                    first = np.asarray(self.pending)
                    mask = lambda uv: polygon_test(uv, ps) ^ polygon_test(uv, first)
                else:
                    mask = lambda uv: polygon_test(uv, ps)
                picker = self.picker
                if self.adaptive:
                    step = canvas_step(ps, radius if self.tool == 0 else None)
                    if self.tool == 0:
                        self.ink = brush_paths(ps, radius, self.detail_mm)
                        paths = self.ink
                        mask = lambda uv: inside_paths(uv, self.ink)
                    else:
                        paths = [ps, first] if self.multi == 2 else [ps]
                    refined = None
                    fallback = False
                    if native_masks.surface is not None:
                        try:
                            refined = conform(self.m, self.plane, paths)
                        except ValueError:
                            # Keep the original radius and vector on numerical
                            # failure. Never refine an unbounded large mesh.
                            if len(self.m.f) >= 2000000:
                                raise
                            fallback = True
                    if refined is None:
                        if len(self.m.f) >= 2000000:
                            raise ValueError("Malha grande demais para subdivisão local.")
                        if self.tool == 0:
                            refined = refine_stroke(
                                self.m, self.plane, ps, radius, step
                            )
                        else:
                            refined = local_refine(
                                self.m, self.plane, paths, step
                            )
                        refined = align_boundary(refined, self.plane, mask)
                    self.used_fallback = fallback
                    if refined is not self.m:
                        self.prepared = refined
                        picker = Picker(refined)
                bounds = np.vstack((ps, first)) if self.multi == 2 else ps
                border = radius if self.tool == 0 else 0
                ids = picker.project(
                    self.plane,
                    mask,
                    self.through,
                    (bounds.min(0) - border, bounds.max(0) + border),
                )
                self.prepared_picker = picker if self.prepared else None
                if (
                    not len(ids)
                    and self.blank
                    and not self.snap
                    and not self.multi
                    and self.tool in (1, 2, 3, 4, 5)
                ):
                    self.prepared = self.prepared_picker = None
                    self.selected.emit(ids, subtract)
                    self.reset()
                    return
            if not len(ids):
                self.prepared = self.prepared_picker = None
                return self.notice.emit(
                    "Sem faces na área. Amplie o contorno ou refine a malha."
                )
            if self.invert:
                outside = np.ones(len((self.prepared or self.m).f), bool)
                outside[ids] = False
                ids = np.flatnonzero(outside).astype("i")
            if not len(ids):
                self.prepared = None
                self.reset()
                return self.notice.emit("A inversão deixou a seleção vazia.")
            self.selected.emit(ids, subtract)
            self.prepared = self.prepared_picker = None
            self.pending = []
            self.reset()
        except ValueError as error:
            self.prepared = None
            self.notice.emit(str(error))

    def keyPressEvent(self, event):
        if self.nodes and event.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.finish(bool(event.modifiers() & Qt.AltModifier))
            event.accept()
            return
        super().keyPressEvent(event)

    def mousePressEvent(self, e):
        pos = xy(e.position())
        if e.button() != left:
            self.drag = ("rotate" if e.button() == right else "pan", pos)
            return
        if self.review is not None:
            hit = self.picker.hit(self.local(pos), self.basis())
            if hit is not None and hit[0] in self.review[1]:
                self.review_side(True)
            return
        if self.cut in (0, 1, 2) and len(self.paths) >= 2:
            return self.notice.emit("Dois contornos prontos.")
        if self.tool == 8:
            if self.cut < 0 and direct.grab(
                self, pos, e.modifiers() & Qt.ShiftModifier
            ):
                return
            hit = self.picker.hit(self.local(pos), self.basis())
            if hit is not None:
                self.picked_face.emit(hit[0])
            else:
                self.anchor = None
                self.update()
            return
        if self.tool >= 6:
            hit = self.picker.hit(self.local(pos), self.basis())
            if hit is not None:
                self.clicked.emit(hit[0])
            return
        if self.tool in (1, 2) and not e.modifiers() & Qt.ControlModifier:
            front = (
                self.picker.hit(self.local(pos), self.basis())
                if self.anchored
                else None
            )
            for i, n in enumerate(self.nodes):
                for s in (0, 1, -1):
                    if s and not n[1].any():
                        continue
                    if (
                        self.anchored
                        and not s
                        and front is not None
                        and length(front[1] - n[0]) > 10 * self.factor()
                    ):
                        continue
                    if length(self.project(self.to_world(n[0] + s * n[1])) - pos) < 7:
                        if (
                            s == 0
                            and i == 0
                            and len(self.nodes) >= 3
                            and self.closed()
                            and not e.modifiers() & Qt.ShiftModifier
                        ):
                            return self.finish(bool(e.modifiers() & Qt.AltModifier))
                        self.drag = ("edit", n, s)
                        return
        n = self.input_coord(pos)
        if n is None:
            return self.notice.emit(
                "Clique sobre a superfície."
                if self.snap
                else "Gire a vista para enxergar o plano de desenho."
            )
        if self.tool in (1, 2):
            self.nodes.append(n)
            self.drag = ("edit", n, 1) if self.tool == 2 else None
            self.notice.emit(
                "Enter conclui este limite de corte."
                if self.cut >= 0
                else (
                    "Enter conclui o primeiro limite."
                    if self.multi and not self.pending
                    else (
                        "Clique no início ou pressione Enter para pintar."
                        if self.closed()
                        else "Pressione Enter para concluir a linha."
                    )
                )
            )
        else:
            self.shift = False
            self.nodes = [n]
            self.drag = ("draw",)
        self.changed.emit()
        self.update()

    def mouseMoveEvent(self, e):
        pos = xy(e.position())
        self.cursorpos = pos
        if self.drag:
            kind = self.drag[0]
            if kind in ("pan", "rotate"):
                dx, dy = pos - self.drag[1]
                if kind == "pan":
                    self.pan += np.array([-dx, dy]) * self.factor()
                else:
                    self.yaw -= dx * 0.009
                    self.pitch = np.clip(
                        self.pitch + dy * 0.009, -math.pi / 2, math.pi / 2
                    )
                self.drag = (kind, pos)
                self.render()
            elif kind == "control":
                direct.move(self, pos)
            elif kind == "edit":
                _, n, s = self.drag
                if s and self.anchored:
                    delta = self.local(pos) - self.basis()[:, :2].T @ (
                        n[0] - self.m.center
                    )
                    n[1] = self.basis()[:, :2] @ delta * s
                else:
                    new = self.input_coord(pos)
                    if new is not None:
                        if s:
                            n[1] = (new[0] - n[0]) * s
                        else:
                            n[0], n[2] = new[0], new[2]
            else:
                n = self.input_coord(pos)
                if n is None:
                    return
                if self.tool in (4, 5):
                    self.shift = bool(e.modifiers() & Qt.ShiftModifier)
                    self.nodes[1:] = [n]
                elif length(n[0] - self.nodes[-1][0]) > self.factor():
                    self.nodes.append(n)
        self.update()

    def mouseReleaseEvent(self, e):
        if self.drag and self.drag[0] == "control" and e.button() == left:
            _, k, j, side, old = self.drag
            self.drag = None
            if not np.array_equal(old, self.curves[k]):
                self.curve_edit.emit(k, old, self.curves[k].copy())
            return
        if self.drag and self.drag[0] == "draw" and e.button() == left:
            self.mouseMoveEvent(e)
            self.finish(bool(e.modifiers() & Qt.AltModifier))
            if self.nodes:
                self.reset()
        self.drag = None
        self.update()

    def dragEnterEvent(self, e):
        if self.cut < 0 and direct.slot_from(e, len(self.m.colors)) is not None:
            e.acceptProposedAction()

    def dragMoveEvent(self, e):
        self.dragEnterEvent(e)

    def dropEvent(self, e):
        s = direct.slot_from(e, len(self.m.colors))
        if self.cut >= 0 or s is None:
            return
        hit = self.picker.hit(self.local(xy(e.position())), self.basis())
        if hit is not None:
            e.acceptProposedAction()
            self.dropped.emit(hit[0], s)

    def remove_node(self):
        if self.tool != 8 or self.anchor is None:
            return
        k, j = self.anchor
        old = self.curves[k]
        if len(old) <= (3 if self.loop_flags[k] else 2):
            return self.notice.emit("Mantenha os pontos mínimos do contorno.")
        self.anchor = None
        self.curve_edit.emit(k, old, np.delete(old, j, axis=0))

    def mouseDoubleClickEvent(self, e):
        if self.cut < 0 and self.tool == 8 and e.button() == left:
            self.drag = None
            direct.insert(self, xy(e.position()))
            return
        if self.review is None and e.button() == left and self.tool in (1, 2):
            self.finish()
