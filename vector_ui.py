"""Edição de curvas cúbicas na projeção da câmera, em pixels da imagem."""

import numpy as np
from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QColor, QKeySequence, QPainter, QPainterPath, QPen, QShortcut
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from icons import icon


def _curve(nodes):
    curve = QPainterPath(QPointF(*nodes[0, 0]))
    for i, (anchor, incoming, _) in enumerate(nodes):
        if i:
            curve.cubicTo(
                QPointF(*nodes[i - 1, 2]), QPointF(*incoming), QPointF(*anchor)
            )
    curve.cubicTo(QPointF(*nodes[-1, 2]), QPointF(*nodes[0, 1]), QPointF(*nodes[0, 0]))
    curve.closeSubpath()
    return curve


def _split(nodes, i, t):
    """De Casteljau preserva a curva, inclusive no segmento de fechamento."""
    j = (i + 1) % len(nodes)
    a, b = nodes[i, 0], nodes[i, 2]
    c, d = nodes[j, 1], nodes[j, 0]
    s = 1 - t
    ab, bc, cd = s * a + t * b, s * b + t * c, s * c + t * d
    left, right = s * ab + t * bc, s * bc + t * cd
    result = nodes.copy()
    result[i, 2], result[j, 1] = ab, cd
    return np.insert(result, i + 1, [s * left + t * right, left, right], axis=0)


def _nearest(nodes, point, radius):
    # A caixa dos quatro pontos sempre contém seu segmento de Bézier.
    end = np.roll(nodes[:, :2], -1, axis=0)
    controls = np.stack((nodes[:, 0], nodes[:, 2], end[:, 1], end[:, 0]), axis=1)
    near = (
        (controls.min(1) <= point + radius) & (controls.max(1) >= point - radius)
    ).all(1)
    best = None
    for i in np.flatnonzero(near):
        a, b, c, d = controls[i]

        def distance(t, a=a, b=b, c=c, d=d):
            s = 1 - t
            xy = s**3 * a + 3 * s * s * t * b + 3 * s * t * t * c + t**3 * d
            return np.sum((xy - point) ** 2, axis=-1)

        t = np.argmin(distance(np.linspace(0, 1, 33)[:, None])) / 32
        lo, hi = max(0, t - 1 / 32), min(1, t + 1 / 32)
        for _ in range(24):
            p, q = (2 * lo + hi) / 3, (lo + 2 * hi) / 3
            if distance(p) < distance(q):
                hi = q
            else:
                lo = p
        t = (lo + hi) / 2
        dist = distance(t)
        if dist <= radius**2:
            best = (dist, int(i), t)
            radius = np.sqrt(dist)
    return best


