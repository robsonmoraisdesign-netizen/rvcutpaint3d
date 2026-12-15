"""Roda de matiz e seleção dos filamentos do projeto."""

import re
from functools import lru_cache
from math import atan2, cos, degrees, radians, sin, sqrt

import numpy as np
from PySide6.QtCore import QEvent, QMimeData, QPointF, QSignalBlocker, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QConicalGradient,
    QDrag,
    QIcon,
    QImage,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from icons import icon

MIME = "application/x-rv-color"


@lru_cache(maxsize=64)
def _swatch(code, active):
    """Preserva a cor da amostra mesmo na linha selecionada pelo Qt."""
    result = QIcon()
    color = QColor(code)
    for scale in (1, 2, 3):
        image = QPixmap(24 * scale, 24 * scale)
        image.setDevicePixelRatio(scale)
        image.fill(Qt.transparent)
        with QPainter(image) as painter:
            painter.setRenderHint(QPainter.Antialiasing)
            border = QColor("#FFFFFF" if active else "#918BA7")
            painter.setPen(QPen(border, 2 if active else 1))
            painter.setBrush(QColor("#171524"))
            painter.drawRoundedRect(1, 1, 22, 22, 6, 6)
            painter.setPen(Qt.NoPen)
            painter.setBrush(color)
            painter.drawRoundedRect(4, 4, 16, 16, 3, 3)
            if active:
                channels = (color.redF(), color.greenF(), color.blueF())
                linear = [
                    c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
                    for c in channels
                ]
                light = sum(w * c for w, c in zip((0.2126, 0.7152, 0.0722), linear))
                painter.setPen(QPen(QColor("black" if light > 0.179 else "white"), 2))
                painter.drawLine(8, 12, 11, 15)
                painter.drawLine(11, 15, 16, 9)
        for mode in (QIcon.Normal, QIcon.Selected, QIcon.Active):
            result.addPixmap(image, mode)
    return result


