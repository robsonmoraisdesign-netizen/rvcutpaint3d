"""RV PaintCut 3D. Execute com Python 3.12."""

import sys, traceback, math
from pathlib import Path
import numpy as np
import manifold3d as md
from PySide6.QtCore import Qt, QSize, QSignalBlocker
from PySide6.QtGui import QColor, QShortcut, QKeySequence
from PySide6.QtWidgets import (
    QMainWindow,
    QApplication,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QFileDialog,
    QComboBox,
    QCheckBox,
    QSpinBox,
    QInputDialog,
    QMessageBox,
    QDoubleSpinBox,
    QScrollArea,
    QTabWidget,
)
from core import Model, Layer, Mark, split
from formats import read, write3mf, write_parts
from viewport import View
from colorpanel import ColorPanel
import direct
from surface_paths import extract, extract_all
from outliner import Outliner
from copy import copy

TOOLS = [
    "Pincel",
    "Caneta",
    "Bézier",
    "Laço livre",
    "Elipse",
    "Retângulo",
    "Preencher",
    "Interior",
    "Selecionar",
]
HELP = [
    "Arraste para pintar. Alt subtrai da camada.",
    "Clique nos pontos e volte ao início para pintar. Enter também fecha.",
    "Arraste ao inserir um nó. Ajuste as alças ou mova os nós. Enter conclui.",
    "Solte o mouse para pintar. Cruzamentos alternam o interior.",
    "Arraste na diagonal. Shift cria um círculo.",
    "Arraste na diagonal. Shift cria um quadrado.",
    "Clique para expandir a seleção até o limite angular entre faces.",
    "Pinte uma borda fechada com o pincel nesta camada. Clique dentro para preencher até a borda.",
    "Clique na peça e arraste um nó. Shift cria alças. Duplo clique insere um nó. Delete remove.",
]
from visual import STYLE, app_icon, render_svg, splash, button
from icons import icon as tool_icon
from ajuda import show_help


def row(layout):
    r = QHBoxLayout()
    r.setSpacing(5)
    layout.addLayout(r)
    return r


def label(layout, text, style="section"):
    l = QLabel(text)
    l.setObjectName(style)
    l.setWordWrap(True)
    layout.addWidget(l)
    return l


def combo(layout, options):
    b = QComboBox()
    b.addItems(options)
    layout.addWidget(b)
    return b