class VectorCanvas(QWidget):
    changed = Signal()

    def __init__(self, image, paths, color, parent):
        super().__init__(parent)
        self.setMinimumSize(360, 240)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("Contornos vetoriais sobre a imagem do modelo")
        self.image = image
        self.paths = paths
        self.curves = [_curve(nodes) for nodes in paths]
        self.fill = QColor(color)
        self.fill.setAlpha(110)
        self.preview = True
        self.active = 0
        self.node = None
        self.history = []
        self.drag = self.pan = None
        self.selecting = False
        self.zoom = 1.0
        self.offset = np.zeros(2)
        self.auto_fit = True

    def fit(self):
        self.auto_fit = True
        size = np.array([self.width(), self.height()])
        image_size = np.array([self.image.width(), self.image.height()])
        self.zoom = min((size - 24) / np.maximum(image_size, 1))
        self.offset = (size - image_size * self.zoom) / 2
        self.update()

    def resizeEvent(self, event):
        if self.auto_fit:
            self.fit()

    def _image_pos(self, event):
        return (np.array(event.position().toTuple()) - self.offset) / self.zoom

    def wheelEvent(self, event):
        if self.drag is None:
            pivot = self._image_pos(event)
            steps = event.angleDelta().y() / 120 or event.pixelDelta().y() / 60
            zoom = float(np.clip(self.zoom * 1.2**steps, 0.01, 128))
            self.offset += (self.zoom - zoom) * pivot
            self.zoom = zoom
            self.auto_fit = False
            self.update()
        event.accept()

    def paintEvent(self, event):
        with QPainter(self) as p:
            p.fillRect(self.rect(), QColor("#12101D"))
            p.setRenderHint(QPainter.Antialiasing)
            p.translate(*self.offset)
            p.scale(self.zoom, self.zoom)
            p.drawImage(0, 0, self.image)
            if self.preview:
                area = QPainterPath()
                area.setFillRule(Qt.OddEvenFill)
                for shape in self.curves:
                    area.addPath(shape)
                p.fillPath(area, self.fill)
            for i, shape in enumerate(self.curves):
                active = i == self.active
                p.setPen(QPen(QColor("#171524"), 4 / self.zoom))
                p.drawPath(shape)
                p.setPen(
                    QPen(QColor("#5BFFE1" if active else "#D5BBFF"), 2 / self.zoom)
                )
                p.drawPath(shape)
            if not self.paths:
                return
            p.resetTransform()
            nodes = self.paths[self.active] * self.zoom + self.offset
            p.setPen(QPen(QColor("#171524"), 1.5))
            p.setBrush(QColor("#FFFFFF"))
            for x, y in nodes[:, 0]:
                p.drawEllipse(QPointF(x, y), 3.5, 3.5)
            if self.node is not None:
                a, b, c = (QPointF(*xy) for xy in nodes[self.node])
                for h in (b, c):
                    p.setPen(QPen(QColor("#171524"), 3))
                    p.drawLine(a, h)
                    p.setPen(QPen(QColor("#FFD278"), 1.5))
                    p.drawLine(a, h)
                    p.setPen(QPen(QColor("#171524"), 1.5))
                    p.setBrush(QColor("#FFD278"))
                    p.drawEllipse(h, 5, 5)
                p.setBrush(QColor("#5BFFE1"))
                p.drawEllipse(a, 6, 6)

    def _segment(self, point):
        radius = 8 / self.zoom
        hit = None
        for k, shape in enumerate(self.curves):
            if (
                not shape.controlPointRect()
                .adjusted(-radius, -radius, radius, radius)
                .contains(QPointF(*point))
            ):
                continue
            result = _nearest(self.paths[k], point, radius)
            if result is not None:
                dist, i, t = result
                radius = np.sqrt(dist)
                hit = k, i, t
        return hit

    def _save(self):
        self.history.append((self.active, self.node, self.paths[self.active].copy()))
        del self.history[:-50]

    def _refresh(self):
        self.curves[self.active] = _curve(self.paths[self.active])
        self.changed.emit()
        self.update()

    def undo(self):
        if self.history and self.drag is None:
            self.active, self.node, nodes = self.history.pop()
            self.paths[self.active] = nodes
            self._refresh()

    def delete_node(self):
        if (
            self.node is None
            or self.drag is not None
            or len(self.paths[self.active]) <= 3
        ):
            return
        self._save()
        self.paths[self.active] = np.delete(self.paths[self.active], self.node, axis=0)
        self.node = None
        self._refresh()

    def mousePressEvent(self, event):
        if self.drag is not None or self.pan is not None:
            return
        if event.button() in (Qt.RightButton, Qt.MiddleButton):
            self.pan = np.array(event.position().toTuple()) - self.offset
            return
        if event.button() != Qt.LeftButton or not self.paths:
            return
        point = self._image_pos(event)
        nodes = self.paths[self.active]
        if not self.selecting:
            index = int(np.argmin(np.linalg.norm(nodes[:, 0] - point, axis=1)))
            part = 0
            distance = np.linalg.norm(nodes[index, 0] - point)
            if self.node is not None:
                for h in (1, 2):
                    d = np.linalg.norm(nodes[self.node, h] - point)
                    if d < distance:
                        index, part, distance = self.node, h, d
            if distance * self.zoom <= 8:
                self.node = index
                smooth = part == 0 and bool(event.modifiers() & Qt.ShiftModifier)
                self.drag = (part, point, nodes[index].copy(), smooth, False)
                self.changed.emit()
                self.update()
                return
        hit = self._segment(point)
        self.node = None
        if hit:
            self.active = hit[0]
            self.selecting = False
        self.changed.emit()
        self.update()

    def mouseMoveEvent(self, event):
        if self.pan is not None:
            self.auto_fit = False
            self.offset = np.array(event.position().toTuple()) - self.pan
            self.update()
        elif self.drag is not None:
            part, start, original, smooth, saved = self.drag
            point = self._image_pos(event)
            if not saved:
                if np.linalg.norm(point - start) * self.zoom < 1:
                    return
                self._save()
                self.drag = (part, start, original, smooth, True)
            node = self.paths[self.active][self.node]
            if smooth:
                node[1], node[2] = 2 * original[0] - point, point
            elif part:
                node[part] = original[part] + point - start
            else:
                node[:] = original + point - start
            self._refresh()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.drag = None
        elif event.button() in (Qt.RightButton, Qt.MiddleButton):
            self.pan = None

    def mouseDoubleClickEvent(self, event):
        if event.button() != Qt.LeftButton:
            return
        self.drag = None
        point = self._image_pos(event)
        hit = self._segment(point)
        if not hit:
            return
        k, i, t = hit
        nodes = self.paths[k]
        if (
            min(np.linalg.norm(nodes[j, 0] - point) for j in (i, (i + 1) % len(nodes)))
            * self.zoom
            < 3
        ):
            return
        self.active = k
        self.node = None
        self._save()
        self.paths[k] = _split(nodes, i, t)
        self.node = i + 1
        self.selecting = False
        self._refresh()


