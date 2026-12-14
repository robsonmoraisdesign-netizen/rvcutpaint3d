import math
import numpy as np
from PySide6.QtCore import Qt, QPointF, Signal
from PySide6.QtGui import QImage, QPainter, QPainterPath, QPen, QColor, QBrush
from PySide6.QtWidgets import QWidget
import vtkmodules.vtkRenderingOpenGL2
from vtkmodules.vtkRenderingCore import (
    vtkRenderer,
    vtkRenderWindow,
    vtkPolyDataMapper,
    vtkActor,
    vtkWindowToImageFilter,
)
from vtkmodules.util.numpy_support import vtk_to_numpy, numpy_to_vtk
from formats import polydata

left, right = Qt.LeftButton, Qt.RightButton


def xy(q):
    return np.array([q.x(), q.y()])


def point(a):
    return QPointF(*a)


def length(v):
    return np.linalg.norm(v)


class View(QWidget):
    selected = Signal(object, bool)
    clicked = Signal(int)
    notice = Signal(str)
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.setMinimumSize(400, 350)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.r = vtkRenderer()
        self.w = vtkRenderWindow()
        self.w.SetOffScreenRendering(1)
        self.w.SetMultiSamples(0)
        self.w.AddRenderer(self.r)
        self.mapper = vtkPolyDataMapper()
        self.mapper.SetScalarModeToUseCellData()
        self.mapper.SetColorModeToDirectScalars()
        self.actor = vtkActor()
        self.actor.SetMapper(self.mapper)
        self.r.AddActor(self.actor)
        self.actor.GetProperty().SetAmbient(0.27)
        self.actor.GetProperty().SetDiffuse(0.78)
        self.cam = self.r.GetActiveCamera()
        self.cam.ParallelProjectionOn()
        self.tool = 0
        self.cut = -1
        self.nodes = []
        self.paths = []
        self.drag = None
        self.brush = 30
        self.through = False
        self.cursorpos = None
        self.img = None
        self.ids = None
        self.m = None

    def load(self, m, fit=True):
        self.m = m
        self.poly = polydata(m)
        self.mapper.SetInputData(self.poly)
        self.ids = None
        self.clear()
        if fit:
            self.yaw, self.pitch = 0, 0.17
            self.mag = 1
            self.pan = np.zeros(2)
        self.recolor()

    def recolor(self):
        self.rgb = np.array([QColor(c).getRgb()[:3] for c in self.m.colors], np.uint8)[
            self.m.slots()
        ]
        self.render()

    def basis(self):
        y, p = self.yaw, self.pitch
        x = np.array([math.cos(y), math.sin(y), 0])
        z = np.array(
            [math.sin(y) * math.cos(p), -math.cos(y) * math.cos(p), math.sin(p)]
        )
        return np.column_stack((x, np.cross(z, x), z))

    def factor(self):
        return self.m.size * 1.02 / min(self.width(), self.height()) / self.mag

    def origin(self):
        return np.array([self.width(), self.height()]) * 0.5

    def local(self, v):
        return (v - self.origin()) * self.factor() * [1, -1] + self.pan

    def screen(self, v):
        return (v - self.pan) * [1, -1] / self.factor() + self.origin()

    def raster(self, labels=False):
        w, h = self.width(), self.height()
        self.w.SetSize(w, h)
        b = self.basis()
        focus = self.m.center + b[:, :2] @ self.pan
        self.cam.SetFocalPoint(*focus)
        self.cam.SetPosition(*(focus + b[:, 2] * self.m.size * 2))
        self.cam.SetViewUp(*b[:, 1])
        self.cam.SetParallelScale(h * self.factor() / 2)
        self.cam.SetClippingRange(self.m.size * 0.1, self.m.size * 4)
        self.actor.GetProperty().SetLighting(not labels)
        self.r.SetGradientBackground(not labels)
        self.r.SetBackground(*((0, 0, 0) if labels else (0.085, 0.105, 0.145)))
        self.r.SetBackground2(0.20, 0.24, 0.31)
        if labels:
            if len(self.m.f) > 16777214:
                raise ValueError("A seleção visível suporta até 16.777.214 faces.")
            colors = (
                np.arange(1, len(self.m.f) + 1, dtype="<u4")
                .view("u1")
                .reshape(-1, 4)[:, :3]
                .copy()
            )
        else:
            colors = self.rgb
        self.poly.GetCellData().SetScalars(numpy_to_vtk(colors))
        self.w.Render()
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
        if labels:
            return arr.astype(np.int32) @ np.array([1, 256, 65536], np.int32) - 1
        return QImage(arr.data, w, h, 3 * w, QImage.Format_RGB888).copy()

    def render(self):
        if self.m is None:
            return
        self.img = self.raster()
        self.update()

    def camera(self, y, p):
        if self.paths or self.nodes:
            return self.notice.emit("Conclua ou limpe os traçados para girar.")
        self.yaw, self.pitch = y, p
        self.pan[:] = 0
        self.mag = 1
        self.ids = None
        self.render()

    def resizeEvent(self, event):
        self.ids = None
        self.render()

    def wheelEvent(self, e):
        if self.nodes:
            return
        a = xy(e.position())
        old = self.local(a)
        self.mag = np.clip(self.mag * 1.16 ** (e.angleDelta().y() / 120), 0.08, 200)
        self.pan += old - self.local(a)
        self.ids = None
        self.render()

    def clear(self):
        self.paths = []
        self.reset()

    def reset(self):
        self.nodes = []
        self.drag = None
        self.changed.emit()
        self.update()

    def undo_point(self):
        if self.nodes:
            self.nodes.pop()
        elif self.paths:
            self.paths.pop()
        self.changed.emit()
        self.update()

    def path(self):
        q = QPainterPath()
        if not self.nodes:
            return q
        points = [(self.screen(a), d / self.factor() * [1, -1]) for a, d in self.nodes]
        a = point(points[0][0])
        b = point(points[-1][0])
        if self.tool in (4, 5):
            from PySide6.QtCore import QRectF

            rect = QRectF(a, b).normalized()
            if self.tool == 4:
                q.addEllipse(rect)
            else:
                q.addRect(rect)
            return q
        q.moveTo(a)
        if self.tool == 0 and len(points) == 1:
            q.lineTo(a + QPointF(0.01, 0))
        close = self.tool != 0 and self.cut != 0
        if close and len(points) > 1:
            points.append(points[0])
        for (u, d), (v, h) in zip(points, points[1:]):
            if self.tool == 2:
                q.cubicTo(point(u + d), point(v - h), point(v))
            else:
                q.lineTo(point(v))
        if close:
            q.closeSubpath()
        q.setFillRule(Qt.OddEvenFill)
        return q

    def paintEvent(self, event):
        painter = QPainter(self)
        if self.img:
            painter.drawImage(0, 0, self.img)
        painter.setRenderHint(QPainter.Antialiasing)
        for i, ps in enumerate(self.paths):
            painter.setPen(QPen(QColor("#68f8cc" if not i else "#ffa86c"), 2))
            q = QPainterPath()
            q.moveTo(point(self.screen(ps[0])))
            for v in ps[1:]:
                q.lineTo(point(self.screen(v)))
            painter.drawPath(q)
        if self.nodes:
            painter.setPen(
                QPen(
                    QColor(101, 255, 213, 190),
                    self.brush if self.tool == 0 else 2,
                    Qt.SolidLine,
                    Qt.RoundCap,
                    Qt.RoundJoin,
                )
            )
            if self.tool != 0 and self.cut != 0:
                painter.setBrush(QColor(101, 255, 213, 55))
            painter.drawPath(self.path())
            if self.tool in (1, 2):
                for a, d in self.nodes:
                    painter.setPen(QPen(QColor("#ffc073"), 1))
                    painter.setBrush(QColor("#ffc073"))
                    if length(d):
                        painter.drawLine(
                            point(self.screen(a - d)), point(self.screen(a + d))
                        )
                        for k in (-1, 1):
                            painter.drawEllipse(point(self.screen(a + k * d)), 4, 4)
                    painter.setBrush(Qt.white)
                    painter.drawEllipse(point(self.screen(a)), 4, 4)
        if self.cursorpos is not None and self.tool == 0:
            painter.setBrush(Qt.NoBrush)
            painter.setPen(Qt.white)
            painter.drawEllipse(point(self.cursorpos), self.brush / 2, self.brush / 2)
        painter.end()

    def visible(self):
        if self.ids is None:
            self.ids = self.raster(True)
        return self.ids

    def finish(self, subtract=False):
        if not self.nodes:
            return
        q = self.path()
        if self.cut >= 0:
            ps = (
                np.array([self.local(xy(v)) for v in q.toSubpathPolygons()[0]])
                if not q.isEmpty()
                else []
            )
            if len(ps) < (2 if self.cut == 0 else 4):
                return self.notice.emit("Adicione mais pontos antes de concluir.")
            self.paths.append(ps)
        else:
            w, h = self.width(), self.height()
            img = QImage(w, h, QImage.Format_Grayscale8)
            img.fill(0)
            painter = QPainter(img)
            if self.tool == 0:
                painter.strokePath(
                    q,
                    QPen(Qt.white, self.brush, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin),
                )
            else:
                painter.fillPath(q, QBrush(Qt.white))
            painter.end()
            mask = np.frombuffer(img.bits(), np.uint8).reshape(h, -1)[:, :w] > 0
            if self.through:
                chunks = []
                for i in range(0, len(self.m.f), 100000):
                    centers = self.m.p[self.m.f[i : i + 100000]].mean(1)
                    a = self.screen(
                        (centers - self.m.center) @ self.basis()[:, :2]
                    ).astype(int)
                    x, y = a.T
                    j = np.where((x >= 0) & (x < w) & (y >= 0) & (y < h))[0]
                    chunks.append(i + j[mask[y[j], x[j]]])
                ids = np.concatenate(chunks).astype(np.int32)
            else:
                ids = np.unique(self.visible()[mask])
                ids = ids[(ids >= 0) & (ids < len(self.m.f))]
            self.selected.emit(ids, subtract)
        self.reset()

    def mousePressEvent(self, e):
        pos = xy(e.position())
        a = self.local(pos)
        if e.button() != left:
            if e.button() == right and (self.nodes or self.paths):
                return self.notice.emit("Vista bloqueada durante o traçado.")
            self.drag = ("rotate" if e.button() == right else "pan", pos)
            return
        if self.cut >= 0 and len(self.paths) >= 2:
            return self.notice.emit("Dois contornos prontos. Use Cortar ou Voltar.")
        if self.tool >= 6:
            i = self.visible()[int(pos[1]), int(pos[0])]
            if 0 <= i < len(self.m.f):
                self.clicked.emit(int(i))
            return
        if self.tool in (1, 2):
            if (
                len(self.nodes) >= 3
                and self.cut != 0
                and length(self.screen(self.nodes[0][0]) - pos) < 6
                and not e.modifiers() & Qt.ShiftModifier
            ):
                return self.finish()
            for n in self.nodes:
                for s in (0, 1, -1):
                    if length(self.screen(n[0] + s * n[1]) - pos) < 7:
                        self.drag = ("edit", n, s)
                        return
            n = [a, np.zeros(2)]
            self.nodes.append(n)
            self.drag = ("edit", n, 1) if self.tool == 2 else None
        else:
            self.nodes = [[a, np.zeros(2)]]
            self.drag = ("draw",)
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
                self.ids = None
                self.render()
            elif kind == "edit":
                _, n, s = self.drag
                if s:
                    n[1] = (self.local(pos) - n[0]) * s
                else:
                    n[0] = self.local(pos)
            else:
                a = self.local(pos)
                if self.tool in (4, 5):
                    if e.modifiers() & Qt.ShiftModifier:
                        x, y = self.nodes[0][0]
                        a[1] = y + math.copysign(abs(a[0] - x), a[1] - y)
                    self.nodes[1:] = [[a, np.zeros(2)]]
                elif length(pos - self.screen(self.nodes[-1][0])) > 1:
                    self.nodes.append([a, np.zeros(2)])
        self.update()

    def mouseReleaseEvent(self, e):
        if self.drag and self.drag[0] == "draw":
            self.finish(bool(e.modifiers() & Qt.AltModifier))
        self.drag = None