def demo():
    profile = np.array(
        [
            [0, 0],
            [18, 0],
            [21, 2],
            [25, 13],
            [27, 21],
            [27, 25],
            [26, 30],
            [23, 36],
            [16, 43],
            [12, 49],
            [12, 56],
            [14, 58],
            [14, 61],
            [12, 63],
            [10, 61],
            [10, 48],
            [14, 42],
            [21, 35],
            [24, 29],
            [25, 22],
            [23, 13],
            [19, 3],
            [0, 3],
        ],
        float,
    )
    obj = md.CrossSection([profile]).revolve(128).to_mesh()
    m = Model(obj.vert_properties.copy(), obj.tri_verts.copy())
    while len(m.f) < 50000:
        m.refine()
    z = m.p[m.f, 2].mean(axis=1)
    m.base[(z < 2) | (z > 56)] = 3
    m.colors = ["#E8E4F6", "#18CFA8", "#FF814F", "#343149", "#B196FF", "#753CE6"]
    m.base[(z > 13) & (z < 30)] = 5
    m.base[(z > 30) & (z < 36)] = 4
    return m


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("RV PaintCut 3D   •   0.5")
        area = QApplication.primaryScreen().availableGeometry()
        self.resize(min(1420, area.width() - 24), min(896, area.height() - 64))
        self.setWindowIcon(app_icon())
        self.busy = False
        self.dirty = False
        self.undo = []
        self.redo = []
        center = QWidget()
        center.setObjectName("center")
        self.setCentralWidget(center)
        outer = QVBoxLayout(center)
        outer.setContentsMargins(14, 10, 14, 8)
        top = row(outer)
        logo = QLabel()
        logo.setAccessibleName("RV PaintCut 3D")
        logo.setPixmap(render_svg("logo.svg", 440, 84))
        logo.setScaledContents(True)
        logo.setFixedSize(220, 42)
        top.addWidget(logo)
        top.addSpacing(12)
        self.filename = label(top, "Vaso de demonstração", "hint")
        self.filename.setTextFormat(Qt.PlainText)
        self.filename.setWordWrap(False)
        self.filename.setMinimumWidth(40)
        top.addStretch()
        button(top, "Ajuda", lambda: show_help(self))
        self.ub = button(top, "Desfazer", self.back)
        self.rb = button(top, "Refazer", lambda: self.restore(self.redo, self.undo))
        button(top, "Abrir", self.open)
        button(top, "Salvar projeto", self.save)
        button(top, "Exportar 3MF", self.export, "primary")
        main = row(outer)
        left = QWidget()
        sidebar = QScrollArea()
        sidebar.setFixedWidth(58)
        sidebar.setWidgetResizable(True)
        sidebar.setWidget(left)
        main.addWidget(sidebar)
        l = QVBoxLayout(left)
        l.setContentsMargins(0, 2, 9, 2)
        l.setSpacing(4)
        self.tools = []
        for i, t in enumerate(TOOLS):
            b = button(l, t, lambda i=i: self.choose(i), "tool")
            key = (
                "brush",
                "pen",
                "bezier",
                "lasso",
                "ellipse",
                "rect",
                "fill",
                "interior",
                "select",
            )[i]
            b.setIcon(tool_icon(key, "#D7C2FF", 22))
            b.setIconSize(QSize(22, 22))
            b.setText("")
            b.setAccessibleName(t)
            b.setToolTip(t + " · " + HELP[i])
            b.setAccessibleDescription(HELP[i])
            b.setCheckable(True)
            self.tools.append(b)
        l.insertWidget(0, self.tools[8])
        l.addStretch()
        middle = QVBoxLayout()
        main.addLayout(middle, 1)
        views = row(middle)
        self.tool_name = label(views, "Selecionar")
        self.tool_name.setWordWrap(False)
        self.size_label = label(views, "DIÂMETRO")
        self.diameter = QDoubleSpinBox()
        self.diameter.setRange(0.05, 500)
        self.diameter.setSingleStep(0.25)
        self.diameter.setValue(4)
        self.diameter.setSuffix(" mm")
        self.diameter.setAccessibleName("Diâmetro do pincel em milímetros")
        views.addWidget(self.diameter)
        self.spin = QSpinBox()
        self.spin.setRange(1, 180)
        self.spin.setValue(30)
        views.addWidget(self.spin)
        views.addStretch()
        self.v = View()
        self.v.picked_face.connect(self.pick_face)
        self.v.dropped.connect(self.drop_color)
        self.v.curve_edit.connect(self.edit_curve)
        self.blank = QCheckBox("Sem preenchimento")
        self.blank.setToolTip("Guarde só o contorno. Arraste uma cor para preenchê-lo.")
        self.blank.toggled.connect(self.settings)
        for t, y, p in [
            ("Frente", 0, 0),
            ("Topo", 0, math.pi / 2),
            ("Lado", math.pi / 2, 0),
            ("3D", 0.62, 0.48),
        ]:
            button(views, t, lambda y=y, p=p: self.v.camera(y, p))
        button(views, "Enquadrar", lambda: self.v.camera(self.v.yaw, self.v.pitch))
        views.addStretch()
        self.options = QWidget()
        controls = QHBoxLayout(self.options)
        controls.setContentsMargins(0, 0, 0, 0)
        self.space = combo(controls, ["Plano", "Snap na face"])
        self.space.setToolTip(
            "Plano mantém a direção do primeiro clique. Snap prende os nós à malha."
        )
        self.distance = QSpinBox()
        self.distance.setRange(-5000, 5000)
        self.distance.setSuffix(" mm")
        self.distance.setToolTip(
            "Distância do plano ao centro do modelo, na direção da câmera inicial"
        )
        controls.addWidget(self.distance)
        self.contours = combo(
            controls, ["Um contorno", "Entre duas linhas", "Dois contornos"]
        )
        self.reverse = QCheckBox("Inverter")
        self.reverse.setAccessibleName("Inverter o próximo desenho, incluindo o verso")
        for choice, title in ((self.space, "Projeção"), (self.contours, "Contornos")):
            choice.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            choice.setMinimumContentsLength(8)
            choice.setAccessibleName(title)
        self.distance.setMinimumWidth(94)
        self.distance.setAccessibleName("Distância do plano em milímetros")
        controls.addWidget(self.reverse)
        self.reverse.setToolTip(
            "Usar todas as faces fora do desenho, inclusive no verso"
        )
        self.reverse.toggled.connect(lambda value: setattr(self.v, "invert", value))
        self.space.currentIndexChanged.connect(self.settings)
        self.distance.valueChanged.connect(self.settings)
        self.contours.currentIndexChanged.connect(self.settings)
        middle.addWidget(self.options)
        self.step = label(middle, "", "step")
        self.step.setAlignment(Qt.AlignCenter)
        middle.addWidget(self.v, 1)
        actions = row(middle)
        self.hint = label(actions, "", "hint")
        actions.setStretch(0, 1)
        actions.addWidget(self.blank)
        self.apply_btn = button(actions, "Concluir", lambda: self.v.finish(), "primary")
        self.point_back = button(
            actions, "Voltar um ponto", lambda: self.v.undo_point()
        )
        self.escape = button(actions, "Cancelar", lambda: self.v.cancel())
        self.tip = label(
            middle,
            "Direito gira   •   Roda aproxima   •   Botão central desloca",
            "hint",
        )
        self.tip.setAlignment(Qt.AlignCenter)
        right = QScrollArea()
        right.setFixedWidth(324)
        main.addWidget(right)
        panel = QWidget()
        right.setWidget(panel)
        right.setWidgetResizable(True)
        r = QVBoxLayout(panel)
        mode = row(r)
        self.paint = button(mode, "Pintura", lambda: self.mode(False))
        self.paint.setCheckable(True)
        self.cut = button(mode, "Corte", lambda: self.mode(True))
        self.cut.setCheckable(True)
        self.paintpanel = QWidget()
        r.addWidget(self.paintpanel)
        p = QVBoxLayout(self.paintpanel)
        p.setContentsMargins(0, 0, 0, 0)
        self.filaments = label(p, "CORES DO PROJETO")
        self.colors_panel = ColorPanel()
        self.colors_panel.picked.connect(self.pick_color)
        self.colors_panel.edited.connect(self.edit_color)
        self.colors_panel.add_color.connect(self.new_color)
        p.addWidget(self.colors_panel)
        self.tabs = QTabWidget()
        p.addWidget(self.tabs, 1)
        self.tree = Outliner()
        for sig, fn in [
            (self.tree.selected, self.select),
            (self.tree.visibility, self.visibility),
            (self.tree.create_folder, self.create_folder),
            (self.tree.delete_folder, self.delete_folder),
            (self.tree.paint_item, self.paint_item),
            (self.tree.paint_folder, self.paint_folder),
            (self.tree.move_item, self.move_item),
            (self.tree.rename_item, self.rename_item),
            (self.tree.remove_item, self.remove_item),
            (self.tree.clear_fill, self.clear_fill),
        ]:
            sig.connect(fn)
        self.tabs.addTab(self.tree, "Geometrias")
        options_tab = QWidget()
        groups_tab = QWidget()
        self.tabs.addTab(options_tab, "Opções")
        self.tabs.addTab(groups_tab, "Grupos")
        p = QVBoxLayout(options_tab)
        lr = row(p)
        button(lr, "↑", lambda: self.shift(1))
        button(lr, "↓", lambda: self.shift(-1))
        button(lr, "Refinar malha ×4", self.refine)
        self.op = combo(
            p, ["Somar à máscara", "Subtrair da máscara", "Alternar interior"]
        )
        self.smooth = QCheckBox("Refinar bordas no plano")
        self.smooth.setToolTip(
            "Subdivide apenas a vizinhança do contorno projetado. Ctrl+Z também desfaz a subdivisão."
        )
        self.smooth.setChecked(True)
        self.smooth.toggled.connect(lambda v: setattr(self.v, "adaptive", v))
        p.addWidget(self.smooth)
        self.through = QCheckBox("Atravessar o modelo")
        p.addWidget(self.through)
        self.through.toggled.connect(lambda v: setattr(self.v, "through", v))
        button(p, "Inverter máscara da camada", self.flip_layer)
        p.addStretch()
        p = QVBoxLayout(groups_tab)
        p.setContentsMargins(0, 6, 0, 0)
        label(p, "GRUPOS DE FACES")
        label(
            p,
            "Guarde a máscara da camada e aplique em outra cor. Salve o projeto para manter os grupos.",
            "hint",
        )
        self.groups = combo(p, [])
        self.groups.setAccessibleName("Grupos de faces")
        g = row(p)
        button(g, "Salvar grupo", self.save_group)
        button(g, "Aplicar", self.apply_group)
        button(g, "Excluir grupo", self.delete_group)
        p.addStretch()
        self.cutpanel = QWidget()
        r.addWidget(self.cutpanel)
        c = QVBoxLayout(self.cutpanel)
        c.setContentsMargins(0, 0, 0, 0)
        label(c, "CORTE POR PROJEÇÃO")
        self.kind = combo(
            c,
            [
                "Faixa entre duas linhas",
                "Contorno fechado ou anel",
                "Duas extremidades",
            ],
        )
        self.op.setAccessibleName("Operação de máscara")
        self.kind.setAccessibleName("Tipo de corte")
        self.kind.currentIndexChanged.connect(lambda _: self.mode(True))
        self.instructions = label(c, "", "hint")
        self.npaths = label(c, "")
        cr = row(c)
        button(cr, "Voltar", self.v.undo_point)
        button(cr, "Limpar", self.v.clear)
        self.run = button(c, "Exportar peças (.zip)", self.slice, "primary")
        label(
            c,
            "O corte atravessa todo o sólido. As peças saem alinhadas em um ZIP. A pintura permanece no projeto.",
            "hint",
        )
        r.setStretch(1, 1)
        self.status = label(outer, "", "hint")
        self.v.notice.connect(self.note)
        self.v.changed.connect(self.cutstatus)
        self.v.clicked.connect(self.fill)
        self.v.selected.connect(self.mark)
        self.diameter.valueChanged.connect(lambda n: setattr(self.v, "brush_mm", n))
        for key, fn in [
            ("F1", lambda: show_help(self)),
            ("Delete", self.v.remove_node),
            ("Ctrl+Z", self.back),
            ("Ctrl+Y", lambda: self.restore(self.redo, self.undo)),
            ("Ctrl+O", self.open),
            ("Ctrl+S", self.save),
            ("Return", lambda: self.v.finish()),
            ("Escape", self.v.cancel),
            ("Enter", self.v.finish),
            ("Backspace", self.v.undo_point),
        ]:
            QShortcut(QKeySequence(key), self, activated=fn)
        self.load(demo(), "Vaso de demonstração")

    def load(self, m, name):
        if not m.native:
            legacy = m.layers
            base = copy(m)
            base.layers = []
            docs = extract_all(base)
            m.layers = []
            for slot in np.unique(base.slots()).tolist():
                ids = np.flatnonzero(base.slots() == slot).astype("i")
                m.layers.append(
                    Layer(
                        f"Cor {slot + 1:02}",
                        slot,
                        marks=[Mark("Origem", 0, ids)],
                        origin=True,
                        vector=docs.get(
                            slot, dict(kind="surface", paths=[], closed=[])
                        ),
                    )
                )
            for layer in legacy:
                if layer.marks or layer.under or layer.vector:
                    m.layers.append(layer)
            m.native = True
        self.m = m
        self.i = len(m.layers) - 1
        self.active = self.layer.slot
        self.op.setCurrentIndex(0)
        with QSignalBlocker(self.blank):
            self.blank.setChecked(False)
        self.v.isolated = None
        self.undo = []
        self.redo = []
        self.dirty = False
        self.filename.setText(name[:23] + ("…" if len(name) > 23 else ""))
        self.filename.setToolTip(name)
        self.v.load(m)
        self.mode(False, force=True)
        self.tabs.setCurrentIndex(0)
        self.refresh()
        if m.warning:
            QMessageBox.warning(self, "Importação parcial", m.warning)

    def note(self, text):
        self.tip.setText(text)

    def settings(self, *_):
        v = self.v
        pen = v.tool in (1, 2)
        self.space.setEnabled(pen and not v.nodes and not v.pending)
        self.space.setVisible(pen)
        v.snap = v.cut < 0 and pen and self.space.currentIndex() == 1
        v.multiple = self.contours.currentIndex() if 1 <= v.tool <= 5 else 0
        v.offset = self.distance.value()
        self.options.setVisible(v.cut < 0 and v.tool <= 5)
        if v.tool == 0:
            v.offset = 0
        self.distance.setEnabled(not v.snap and not v.nodes and not v.pending)
        self.distance.setVisible(not v.snap and v.tool != 0)
        self.contours.setEnabled(v.tool != 0 and not v.nodes and not v.pending)
        self.contours.setVisible(v.tool != 0)
        self.smooth.setVisible(
            not v.snap and 0 <= v.tool <= 5 and len(self.m.f) < 2000000
        )
        self.through.setEnabled(not v.snap and v.tool <= 5)
        self.reverse.setEnabled(v.tool <= 5)
        self.size_label.setVisible(v.tool in (0, 6))
        self.size_label.setText("DIÂMETRO" if v.tool == 0 else "ÂNGULO MÁXIMO")
        self.spin.setAccessibleName(self.size_label.text())
        self.apply_btn.setVisible(pen)
        self.apply_btn.setEnabled(len(v.nodes) >= (3 if v.closed() else 2))
        self.escape.setEnabled(bool(v.nodes or v.pending))
        self.point_back.setEnabled(bool(v.nodes or v.pending or v.paths))
        if hasattr(self, "undo"):
            self.ub.setEnabled(bool(self.undo or v.nodes or v.paths or v.pending))
        if v.cut >= 0:
            text = (
                "Desenhe o primeiro limite"
                if not v.paths
                else "Desenhe o segundo limite"
            )
            if len(v.paths) == 2:
                text = "Pronto para exportar as peças"
            elif len(v.paths) == 1 and v.cut == 1:
                text = "Primeiro contorno pronto · Segundo opcional"
            self.step.setText("Corte   /   " + text)
        elif v.multi:
            self.step.setText(
                "2 de 2   /   Conclua o segundo limite para pintar a faixa"
                if v.pending
                else "1 de 2   /   Desenhe o primeiro limite"
            )
        else:
            self.step.setText(
                "Na superfície   /   Gire com o botão direito"
                if v.snap
                else "Plano   /   Projeção pela vista do primeiro clique"
            )
        self.step.setVisible(v.cut >= 0 or bool(v.multi) or pen)
        if v.cut >= 0:
            self.apply_btn.setText("Concluir ↵")
        elif v.multi and not v.pending:
            self.apply_btn.setText("Concluir 1º ↵")
        else:
            self.apply_btn.setText("Pintar faixa ↵" if v.multi else "Pintar ↵")
        if v.cut >= 0:
            self.hint.setText(
                "Desenhe de fora a fora. Enter conclui a linha."
                if v.cut == 0
                else "Feche o limite para definir o recorte."
            )
        elif v.multi == 1:
            self.hint.setText(
                "Faça duas linhas abertas. Enter conclui cada linha. A faixa recebe a cor."
            )
        elif v.cut < 0 and v.multi == 2:
            self.hint.setText(
                "Feche dois contornos. Com Snap, dê uma volta na peça em cada limite."
                if v.snap
                else "Desenhe uma forma dentro da outra. A faixa recebe a cor."
            )
        elif v.snap:
            self.hint.setText(
                "Clique na superfície. Gire com o botão direito. Feche no início ou com Enter. Ctrl cria um nó sobreposto."
            )
        else:
            self.hint.setText(HELP[v.tool])

        if v.review is not None:
            self.apply_btn.setText("Aplicar região ↵")
            self.step.setText("Prévia em dourado  /  Clique no outro lado para trocar")
            self.hint.setText(
                "Gire para conferir. Clique na outra região para trocar. Enter aplica a seleção dourada."
            )
            self.reverse.setEnabled(False)
        self.blank.setVisible(v.cut < 0 and v.tool != 8)
        self.point_back.setVisible(v.tool in (1, 2) or bool(v.pending))
        self.escape.setVisible(bool(v.nodes or v.pending))
        if self.blank.isChecked() and v.cut < 0 and not v.review:
            self.apply_btn.setText("Concluir ↵")
        self.apply_btn.setAccessibleName(self.apply_btn.text().replace("↵", "").strip())

    def drawing(self):
        return bool(self.v.nodes or self.v.pending or self.v.paths)

    def choose(self, i, force=False):
        if not force and i == self.v.tool:
            self.tools[i].setChecked(True)
            return
        if (
            not force
            and (self.v.nodes or self.v.pending)
            and not self.ask("Trocar de ferramenta e descartar o traçado em andamento?")
        ):
            self.tools[i].setChecked(False)
            return
        self.v.pending = []
        self.v.reset()
        self.v.tool = i
        self.tool_name.setText(TOOLS[i])
        self.contours.model().item(1).setEnabled(i not in (4, 5))
        if i in (4, 5) and self.contours.currentIndex() == 1:
            self.contours.setCurrentIndex(0)
        self.hint.setText(HELP[i])
        for j, b in enumerate(self.tools):
            b.setChecked(i == j)
        self.spin.setVisible(i == 6)
        self.diameter.setVisible(i == 0)
        self.spin.setSuffix("°" if i == 6 else " px")
        self.settings()
        self.show_curves()
        self.v.update()

    def mode(self, cut, force=False):
        desired = self.kind.currentIndex() if cut else -1
        if not force and (
            self.v.cut == desired
            or (
                self.drawing()
                and not self.ask(
                    "Trocar de modo e descartar os contornos em andamento?"
                )
            )
        ):
            self.paint.setChecked(self.v.cut < 0)
            self.cut.setChecked(self.v.cut >= 0)
            if self.v.cut >= 0:
                with QSignalBlocker(self.kind):
                    self.kind.setCurrentIndex(self.v.cut)
            return
        self.note(
            "A vista fica fixa após iniciar o corte."
            if cut
            else "Direito gira   •   Roda aproxima   •   Botão central desloca"
        )
        self.paint.setChecked(not cut)
        self.cut.setChecked(cut)
        self.paintpanel.setVisible(not cut)
        self.cutpanel.setVisible(cut)
        self.v.cut = self.kind.currentIndex() if cut else -1
        self.v.clear()
        self.instructions.setText(
            [
                "Use duas linhas abertas. Comece e termine fora da peça. Pressione Enter depois de cada linha.",
                "Faça um contorno fechado. Para um anel, desenhe outro dentro dele.",
                "Cubra cada extremidade com uma forma fechada. A parte que sobrar será o meio.",
            ][self.kind.currentIndex()]
        )
        for j, b in enumerate(self.tools):
            b.setEnabled(not cut or (1 <= j <= 5 and (self.v.cut != 0 or j <= 3)))
        self.choose(1 if cut else 8, force=True)

    def cutstatus(self):
        self.settings()
        n = len(self.v.paths)
        self.npaths.setText(f"{n} de 2 contornos")
        self.run.setEnabled(not self.v.nodes and n >= (1 if self.v.cut == 1 else 2))

    def slice(self):
        path = QFileDialog.getSaveFileName(
            self, "Salvar peças", "RV-Corte.zip", "ZIP (*.zip)"
        )[0]
        if path:
            frame = np.column_stack((self.v.basis(), self.m.center))
            parts = split(self.m, self.v.paths, frame, self.v.cut)
            write_parts(parts, path)
            self.note(f"{len(parts)} sólidos exportados.")

    def snapshot(self):
        return (
            [
                Layer(
                    l.name,
                    l.slot,
                    l.visible,
                    l.marks.copy(),
                    l.vector,
                    l.under.copy(),
                    l.folder,
                    l.filled,
                    l.origin,
                )
                for l in self.m.layers
            ],
            self.m.colors.copy(),
            self.i,
            self.m.groups.copy(),
            self.m.folders.copy(),
            self.active,
            self.m,
        )

    def checkpoint(self):
        self.undo.append(self.snapshot())
        self.undo = self.undo[-40:]
        # Bound retained geometry after consecutive local subdivisions.
        total = 0
        seen = set()
        for i, state in enumerate(reversed(self.undo)):
            m = state[-1]
            if id(m) not in seen:
                total += m.p.nbytes + m.f.nbytes + m.base.nbytes
                seen.add(id(m))
            if total > 240 * 1024**2 and i:
                self.undo = self.undo[-i:]
                break
        self.redo = []
        self.dirty = True

    def restore(self, src, dst):
        if src:
            self.v.end_review()
            dst.append(self.snapshot())
            prev = self.m
            layers, colors, self.i, groups, folders, self.active, self.m = src.pop()
            self.m.folders = folders
            self.m.layers, self.m.colors, self.m.groups = layers, colors, groups
            if self.m is not prev:
                self.v.load(self.m, False)
            self.dirty = True
            self.refresh()

    def back(self):
        if self.v.nodes or self.v.paths or self.v.pending:
            self.v.undo_point()
        else:
            self.restore(self.undo, self.redo)

    @property
    def layer(self):
        return self.m.layers[self.i]

    def show_curves(self):
        v = self.v
        v.guides = []
        for i, l in enumerate(self.m.layers):
            if not l.visible or not l.vector or l.vector.get("kind") != "surface":
                continue
            if not l.filled and (i != self.i or v.tool != 8):
                v.guides.extend(
                    direct.sample(np.array(r), c)
                    for r, c in zip(l.vector["paths"], l.vector["closed"])
                )
        direct.set_curves(v, self.layer.vector, v.tool == 8 and self.layer.visible)

    def refresh(self):
        self.tree.set_data(self.m.layers, self.m.folders, self.m.colors, self.i)
        self.detail()
        self.v.recolor()
        self.ub.setEnabled(bool(self.undo or self.drawing()))
        self.rb.setEnabled(bool(self.redo))
        self.status.setText(
            f"{len(self.m.f):,} faces   •   "
            + " × ".join(f"{x:.2f}" for x in np.ptp(self.m.p, axis=0))
            + " mm    •    RV PaintCut 3D  0.5"
        )

    def detail(self):
        self.v.feedback = QColor(self.m.colors[self.active])
        self.filaments.setText(f"CORES DO PROJETO    /    {self.active + 1:02}")
        self.colors_panel.set_colors(
            self.m.colors,
            np.bincount(self.m.slots(), minlength=len(self.m.colors)),
            self.active,
        )
        name = self.groups.currentText()
        self.groups.clear()
        self.groups.addItems(list(self.m.groups))
        if name in self.m.groups:
            self.groups.setCurrentText(name)
        self.show_curves()

    def select(self, i):
        if self.drawing():
            return self.note("Conclua o desenho primeiro.")
        self.i = i
        self.active = self.layer.slot
        if self.layer.vector is None:
            self.layer.vector = extract(self.m, self.layer.mask(len(self.m.f)))
        self.choose(8)
        self.tree.set_data(self.m.layers, self.m.folders, self.m.colors, i)
        self.detail()
        if self.layer.vector.get("kind") != "surface":
            return self.note(
                "Vetor 0.4 preservado. Para editar a borda 3D, selecione a máscara de origem."
            )
        self.note(
            self.layer.name + " · Arraste um nó ou uma alça."
            if self.v.curves
            else "Sem borda entre cores nesta geometria."
        )

    def pick_color(self, i):
        if self.v.tool == 8:
            for j in reversed(range(len(self.m.layers))):
                if self.m.layers[j].slot == i and self.m.layers[j].visible:
                    return self.select(j)
        self.slot(i)

    def slot(self, i):
        self.active = i
        self.detail()
        self.note(
            f"Cor {i + 1:02} selecionada · arraste para a peça, uma geometria ou uma pasta."
        )

    def new_color(self):
        if len(self.m.colors) >= 15:
            return self.note("Limite de 15 filamentos.")
        self.checkpoint()
        self.active = len(self.m.colors)
        self.m.colors.append(QColor.fromHsv((self.active * 137) % 360, 190, 235).name())
        self.refresh()
        self.note("Ajuste a nova cor na roda e arraste para a peça.")

    def edit_color(self, hexcode):
        if QColor(hexcode) == QColor(self.m.colors[self.active]):
            return
        self.checkpoint()
        self.m.colors[self.active] = hexcode
        self.refresh()
        self.note("Filamento atualizado em todas as geometrias que o usam.")

    def pick_face(self, face):
        i = self.at_face(face)
        if i is not None:
            self.select(i)
        else:
            self.slot(int(self.m.slots()[face]))

    def at_face(self, face, drop=False):
        for i in reversed(range(len(self.m.layers))):
            l = self.m.layers[i]
            if (
                l.visible
                and (l.filled or drop or not l.origin)
                and l.mask(len(self.m.f))[face]
            ):
                return i

    def drop_color(self, face, slot):
        i = self.at_face(face, True)
        if i is None or (self.m.layers[i].origin and self.m.layers[i].filled):
            if self.drawing():
                return self.note("Conclua o desenho antes de soltar uma cor.")
            slots = self.m.slots()
            ids = self.m.flood(face, 180, slots != slots[face])
            self.active = slot
            self.blank.setChecked(False)
            self.mark(ids, name="Preenchimento", operation=0)
        else:
            self.paint_item(i, slot)

    def edit_curve(self, k, old, new):
        anchor = self.v.anchor
        try:
            out = direct.update_mask(self.v, self.i, k, old, new)
        except ValueError as e:
            self.show_curves()
            return self.note(str(e))
        self.checkpoint()
        self.m = out
        self.v.load(out, False)
        self.refresh()
        self.v.anchor = anchor
        self.v.update()
        self.note("Curva atualizada · Ctrl+Z desfaz.")

    def visibility(self, i, visible):
        if self.m.layers[i].visible != visible:
            self.checkpoint()
            self.m.layers[i].visible = visible
            self.refresh()

    def paint_item(self, i, s):
        self.assign([i], s)

    def paint_folder(self, name, s):
        self.assign([i for i, l in enumerate(self.m.layers) if l.folder == name], s)

    def assign(self, indices, s):
        if not indices:
            return self.note("A pasta está vazia.")
        self.checkpoint()
        for i in indices:
            l = self.m.layers[i]
            l.slot = s
            l.filled = True
        self.i, self.active = indices[-1], s
        self.refresh()
        self.note(f"Cor {s + 1:02} aplicada a {len(indices)} geometria(s).")

    def create_folder(self, name):
        name = name.strip()
        if not name or name in self.m.folders:
            return self.note("Use um nome de pasta único.")
        self.checkpoint()
        self.m.folders.append(name)
        self.refresh()

    def delete_folder(self, name):
        if name not in self.m.folders:
            return
        self.checkpoint()
        for l in self.m.layers:
            if l.folder == name:
                l.folder = ""
        self.m.folders.remove(name)
        self.refresh()

    def move_item(self, i, name):
        if name and name not in self.m.folders:
            return
        self.checkpoint()
        self.m.layers[i].folder = name
        self.refresh()

    def clear_fill(self, i):
        self.checkpoint()
        self.m.layers[i].filled = False
        self.i = i
        self.refresh()

    def rename_item(self, i, name):
        self.checkpoint()
        self.m.layers[i].name = name
        self.refresh()

    def remove_item(self, i):
        if self.m.layers[i].origin or len(self.m.layers) == 1:
            return self.note("A máscara original pode ser ocultada ou recolorida.")
        self.checkpoint()
        self.m.layers.pop(i)
        self.i = min(self.i - int(i < self.i), len(self.m.layers) - 1)
        self.active = self.layer.slot
        self.refresh()

    def shift(self, d):
        j = self.i + d
        if 0 <= j < len(self.m.layers):
            self.checkpoint()
            self.m.layers[self.i], self.m.layers[j] = self.m.layers[j], self.layer
            self.i = j
            self.refresh()

    def save_group(self):
        ids = np.flatnonzero(self.layer.mask(len(self.m.f))).astype("i")
        if not len(ids):
            return self.note("A camada está vazia.")
        name, ok = QInputDialog.getText(
            self, "Salvar grupo", "Nome da máscara da camada", text=self.layer.name
        )
        name = name.strip()
        if not ok or not name:
            return
        if name in self.m.groups and not self.ask("Substituir o grupo existente?"):
            return
        self.checkpoint()
        self.m.groups[name] = ids
        self.refresh()
        self.groups.setCurrentText(name)
        self.note("Grupo criado. Salve o projeto .rvp para mantê-lo.")

    def apply_group(self):
        name = self.groups.currentText()
        if name not in self.m.groups:
            return self.note("Salve um grupo primeiro.")
        self.mark(self.m.groups[name].copy(), False, "Grupo " + name)

    def delete_group(self):
        name = self.groups.currentText()
        if name in self.m.groups:
            self.checkpoint()
            del self.m.groups[name]
            self.refresh()

    def flip_layer(self):
        self.mark(np.arange(len(self.m.f), dtype="i"), name="Inversão", operation=2)

    def mark(self, ids, subtract=False, name=None, operation=None):
        if not len(ids):
            return self.note("Nenhuma face atingida.")
        out = self.v.prepared or self.m
        op = (
            operation
            if operation is not None
            else (1 if subtract else self.op.currentIndex())
        )
        mask = np.zeros(len(out.f), bool)
        mask[ids] = True
        if op:
            if self.layer.origin:
                return self.note("Selecione um desenho para subtrair ou inverter.")
            prev = out.layers[self.i].mask(len(out.f))
            mask = (prev & ~mask) if op == 1 else (prev ^ mask)
        try:
            doc = (
                direct.drawn_path(self.v) if not op and not name else None
            ) or extract(out, mask)
        except ValueError as err:
            return self.note(str(err))
        self.checkpoint()
        if self.m is not out:
            self.m = out
            self.v.load(out, False)
        if not op:
            self.i = len(out.layers)
            out.layers.append(
                Layer(
                    (name or TOOLS[self.v.tool]) + f" {self.i + 1}",
                    self.active,
                    filled=not self.blank.isChecked(),
                )
            )
        self.layer.marks = [
            Mark(name or TOOLS[self.v.tool], 0, np.flatnonzero(mask).astype("i"))
        ]
        self.layer.vector = doc
        self.layer.visible = True
        self.refresh()
        self.note(
            f"{self.layer.name} · {int(mask.sum())} faces · Selecione a geometria para editar os nós."
        )

    def fill(self, seed):
        loop = self.v.tool == 7
        slots = self.m.slots()
        barrier = self.layer.mask(len(self.m.f)) if loop else slots != slots[seed]
        if loop and self.layer.folder:
            for other in self.m.layers:
                if other.folder == self.layer.folder and other.visible:
                    barrier |= other.mask(len(slots))
        if loop and (not barrier.any() or barrier[seed]):
            return self.note("Clique dentro de uma borda já pintada na camada ativa.")
        ids = self.m.flood(seed, 180 if loop else self.spin.value(), barrier)
        if (
            loop
            and len(ids) > 0.6 * len(self.m.f)
            and not self.ask("A região alcança mais de 60% do modelo. Preencher?")
        ):
            return
        self.mark(ids)

    def refine(self):
        if len(self.m.f) > 4194303:
            return self.note(
                "O refinamento global passaria de 16 milhões de faces. Use o refinamento de bordas."
            )
        if self.ask(
            f"Criar {len(self.m.f) * 4:,} faces? As marcações serão mantidas e o histórico será reiniciado."
        ):
            self.v.end_review()
            self.m.refine()
            self.undo = []
            self.redo = []
            self.dirty = True
            self.v.load(self.m, False)
            self.refresh()

    def ask(self, text):
        return QMessageBox.question(self, "RV PaintCut 3D", text) == QMessageBox.Yes

    def open(self):
        path = QFileDialog.getOpenFileName(
            self,
            "Abrir modelo ou projeto",
            "",
            "Modelo ou projeto (*.stl *.obj *.3mf *.rvp)",
        )[0]
        if path and (
            not (self.dirty or self.drawing())
            or self.ask("Descartar alterações e traçados não salvos?")
        ):

            def choose(labels):
                opts = ["Todos os objetos"] + labels
                choice, ok = QInputDialog.getItem(
                    self,
                    "Importar 3MF",
                    "Abrir o conjunto ou uma peça para pintar?",
                    opts,
                    0,
                    False,
                )
                return opts.index(choice) - 1 if ok else None

            model = read(path, choose)
            if model is not None:
                self.load(model, Path(path).name)

    def save(self):
        path = QFileDialog.getSaveFileName(
            self, "Salvar projeto", "Projeto.rvp", "RV PaintCut (*.rvp)"
        )[0]
        if path:
            self.m.save(path)
            self.dirty = False
            self.note("Projeto salvo com as camadas de pintura.")

    def export(self):
        path = QFileDialog.getSaveFileName(
            self, "Exportar pintura", "Pintura.3mf", "3MF (*.3mf)"
        )[0]
        if path:
            write3mf(self.m, path)
            self.note("3MF exportado. Confira os filamentos no fatiador.")

    def closeEvent(self, event):
        if (self.dirty or self.v.nodes or self.v.pending) and not self.ask(
            "Fechar sem salvar as alterações?"
        ):
            event.ignore()
        else:
            self.v.w.Finalize()
            event.accept()


def run():
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("RV.PaintCut.3D")
    app = QApplication(sys.argv)
    app.setApplicationName("RV PaintCut 3D")
    app.setWindowIcon(app_icon())
    start = splash()
    start.show()
    app.processEvents()
    app.setStyleSheet(STYLE)

    def report(kind, error, tb):
        traceback.print_exception(kind, error, tb)
        QMessageBox.warning(
            None,
            "RV PaintCut 3D",
            str(error) or "Não foi possível concluir a operação.",
        )

    sys.excepthook = report
    window = Window()
    window.show()
    start.finish(window)
    sys.exit(app.exec())


if __name__ == "__main__":
    run()