class ColorWheel(QWidget):
    """HSV por coordenadas baricêntricas no triângulo matiz, branco, preto."""

    preview = Signal(str)
    committed = Signal(str)
    radius = 70
    triangle = 54

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(150, 150)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.CrossCursor)
        self.setAccessibleName("Roda de cor")
        hint = (
            "Anel para matiz, triângulo para saturação e brilho. "
            "Use esquerda e direita para matiz, cima e baixo para brilho, "
            "Shift com cima e baixo para saturação. Enter confirma."
        )
        self.setToolTip(hint)
        self.setAccessibleDescription(hint)
        self.h = 260.0
        self.s = self.v = 1.0
        self._drag = None
        self._base = self.code
        self._texture = None
        self._texture_key = None

    @property
    def code(self):
        return QColor.fromHsvF((self.h % 360) / 360, self.s, self.v).name().upper()

    def set_color(self, code):
        color = QColor(code)
        if color.hsvHueF() >= 0:
            self.h = color.hsvHueF() * 360
        self.s = color.hsvSaturationF()
        self.v = color.valueF()
        self._base = color.name().upper()
        self._drag = None
        self.update()

    def _triangle_texture(self):
        # Rasterize only the triangle's colour plane. A vector clip and the
        # display's device pixel ratio keep the edges sharp on HiDPI screens.
        side = round(2 * self.triangle * self.devicePixelRatioF())
        key = (self.h, side)
        if key != self._texture_key:
            grid = (np.arange(side, dtype=np.float32) + 0.5) * 2 / side - 1
            hue = (1 + 2 * grid[None, :]) / 3
            white = (1 - hue) * 0.5 + grid[:, None] / sqrt(3)
            rgb = np.array(QColor.fromHsvF(self.h / 360, 1, 1).getRgb()[:3], np.float32)
            pixels = np.clip(
                hue[..., None] * rgb + white[..., None] * 255, 0, 255
            ).astype("uint8")
            self._texture = QImage(
                pixels.data, side, side, 3 * side, QImage.Format_RGB888
            ).copy()
            self._texture_key = key
        return self._texture

    def paintEvent(self, event):
        p = QPainter(self)
        try:
            p.setRenderHint(QPainter.Antialiasing)
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            if self.hasFocus():
                p.setPen(QPen(QColor("#CEB8FF"), 2))
                p.drawRoundedRect(1, 1, self.width() - 2, self.height() - 2, 9, 9)
            p.translate(self.width() / 2, self.height() / 2)
            gradient = QConicalGradient(QPointF(), 0)
            for i in range(7):
                gradient.setColorAt(i / 6, QColor.fromHsv((60 * i) % 360, 255, 255))
            ring = QPainterPath()
            ring.addEllipse(QPointF(), self.radius, self.radius)
            ring.addEllipse(QPointF(), self.triangle + 3, self.triangle + 3)
            p.fillPath(ring, gradient)
            p.rotate(-self.h)
            r = self.triangle
            poly = QPolygonF(
                [
                    QPointF(r, 0),
                    QPointF(-r / 2, -r * sqrt(3) / 2),
                    QPointF(-r / 2, r * sqrt(3) / 2),
                ]
            )
            clip = QPainterPath()
            clip.addPolygon(poly)
            p.save()
            p.setClipPath(clip)
            p.scale(
                2 * r / self._triangle_texture().width(), 2 * r / self._texture.height()
            )
            p.drawImage(
                QPointF(-self._texture.width() / 2, -self._texture.height() / 2),
                self._texture,
            )
            p.restore()
            h = self.s * self.v
            white = self.v - h
            black = 1 - self.v
            marker = QPointF(r * (3 * h - 1) / 2, r * sqrt(3) * (white - black) / 2)
            for center in (QPointF((self.radius + r + 3) / 2, 0), marker):
                for width, color in ((4, "#191527"), (2, "#FFFFFF")):
                    p.setPen(QPen(QColor(color), width))
                    p.drawEllipse(center, 4.5, 4.5)
        finally:
            p.end()

    def _pick(self, pos):
        x = pos.x() - self.width() / 2
        y = pos.y() - self.height() / 2
        if self._drag == "h":
            self.h = degrees(atan2(-y, x)) % 360
        else:
            theta = radians(self.h)
            u = (x * cos(theta) - y * sin(theta)) / self.triangle
            w = (x * sin(theta) + y * cos(theta)) / self.triangle
            hue = (1 + 2 * u) / 3
            white = (1 - hue) / 2 + w / sqrt(3)
            # Project out-of-bounds pointer coordinates onto the simplex.
            weights = np.array([hue, white, 1 - hue - white])
            order = np.sort(weights)[::-1]
            shift = max((np.cumsum(order) - 1) / np.arange(1, 4))
            hue, white, _black = np.maximum(0, weights - shift)
            self.v = min(1.0, float(hue + white))
            if self.v > 1e-8:
                self.s = min(1.0, float(hue / self.v))
        self._preview()

    def _preview(self):
        self.preview.emit(self.code)
        self.update()

    def _confirm(self):
        code = self.code
        self._drag = None
        if code != self._base:
            self._base = code
            self.committed.emit(code)

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
            return
        delta = event.position() - QPointF(self.width() / 2, self.height() / 2)
        radius = sqrt(delta.x() ** 2 + delta.y() ** 2)
        if radius > self.radius + 2:
            return
        self._drag = "h" if radius > self.triangle + 1 else "sv"
        self._pick(event.position())

    def mouseMoveEvent(self, event):
        if self._drag:
            self._pick(event.position())

    def mouseReleaseEvent(self, event):
        if self._drag and event.button() == Qt.LeftButton:
            self._pick(event.position())
            self._confirm()

    def event(self, event):
        if event.type() == QEvent.ShortcutOverride and event.key() in (
            Qt.Key_Return,
            Qt.Key_Enter,
            Qt.Key_Escape,
        ):
            event.accept()
            return True
        return super().event(event)

    def keyPressEvent(self, event):
        key = event.key()
        if key in (Qt.Key_Return, Qt.Key_Enter):
            self._confirm()
            return
        if key == Qt.Key_Escape:
            self.set_color(self._base)
        elif key in (Qt.Key_Left, Qt.Key_Right):
            self.h = (self.h + (1 if key == Qt.Key_Right else -1)) % 360
        elif key in (Qt.Key_Up, Qt.Key_Down):
            step = 0.01 if key == Qt.Key_Up else -0.01
            if event.modifiers() & Qt.ShiftModifier:
                self.s = max(0, min(1, self.s + step))
            else:
                self.v = max(0, min(1, self.v + step))
        else:
            return super().keyPressEvent(event)
        self._preview()

    def focusOutEvent(self, event):
        if not self._drag and self._base != self.code:
            self.set_color(self._base)
            self._preview()
        super().focusOutEvent(event)


