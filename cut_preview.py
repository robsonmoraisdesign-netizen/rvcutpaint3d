"""Read-only display for the actual solids that will go into the ZIP."""

from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QComboBox,
    QCheckBox,
)
from core import Model
from viewport import View
from visual import button


class PreviewView(View):
    def mousePressEvent(self, event):
        from PySide6.QtCore import Qt

        if event.button() != Qt.LeftButton:
            super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        pass


class CutPreview(QDialog):
    def __init__(self, parent, parts):
        super().__init__(parent)
        self.setWindowTitle("Prévia do corte · RV PaintCut 3D")
        self.resize(min(900, parent.width()), min(640, parent.height()))
        layout = QVBoxLayout(self)
        layout.addWidget(
            QLabel("Botão direito gira  ·  Roda aproxima  ·  Botão central desloca")
        )
        self.view = v = PreviewView()
        v.setAcceptDrops(False)
        v.setAccessibleName("Prévia tridimensional das peças alinhadas")
        v.tool = 8
        layout.addWidget(v, 1)
        controls = QHBoxLayout()
        layout.addLayout(controls)
        self.choice = QComboBox()
        self.choice.setAccessibleName("Peça em destaque")
        self.choice.addItem("Conjunto")
        controls.addWidget(self.choice)
        self.transparent = QCheckBox("Outras peças transparentes")
        self.transparent.setChecked(True)
        controls.addWidget(self.transparent)
        self.actors = []
        self.meshes = []
        from formats import polydata
        from vtkmodules.vtkRenderingCore import vtkActor, vtkPolyDataMapper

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
            actor.GetProperty().SetColor(
                *[(0.19, 0.88, 0.74), (0.70, 0.55, 1.0), (1.0, 0.61, 0.27)][i]
            )
            actor.GetProperty().SetAmbient(0.25)
            self.actors.append(actor)
            v.r.AddActor(actor)
            self.choice.addItem(f"{name.replace('_', ' ')}  ·  {part.volume():.2f} mm³")
        v.m = parent.m
        v.yaw, v.pitch, v.mag = parent.v.yaw, parent.v.pitch, parent.v.mag
        v.pan = parent.v.pan.copy()
        self.choice.setCurrentIndex(1)
        self.choice.currentIndexChanged.connect(self.display)
        self.transparent.toggled.connect(self.display)
        actions = QHBoxLayout()
        layout.addLayout(actions)
        back = button(actions, "Voltar ao desenho", self.reject)
        back.setDefault(True)
        back.setFocus()
        button(actions, "Exportar peças (.zip)", self.accept, "primary").setAutoDefault(
            False
        )
        self.display()

    def display(self, *_):
        current = self.choice.currentIndex()
        for i, actor in enumerate(self.actors, 1):
            other = current not in (0, i)
            actor.SetVisibility(not other or self.transparent.isChecked())
            actor.GetProperty().SetOpacity(0.18 if other else 1.0)
        self.view.render()

    def done(self, result):
        self.view.w.Finalize()
        super().done(result)