class VectorDialog(QDialog):
    def __init__(self, parent, image, paths, color):
        super().__init__(parent)
        self.setWindowTitle("Editar contornos da cor")
        self.paths = [np.array(path, dtype=float, copy=True) for path in paths]
        self.canvas = VectorCanvas(image, self.paths, color, self)
        layout = QVBoxLayout(self)
        top, bottom = QHBoxLayout(), QHBoxLayout()
        layout.addLayout(top)
        layout.addWidget(self.canvas, 1)
        hint = QLabel(
            "Arraste um nó ou uma alça. Shift + arrastar cria alças simétricas. "
            "Clique duas vezes na curva para inserir um nó.\n"
            "Roda para ampliar. Arraste com o botão direito ou central para deslocar."
        )
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        layout.addLayout(bottom)

        def action(row, name, title, callback):
            btn = QPushButton(icon(name, "#E1D5FF", 18), title)
            btn.setAutoDefault(False)
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(callback)
            row.addWidget(btn)
            return btn

        self.pick = action(top, "node_edit", "Selecionar ilha", self._select)
        self.pick.setCheckable(True)
        self.pick.setToolTip("Clique no contorno da ilha que deseja editar.")
        self.remove = action(top, "node_remove", "Excluir nó", self.canvas.delete_node)
        self.remove.setToolTip("Delete remove o nó. Mantenha pelo menos três nós.")
        self.back = action(top, "undo", "Desfazer", self.canvas.undo)
        self.back.setToolTip("Desfazer a última alteração nesta janela · Ctrl+Z")
        action(top, "fit", "Enquadrar", self.canvas.fit)
        top.addStretch()
        preview = QCheckBox("Preenchimento")
        preview.setChecked(True)
        preview.toggled.connect(self._preview)
        top.addWidget(preview)
        self.status = QLabel()
        bottom.addWidget(self.status)
        bottom.addStretch()
        action(bottom, "cancel", "Cancelar", self.reject)
        apply_btn = action(bottom, "check", "Aplicar", self.accept)
        apply_btn.setObjectName("primary")
        apply_btn.setEnabled(bool(self.paths))
        QShortcut(QKeySequence.Undo, self, activated=self.canvas.undo)
        QShortcut(QKeySequence("Delete"), self, activated=self.canvas.delete_node)
        self.canvas.changed.connect(self._sync)
        self._sync()
        area = self.screen().availableGeometry()
        self.resize(min(1100, area.width() - 48), min(800, area.height() - 80))
        self.canvas.setFocus()

    def _preview(self, enabled):
        self.canvas.preview = enabled
        self.canvas.update()

    def _select(self, enabled):
        self.canvas.selecting = enabled
        self._sync()

    def _sync(self):
        c = self.canvas
        self.pick.setEnabled(len(self.paths) > 1)
        self.pick.setChecked(c.selecting)
        self.back.setEnabled(bool(c.history))
        count = len(self.paths[c.active]) if self.paths else 0
        self.remove.setEnabled(c.node is not None and count > 3)
        self.status.setText(
            "Clique no contorno da outra ilha."
            if c.selecting
            else f"Ilha {c.active + 1 if self.paths else 0} de {len(self.paths)}   ·   {count} nós"
        )