class HexEdit(QLineEdit):
    """O Enter do editor não deve concluir um desenho ao editar o HEX."""

    cancelled = Signal()

    def event(self, event):
        if event.type() == QEvent.ShortcutOverride and event.key() in (
            Qt.Key_Return,
            Qt.Key_Enter,
            Qt.Key_Escape,
            Qt.Key_Backspace,
        ):
            event.accept()
            return True
        return super().event(event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.cancelled.emit()
            return
        super().keyPressEvent(event)


class SwatchList(QListWidget):
    def mimeTypes(self):
        return [MIME]

    def mimeData(self, items):
        data = QMimeData()
        if items:
            data.setData(MIME, str(self.row(items[0])).encode("ascii"))
        return data

    def startDrag(self, actions):
        current = self.currentItem()
        if current is None:
            return
        drag = QDrag(self)
        drag.setMimeData(self.mimeData([current]))
        drag.setPixmap(current.icon().pixmap(24, 24))
        drag.exec(Qt.CopyAction)
        drag.deleteLater()


class ColorPanel(QWidget):
    """Índices de filamento e payload de arraste começam em zero."""

    picked = Signal(int)
    add_color = Signal()
    edited = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._active = -1
        self._colors = []
        self._reselect = False
        self.setMaximumHeight(342)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(7)
        row = QHBoxLayout()
        row.setSpacing(8)
        layout.addLayout(row)
        self.wheel = ColorWheel()
        row.addWidget(self.wheel)
        fields = QVBoxLayout()
        fields.setSpacing(5)
        row.addLayout(fields, 1)
        self.sample = QLabel()
        self.sample.setFixedHeight(32)
        fields.addWidget(self.sample)
        self.hex_label = label = QLabel("Cor HEX")
        fields.addWidget(label)
        self.hex = HexEdit()
        label.setBuddy(self.hex)
        self.hex.setAccessibleName("Cor hexadecimal do filamento ativo")
        self.hex.setToolTip("Digite seis dígitos, como #7035E8, e pressione Enter.")
        self.hex.setMinimumWidth(84)
        self.hex.setMaxLength(32)
        self.hex.setAlignment(Qt.AlignCenter)
        self.hex.setStyleSheet("""
            QLineEdit {background:#171524; color:#FAF9FF; font-weight:bold; border:2px solid #716688; border-radius:6px; padding:5px 2px;}
            QLineEdit:focus {border-color:#CDB8FF;}
            QLineEdit[invalid="true"] {border-color:#FA899F;}
        """)
        self.hex.returnPressed.connect(self._typed)
        self.hex.cancelled.connect(self._sync)
        self.hex.textEdited.connect(lambda _: self._error(False))
        self.hex.editingFinished.connect(self._sync_on_blur)
        fields.addWidget(self.hex)
        self.add_btn = QPushButton(icon("plus", "#FFFFFF", 16), "Adicionar")
        self.add_btn.setObjectName("primary")
        self.add_btn.setAccessibleName("Adicionar filamento")
        self.add_btn.setCursor(Qt.PointingHandCursor)
        self.add_btn.setStyleSheet("QPushButton#primary {padding:6px 3px;}")
        self.add_btn.clicked.connect(self.add_color.emit)
        fields.addWidget(self.add_btn)
        self.list = SwatchList()
        self.list.setAccessibleName("Cores do projeto e quantidade de faces")
        self.list.setAccessibleDescription(
            "Use as setas para escolher uma cor. Arraste uma amostra até a camada."
        )
        self.list.setUniformItemSizes(True)
        self.list.setIconSize(QSize(24, 24))
        self.list.setMinimumHeight(104)
        self.list.setMaximumHeight(180)
        self.list.setStyleSheet("""
            QListWidget {border:2px solid #49415F;}
            QListWidget::item {padding:3px 4px;}
            QListWidget::item:selected {background:#6540B9; color:white;}
            QListWidget:focus {border:2px solid #CDB8FF;}
        """)
        self.list.setDragDropMode(QAbstractItemView.DragOnly)
        self.list.setDefaultDropAction(Qt.CopyAction)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.setTextElideMode(Qt.ElideRight)
        self.list.viewport().installEventFilter(self)
        self.list.installEventFilter(self)
        self.list.currentRowChanged.connect(self._pick)
        self.list.itemClicked.connect(self._click)
        layout.addWidget(self.list, 1)
        self.wheel.preview.connect(self._preview)
        self.wheel.committed.connect(self._commit)
        self.set_colors([], [], -1)

    def eventFilter(self, obj, event):
        if (
            obj is self.list
            and event.type() in (QEvent.ShortcutOverride, QEvent.KeyPress)
            and event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space)
        ):
            if (
                event.type() == QEvent.KeyPress
                and self._active >= 0
                and not event.isAutoRepeat()
            ):
                self.picked.emit(self._active)
            event.accept()
            return True
        if event.type() == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
            self._reselect = (
                self.list.row(self.list.itemAt(event.position().toPoint()))
                == self._active
            )
        return super().eventFilter(obj, event)

    def _click(self, item):
        if self._reselect and self.list.row(item) == self._active:
            self.picked.emit(self._active)
        self._reselect = False

    def _preview(self, code):
        self._error(False)
        self.hex.setText(code)
        self.sample.setStyleSheet(
            f"background:{code};border:1px solid #9386AC;border-radius:6px;"
        )
        self.sample.setAccessibleName("Amostra " + code)

    def _error(self, invalid):
        if self.hex.property("invalid") == invalid:
            return
        self.hex_label.setText("HEX inválido" if invalid else "Cor HEX")
        self.hex.setProperty("invalid", invalid)
        self.hex.style().unpolish(self.hex)
        self.hex.style().polish(self.hex)
        self.hex.setAccessibleDescription(
            "Código inválido. Use seis dígitos hexadecimais."
            if invalid
            else "Pressione Enter para confirmar."
        )

    def _typed(self):
        code = self.hex.text().strip().upper()
        if not re.fullmatch(r"#?[0-9A-F]{6}", code):
            self._error(True)
            self.hex.selectAll()
            return
        self._commit("#" + code.lstrip("#"))

    def _commit(self, code):
        if self._active < 0:
            return
        changed = self._colors[self._active] != code
        self._colors[self._active] = code
        self._update_row(self._active)
        self._sync()
        if changed:
            self.edited.emit(code)

    def _sync_on_blur(self):
        if not self.hex.hasFocus():
            self._sync()

    def _sync(self):
        valid = self._active >= 0
        self.hex.setEnabled(valid)
        self.wheel.setEnabled(valid)
        code = self._colors[self._active] if valid else "#000000"
        self.wheel.set_color(code)
        self._preview(code)
        if not valid:
            self.hex.clear()

    def set_colors(self, colors, counts, active):
        self._colors = [QColor(c).name().upper() for c in colors]
        self._counts = [
            int(counts[i]) if i < len(counts) else 0 for i in range(len(colors))
        ]
        self._active = int(active) if 0 <= active < len(colors) else -1
        with QSignalBlocker(self.list):
            while self.list.count() > len(colors):
                self.list.takeItem(self.list.count() - 1)
            for i in range(len(colors)):
                self._update_row(i)
            if self.list.currentRow() != self._active:
                self.list.setCurrentRow(self._active)
        self.add_btn.setEnabled(len(colors) < 15)
        self.add_btn.setToolTip(
            "Adicionar filamento"
            if len(colors) < 15
            else "Limite de 15 filamentos atingido."
        )
        self._sync()

    def _update_row(self, i):
        item = self.list.item(i) or QListWidgetItem(self.list)
        code = self._colors[i]
        count = self._counts[i]
        amount = f"{count:,}".replace(",", ".")
        faces = f"{amount} {'face' if count == 1 else 'faces'}"
        item.setText(f"{i + 1:02}   {code}   ·   {faces}")
        item.setIcon(_swatch(code, i == self._active))
        info = f"Filamento {i + 1}, {code}, {faces}"
        item.setData(Qt.AccessibleTextRole, info)
        item.setToolTip(f"{info}. Clique para selecionar ou arraste até a camada.")

    def _pick(self, index):
        if index < 0 or index == self._active:
            return
        previous, self._active = self._active, index
        if previous >= 0:
            self._update_row(previous)
        self._update_row(index)
        self._sync()
        self.picked.emit(index)
