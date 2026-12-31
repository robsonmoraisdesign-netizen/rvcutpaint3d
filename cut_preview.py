"""Inspect the split solids and assign a project filament to each piece."""

import numpy as np
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QShortcut, QKeySequence, QColor, QIcon, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from core import Model
from formats import polydata
from icons import icon
from viewport import View
from visual import button


class PreviewView(View):
    clicked_at = Signal(int, int)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked_at.emit(event.position().toPoint().x(), self.height() - 1 - event.position().toPoint().y())
            return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        pass


class CutPreview(QWidget):
    def __init__(self, parent, parts, slots):
        from vtkmodules.vtkRenderingCore import vtkActor, vtkPolyDataMapper

        super().__init__(parent)
        self.parts = parts
        self.setAccessibleName("Prévia do corte")
        self.slots = {}
        self.colors = {}
        self.actors = []
        self.meshes = []
        self.names = list(parts)
        self.palette = parent.m.colors
        initial = slots
        layout = QVBoxLayout(self)
        body = QHBoxLayout()
        layout.addLayout(body, 1)
        scene = QVBoxLayout()
        body.addLayout(scene, 1)
        self.choice = QComboBox()
        self.choice.setAccessibleName("Peça em destaque")
        self.choice.addItem(icon("assembly"), "Conjunto")
        self.choice.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.choice.setMinimumContentsLength(12)
        scene.addWidget(self.choice)
        self.view = v = PreviewView()
        v.setAcceptDrops(False)
        v.setAccessibleName("Prévia tridimensional das peças")
        v.tool = 8
        v.clicked_at.connect(self.pick_piece)
        scene.addWidget(v, 1)
        self.transparent = QCheckBox("Outras peças transparentes")
        self.transparent.setChecked(True)
        self.transparent.setToolTip("Desmarque para ver apenas a peça em destaque.")
        scene.addWidget(self.transparent)

        spread = QHBoxLayout()
        scene.addLayout(spread)
        badge = QLabel()
        badge.setPixmap(icon("separate").pixmap(20, 20))
        spread.addWidget(badge)
        spread.addWidget(QLabel("Vista explodida"))
        self.explode = QSlider(Qt.Horizontal)
        self.explode.setRange(0, 100)
        self.explode.setAccessibleName("Vista explodida em porcentagem")
        self.explode.setToolTip("Afasta as peças só na prévia. Zero volta à montagem.")
        spread.addWidget(self.explode, 1)
        self.percent = QLabel("0%")
        self.percent.setMinimumWidth(self.percent.fontMetrics().horizontalAdvance("100%"))
        spread.addWidget(self.percent)
        hint = QLabel("Botão direito gira  ·  Roda aproxima  ·  Botão central desloca")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        scene.addWidget(hint)

        sidebar = QVBoxLayout()
        panel = QWidget()
        panel.setFixedWidth(324)
        panel.setLayout(sidebar)
        body.addWidget(panel)
        sidebar.addWidget(QLabel("CORTE  /  FILAMENTOS"))
        self.summary = QLabel()
        self.summary.setObjectName("step")
        sidebar.addWidget(self.summary)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        rows = QWidget()
        assignments = QVBoxLayout(rows)
        assignments.setContentsMargins(0, 0, 14, 0)
        scroll.setWidget(rows)
        sidebar.addWidget(scroll, 1)
        info = QLabel("Peças com o mesmo filamento ficam na mesma mesa.")
        info.setWordWrap(True)
        info.setObjectName("hint")
        sidebar.addWidget(info)
        swatches = []
        for code in self.palette:
            swatch = QPixmap(16, 16)
            swatch.fill(QColor(code))
            swatches.append(QIcon(swatch))

        v.r.RemoveActor(v.actor)
        for i, (name, part) in enumerate(parts.items()):
            mesh = part.to_mesh()
            model = Model(mesh.vert_properties[:, :3].copy(), mesh.tri_verts.copy())
            data = polydata(model)
            self.meshes.append((model, data))
            actor = vtkActor()
            mapper = vtkPolyDataMapper()
            mapper.SetInputData(data)
            actor.SetMapper(mapper)
            actor.GetProperty().SetAmbient(0.25)
            self.actors.append(actor)
            v.r.AddActor(actor)
            title = name.replace("_", " ")
            self.choice.addItem(f"{title}  ·  {part.volume():.2f} mm³")
            label = QLabel(title)
            label.setTextFormat(Qt.PlainText)
            label.setWordWrap(True)
            assignments.addWidget(label)
            combo = QComboBox()
            label.setBuddy(combo)
            combo.setAccessibleName(f"Filamento de {title}")
            for j, code in enumerate(self.palette):
                combo.addItem(swatches[j], f"{j + 1:02d}   {code}")
            combo.setCurrentIndex(initial.get(name, i % len(self.palette)))
            self.colors[name] = combo
            assignments.addWidget(combo)
            combo.currentIndexChanged.connect(lambda _, i=i: self.recolor(i))
        assignments.addStretch()
        self.scroll = scroll
        v.m = parent.m
        v.yaw, v.pitch, v.mag = parent.v.yaw, parent.v.pitch, parent.v.mag
        v.pan = parent.v.pan.copy()
        # Keep offsets in world coordinates so orbiting reveals the same assembly.
        # Translate only the actors, never the actual meshes or export coordinates.
        n = len(parts)
        cols = int(np.ceil(np.sqrt(n)))
        cells = np.array([(i % cols, -(i // cols)) for i in range(n)], float)
        cells -= (cells.min(0) + cells.max(0)) * .5
        self.offsets = (cells @ v.basis()[:, :2].T) * v.m.size * 1.05
        self.offsets += v.m.center - np.array([m.center for m, _ in self.meshes])
        self.spread_scale = 1 + np.max(np.linalg.norm(self.offsets, axis=1)) * 2 / v.m.size
        self.explode.valueChanged.connect(self.separate)
        self.choice.currentIndexChanged.connect(self.display)
        self.transparent.toggled.connect(self.display)
        self.apply_button = button(sidebar, "Aplicar ao projeto", parent.commit_preview, "primary")
        self.apply_button.setIcon(icon("plates"))
        self.export_button = button(sidebar, "Exportar STL (.zip)", parent.export_preview)
        self.export_button.setIcon(icon("export"))
        self.export_button.setToolTip("Salva as peças alinhadas sem criar mesas no projeto.")
        self.back = button(sidebar, "Voltar sem aplicar", parent.leave_preview)
        self.back.setIcon(icon("back"))
        self.escape = QShortcut(QKeySequence("Escape"), self, activated=self.back.click)
        self.recolor()

    def pick_piece(self, x, y):
        from vtkmodules.vtkRenderingCore import vtkCellPicker

        picker = vtkCellPicker()
        picker.SetTolerance(0.0005)
        picker.Pick(x, y, 0, self.view.r)
        actor = picker.GetActor()
        self.choice.setCurrentIndex(self.actors.index(actor) + 1 if actor in self.actors else 0)

    def recolor(self, index=None):
        for i, name in enumerate(self.names):
            slot = self.colors[name].currentIndex()
            self.slots[name] = slot
            color = QColor(self.palette[slot])
            self.actors[i].GetProperty().SetColor(*color.getRgbF()[:3])
            self.choice.setItemIcon(i + 1, self.colors[name].itemIcon(slot))
        count = len(set(self.slots.values()))
        self.summary.setText(
            f"{len(self.names)} peças  ·  {count} {'mesa' if count == 1 else 'mesas'}"
        )
        if index is not None and self.choice.currentIndex() != index + 1:
            self.choice.setCurrentIndex(index + 1)
        else:
            self.display()

    def separate(self, value):
        fraction = value / 100
        self.percent.setText(f"{value}%")
        for actor, offset in zip(self.actors, self.offsets):
            actor.SetPosition(*(offset * fraction))
        self.view.pan[:] = 0
        self.view.mag = 1 / (1 + (self.spread_scale - 1) * fraction)
        if self.choice.currentIndex():
            self.choice.setCurrentIndex(0)
        else:
            self.display()

    def display(self, *_):
        current = self.choice.currentIndex()
        self.transparent.setEnabled(current != 0)
        if current:
            self.scroll.ensureWidgetVisible(self.colors[self.names[current - 1]])
        for i, actor in enumerate(self.actors, 1):
            other = current not in (0, i)
            actor.SetVisibility(not other or self.transparent.isChecked())
            actor.GetProperty().SetOpacity(0.18 if other else 1.0)
        self.view.render()
