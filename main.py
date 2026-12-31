"""RV PaintCut 3D. Execute com Python 3.12."""

import sys, traceback, math
from pathlib import Path
import numpy as np
import native_masks
import manifold3d as md
from PySide6.QtCore import QEvent, Qt, QSize, QSignalBlocker, QSettings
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
    QStackedLayout,
)
from core import Model, Layer, Mark, split, region_paths
from cut_preview import CutPreview, PreviewView
import plates
from color_split import separate_colors
from formats import read, write3mf, write_parts
from viewport import View
from colorpanel import ColorPanel
import direct
from surface_paths import extract, extract_all
from outliner import Outliner
from sketch_panel import SketchPanel
from shapes import SHAPE_OPTIONS, shape_icon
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


class CutDepth(QDoubleSpinBox):
    """Keep editing keys local while the user types a depth."""

    def event(self, event):
        if event.type() == QEvent.ShortcutOverride and event.key() in (
            Qt.Key_Return, Qt.Key_Enter, Qt.Key_Backspace, Qt.Key_Delete,
        ):
            event.accept()
            return True
        return super().event(event)


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("RV PaintCut 3D   •   0.12")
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
        header = QWidget()
        outer.addWidget(header)
        top = QHBoxLayout(header)
        top.setContentsMargins(0, 0, 0, 0)
        self.header = header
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
        self.export_btn = button(top, "Exportar 3MF", self.export, "primary")
        self.preview = None
        self.workspace = QStackedLayout()
        outer.addLayout(self.workspace, 1)
        self.editor = QWidget()
        self.workspace.addWidget(self.editor)
        main = QHBoxLayout(self.editor)
        main.setContentsMargins(0, 0, 0, 0)
        left = QWidget()
        sidebar = QScrollArea()
        sidebar.setFixedWidth(58)
        sidebar.setWidgetResizable(True)
        sidebar.setWidget(left)
        self.sidebar = sidebar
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
        self.v = View()
        self.sketch = SketchPanel(self.v)
        self.tool_name = self.sketch.title
        controls = self.sketch.controls
        self.options = self.sketch.body
        sizes = row(controls)
        self.size_label = label(sizes, "DIÂMETRO")
        self.diameter = QDoubleSpinBox()
        self.diameter.setRange(0.05, 500)
        self.diameter.setSingleStep(0.25)
        self.diameter.setValue(4)
        self.diameter.setSuffix(" mm")
        self.diameter.setAccessibleName("Diâmetro do pincel em milímetros")
        sizes.addWidget(self.diameter)
        self.spin = QSpinBox()
        self.spin.setRange(1, 180)
        self.spin.setValue(30)
        sizes.addWidget(self.spin)
        views.addStretch()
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
            button(views, t, lambda y=y, p=p: self.scene().camera(y, p))
        button(views, "Enquadrar", lambda: self.scene().camera(self.scene().yaw, self.scene().pitch))
        views.addStretch()
        self.shape = combo(controls, [])
        self.shape.setAccessibleName("Forma do desenho")
        self.shape.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.shape.setIconSize(QSize(18, 18))
        self.shape_tool = None
        self.shape_choices = {}
        self.shape.currentIndexChanged.connect(self.settings)
        poly = row(controls)
        self.side_label = label(poly, "LADOS")
        self.sides = QSpinBox()
        self.sides.setRange(3, 128)
        self.sides.setValue(6)
        self.sides.setAccessibleName("Lados do polígono")
        self.sides.valueChanged.connect(self.settings)
        poly.addWidget(self.sides)
        self.space = combo(controls, ["Plano", "Snap na face"])
        self.space.setToolTip(
            "Plano mantém a direção do primeiro clique. Com Snap na face, as canetas "
            "seguem a malha. Inicie pincel, laço e formas sobre a peça para projetar o desenho."
        )
        self.distance = QSpinBox()
        self.distance.setRange(-5000, 5000)
        self.distance.setSuffix(" mm")
        self.distance.setToolTip(
            "Distância do plano ao centro do modelo, na direção da câmera inicial"
        )
        plane = row(controls)
        self.distance_label = label(plane, "DISTÂNCIA")
        plane.addWidget(self.distance)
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
        self.magnet = QCheckBox("Snap em nós existentes")
        self.magnet.setToolTip(
            "Aproximar o cursor de um nó visível para encaixar o ponto."
        )
        self.magnet.toggled.connect(self.settings)
        controls.addWidget(self.magnet)
        controls.addWidget(self.blank)
        controls.addWidget(self.reverse)
        self.reverse.setToolTip(
            "Usar todas as faces fora do desenho, inclusive no verso"
        )
        self.reverse.toggled.connect(lambda value: setattr(self.v, "invert", value))
        self.space.currentIndexChanged.connect(self.settings)
        self.distance.valueChanged.connect(self.settings)
        self.contours.currentIndexChanged.connect(self.settings)
        self.step = label(middle, "", "step")
        self.step.setAlignment(Qt.AlignCenter)
        middle.addWidget(self.v, 1)
        self.result = PreviewView()
        self.result.tool = 8
        self.result.setAcceptDrops(False)
        self.result.hide()
        middle.addWidget(self.result, 1)
        self.platebar = QWidget()
        bar = QHBoxLayout(self.platebar)
        bar.setContentsMargins(0, 0, 0, 0)
        self.gallery = combo(bar, [])
        self.gallery.setAccessibleName("Montagem e mesas por filamento")
        self.gallery.currentIndexChanged.connect(self.display_plate)
        self.plate_export = button(bar, "Exportar mesas (.zip)", self.save_plates)
        self.plate_export.setIcon(tool_icon("plates"))
        self.platebar.hide()
        middle.addWidget(self.platebar)
        actions = row(middle)
        self.hint = label(actions, "", "hint")
        actions.setStretch(0, 1)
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
        region = button(p, "Cortar região pintada", self.start_region_cut)
        region.setIcon(tool_icon("separate"))
        region.setToolTip("Mantenha a vista e clique na região que deseja separar.")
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
        self.smooth = QCheckBox("Refinar bordas")
        self.smooth.setToolTip(
            "Subdivide a malha perto da borda desenhada. Ctrl+Z também desfaz a subdivisão."
        )
        self.smooth.setChecked(True)
        self.smooth.toggled.connect(self.settings)
        controls.addWidget(self.smooth)
        self.preferences = QSettings("RV", "PaintCut3D")
        self.quality = QComboBox()
        self.quality.setAccessibleName("Definição das bordas")
        self.quality.setToolTip(
            "Meta de refinamento em milímetros. Valores menores aumentam o detalhe e o processamento. "
            "O limite de faces pode reduzir a precisão."
        )
        for name, mm in (("Rápida", .25), ("Normal", .10), ("Fina", .05), ("Muito fina", .02)):
            self.quality.addItem(f"{name} · {mm:.2f} mm".replace(".", ","), mm)
        saved = self.preferences.value("paint/detail", .10, type=float)
        index = self.quality.findData(saved)
        self.quality.setCurrentIndex(index if index >= 0 else 1)
        self.quality.currentIndexChanged.connect(self.change_quality)
        controls.addWidget(self.quality)
        self.quality_hint = label(controls, "", "hint")
        self.through = QCheckBox("Atravessar o modelo")
        controls.addWidget(self.through)
        self.through.toggled.connect(self.settings)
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
        c.setSpacing(5)
        self.auto_cut = button(c, "Separar cores visíveis", self.auto_split, "primary")
        self.auto_cut.setIcon(tool_icon("separate"))
        self.auto_cut.setToolTip("Projeta as cores da vista através da peça. Confira o verso na prévia.")
        label(c, "1   ESCOLHA O CORTE")
        # Keep one shared mode index for the toolbar, keyboard and test drivers.
        self.kind = QComboBox(self.cutpanel)
        self.kind.hide()
        self.op.setAccessibleName("Operação de máscara")
        self.kind.setAccessibleName("Tipo de corte")
        self.cut_modes = {}
        options = [
            ("cut_band", "Faixa entre duas linhas", "Separe a faixa do restante"),
            ("cut_contour", "Contorno fechado ou anel", "Extraia uma forma ou anel"),
            ("cut_ends", "Duas extremidades", "Separe as pontas e o meio"),
            ("cut_color", "Região por cor", "Clique na cor do modelo"),
        ]
        self.kind.addItems([title for _, title, _ in options])
        for i in (3, 1, 0, 2):
            key, title, explanation = options[i]
            b = button(c, title + "\n" + explanation, lambda i=i: self.set_cut_mode(i))
            b.setCheckable(True)
            b.setIcon(tool_icon(key, "#F5F3FC", 24))
            b.setIconSize(QSize(24, 24))
            b.setStyleSheet("QPushButton { text-align:left; padding:4px 8px; }")
            b.setAccessibleName(title)
            b.setAccessibleDescription(explanation)
            b.setToolTip(explanation)
            self.cut_modes[i] = b
        self.kind.setCurrentIndex(1)
        self.kind.currentIndexChanged.connect(lambda _: self.mode(True))
        self.cut_heading = label(c, "2   DESENHE NO MODELO")
        self.cut_tools = {}
        for group in ((1, 2, 3), (4, 5)):
            line = row(c)
            for i in group:
                b = button(line, TOOLS[i], lambda i=i: self.choose(i))
                b.setCheckable(True)
                b.setIcon(self.tools[i].icon())
                b.setIconSize(QSize(16, 16))
                b.setStyleSheet("QPushButton { padding:4px 2px; }")
                b.setAccessibleName(TOOLS[i] + " para corte")
                self.cut_tools[i] = b
        self.instructions = label(c, "", "hint")
        self.npaths = label(c, "", "step")
        cr = row(c)
        self.cut_back = button(cr, "Voltar um ponto", self.v.undo_point)
        self.cut_clear = button(cr, "Limpar", self.v.clear)
        self.depth = CutDepth()
        self.depth.setDecimals(2)
        self.depth.setRange(0, 10000)
        self.depth.setSingleStep(0.1)
        self.depth.setSpecialValueText("Atravessar a peça")
        self.depth.setToolTip(
            "Medida a partir do ponto mais frontal da região por cor "
            "ou do modelo nos cortes desenhados. Zero atravessa a peça."
        )
        self.depth.setSuffix(" mm")
        self.depth.setAccessibleName(
            "Profundidade em milímetros. Zero atravessa a peça."
        )
        label(c, "3   PROFUNDIDADE")
        c.addWidget(self.depth)
        self.depth.valueChanged.connect(self.depth_changed)
        self.run = button(c, "Pré-visualizar corte", self.slice, "primary")
        label(
            c,
            "Zero atravessa a peça. Na prévia, confira os sólidos e exporte os STL em ZIP.",
            "hint",
        )
        self.results_panel = QWidget()
        r.addWidget(self.results_panel)
        self.results_panel.hide()
        summary = QVBoxLayout(self.results_panel)
        summary.setContentsMargins(0, 0, 0, 0)
        self.plate_title = label(summary, "MESAS DO PROJETO")
        self.plate_buttons = QVBoxLayout()
        summary.addLayout(self.plate_buttons)
        button(summary, "Editar cores das peças", self.edit_parts)
        button(summary, "Voltar ao modelo original", lambda: self.gallery.setCurrentIndex(0))
        label(summary, "As grades mostram a distribuição por filamento. Confira a área útil da impressora no fatiador.", "hint")
        summary.addStretch()
        r.setStretch(1, 1)
        self.status = label(outer, "", "hint")
        self.v.notice.connect(self.note)
        self.v.changed.connect(self.cutstatus)
        self.v.clicked.connect(self.fill)
        self.v.selected.connect(self.mark)
        self.diameter.valueChanged.connect(lambda n: setattr(self.v, "brush_mm", n))
        self.editor_keys = []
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
            self.editor_keys.append(QShortcut(QKeySequence(key), self, activated=fn))
        self.load(demo(), "Vaso de demonstração")

    def load(self, m, name):
        if not m.native:
            legacy = m.layers
            base = copy(m)
            base.layers = []
            docs = extract_all(base)
            m.layers = []
            slots = base.slots()
            for slot in np.unique(slots).tolist():
                ids = np.flatnonzero(slots == slot).astype("i")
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
        self.depth.setValue(0)
        self.i = len(m.layers) - 1
        self.active = self.layer.slot
        if len(m.layers) == 1 and self.layer.origin and len(m.colors) > 1:
            # Ensure the first stroke on an unpainted STL is easy to see.
            rgb = np.array([QColor(c).getRgb()[:3] for c in m.colors])
            distances = ((rgb - rgb[self.active]) ** 2).sum(axis=1)
            self.active = int(distances.argmax())
        self.op.setCurrentIndex(0)
        with QSignalBlocker(self.blank):
            self.blank.setChecked(False)
        self.v.isolated = None
        self.undo = []
        self.redo = []
        self.dirty = False
        self.filename.setText(name[:23] + ("…" if len(name) > 23 else ""))
        self.filename.setToolTip(name)
        self.v.load(m, redraw=False)
        self.mode(False, force=True)
        self.tabs.setCurrentIndex(0)
        self.refresh()
        if m.warning:
            QMessageBox.warning(self, "Importação parcial", m.warning)

    def note(self, text):
        self.tip.setText(text)

    def change_quality(self, *_):
        self.preferences.setValue("paint/detail", self.quality.currentData())
        self.settings()
        self.v.update()

    def settings(self, *_):
        v = self.v
        pen = v.tool in (1, 2)
        paint = v.cut < 0
        drawing = paint and 0 <= v.tool <= 5
        locked = bool(v.nodes or v.pending)
        shape = v.tool in SHAPE_OPTIONS
        if shape and self.shape_tool != v.tool:
            with QSignalBlocker(self.shape):
                self.shape.clear()
                for text, key in SHAPE_OPTIONS[v.tool]:
                    self.shape.addItem(shape_icon(key), text, key)
                self.shape.setCurrentIndex(self.shape_choices.get(v.tool, 0))
                self.shape_tool = v.tool
        if shape:
            self.shape_choices[v.tool] = self.shape.currentIndex()
        v.shape_mode = self.shape.currentData() if shape else ""
        v.sides = self.sides.value()
        self.shape.setVisible(shape)
        self.shape.setEnabled(not locked)
        self.side_label.setVisible(v.shape_mode == "polygon")
        self.sides.setVisible(v.shape_mode == "polygon")
        self.sides.setEnabled(not locked)
        self.space.setEnabled(not locked)
        self.space.setVisible(drawing)
        v.snap = drawing and self.space.currentIndex() == 1
        can_snap_nodes = v.tool in (0, 1, 2, 3, 4, 5, 8)
        self.magnet.setVisible(can_snap_nodes)
        v.magnet = can_snap_nodes and self.magnet.isChecked()
        v.blank = self.blank.isChecked()
        v.multiple = self.contours.currentIndex() if drawing and v.tool else 0
        plane = drawing and not v.snap
        v.offset = self.distance.value() if plane else 0
        self.distance.setEnabled(not locked)
        self.distance.setVisible(plane)
        self.distance_label.setVisible(plane)
        self.contours.setEnabled(not locked)
        self.contours.setVisible(drawing and v.tool != 0)
        refine = drawing and not v.anchored and (native_masks.surface is not None or len(self.m.f) < 2000000)
        self.smooth.setVisible(refine)
        self.smooth.setEnabled(not locked)
        v.detail_mm = self.quality.currentData()
        self.quality.setVisible(refine and self.smooth.isChecked())
        self.quality.setEnabled(not locked)
        self.quality_hint.setVisible(drawing)
        if v.anchored:
            quality_text = "Snap 3D · segue as arestas da malha"
        elif not refine:
            quality_text = "Malha grande · refinamento indisponível sem Rust"
        elif not self.smooth.isChecked():
            quality_text = "Sem refinamento · usa as faces existentes"
        elif native_masks.surface is None:
            quality_text = "Bordas · subdivisão local e ajuste ao contorno"
        else:
            quality_text = "Bordas · recorte vetorial com Rust"
        self.quality_hint.setText(quality_text)
        self.through.setVisible(plane)
        v.through = plane and self.through.isChecked()
        v.adaptive = refine and self.smooth.isChecked()
        self.reverse.setVisible(drawing)
        self.reverse.setEnabled(drawing)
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
                "Desenhe um contorno" if v.cut == 1 and not v.paths else
                "Desenhe o primeiro limite"
                if not v.paths
                else "Desenhe o segundo limite"
            )
            if len(v.paths) == 2:
                text = "Prévia disponível"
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
                {
                    1: "Clique nos pontos. Enter conclui cada traço.",
                    2: "Clique e arraste para curvar. Enter conclui cada traço.",
                    3: "Arraste à mão livre e solte para concluir.",
                    4: "Arraste para desenhar. Shift cria um círculo.",
                    5: "Arraste para desenhar. Shift cria um quadrado.",
                }.get(v.tool, "Escolha uma ferramenta de desenho.")
            )
        elif v.multi == 1:
            self.hint.setText(
                "Faça duas linhas abertas. Enter conclui cada linha. A faixa recebe a cor."
            )
        elif v.cut < 0 and v.multi == 2:
            self.hint.setText(
                "Feche dois contornos. Com Snap, dê uma volta na peça em cada limite."
                if v.anchored
                else "Desenhe uma forma dentro da outra. A faixa recebe a cor."
            )
        elif v.anchored:
            self.hint.setText(
                "Clique na superfície. Gire com o botão direito. Feche no início ou com Enter. Ctrl cria um nó sobreposto."
            )
        elif shape:
            self.hint.setText(
                {
                    "ellipse_center": "Arraste do centro até o canto da caixa da elipse.",
                    "circle_radius": "Arraste do centro até a borda do círculo.",
                    "circle_diameter": "Arraste de uma borda do círculo até a oposta.",
                    "rect_center": "Arraste do centro até um canto do retângulo.",
                    "square": "Arraste de um canto ao canto oposto do quadrado.",
                    "rounded_rect": "Arraste na diagonal para criar um retângulo arredondado.",
                    "capsule": "Arraste na diagonal para definir a caixa do rasgo.",
                    "polygon": "Escolha o número de lados. Arraste do centro até um vértice.",
                }.get(v.shape_mode, HELP[v.tool])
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
        if v.cut == 3:
            self.step.setText(
                "Corte por cor  /  "
                + ("Prévia disponível" if v.paths else "Clique em uma região")
            )
            self.hint.setText(
                "Clique em uma cor. Gire com o botão direito para conferir a profundidade."
            )
        self.blank.setVisible(v.cut < 0 and v.tool != 8)
        self.point_back.setVisible(v.tool in (1, 2) or bool(v.pending))
        # Reserve the action row before pressing the mouse. A height change
        # during a drag changes the projection scale and displaces the result.
        self.escape.setVisible(v.tool <= 5 or bool(v.nodes or v.pending))
        if self.blank.isChecked() and v.cut < 0 and not v.review:
            self.apply_btn.setText("Concluir ↵")
        self.apply_btn.setAccessibleName(self.apply_btn.text().replace("↵", "").strip())
        self.sketch.setVisible(paint or (v.cut != 3 and can_snap_nodes))
        self.sketch.reflow()

    def drawing(self):
        return bool(self.v.nodes or self.v.pending or self.v.paths)

    def choose(self, i, force=False):
        if not force and i in self.cut_tools:
            self.cut_tools[i].setChecked(i == self.v.tool)
        if not force and not self.tools[i].isEnabled():
            return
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
        self.sketch.set_tool(TOOLS[i], self.tools[i].icon())
        self.contours.model().item(1).setEnabled(i not in (4, 5))
        if i in (4, 5) and self.contours.currentIndex() == 1:
            self.contours.setCurrentIndex(0)
        self.hint.setText(HELP[i])
        for j, b in enumerate(self.tools):
            b.setChecked(i == j)
        for j, b in self.cut_tools.items():
            b.setChecked(i == j)
            b.setVisible(self.v.cut != 3 and (j <= 3 or self.v.cut != 0))
        self.spin.setVisible(i == 6)
        self.diameter.setVisible(i == 0)
        self.spin.setSuffix("°" if i == 6 else " px")
        self.settings()
        self.show_curves()
        self.v.update()

    def start_region_cut(self):
        with QSignalBlocker(self.kind):
            self.kind.setCurrentIndex(3)
        self.mode(True)
        if self.v.cut == 3:
            self.note("Clique na região pintada e ajuste a profundidade do corte.")

    def set_cut_mode(self, index):
        self.cut_modes[index].setChecked(self.v.cut == index)
        self.kind.setCurrentIndex(index)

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
        self.gallery.setCurrentIndex(0)
        self.note(
            "Direito gira · Roda aproxima · Botão central desloca · Limpar redefine o plano."
            if cut
            else "Direito gira   •   Roda aproxima   •   Botão central desloca"
        )
        self.paint.setChecked(not cut)
        self.cut.setChecked(cut)
        self.paintpanel.setVisible(not cut)
        self.cutpanel.setVisible(cut)
        self.v.cut = self.kind.currentIndex() if cut else -1
        self.depth.setValue(0)
        for index, option in self.cut_modes.items():
            option.setChecked(index == self.v.cut)
        self.cut_heading.setText(
            "2   SELECIONE NO MODELO" if self.v.cut == 3 else "2   DESENHE NO MODELO"
        )
        self.v.clear()
        self.instructions.setText(
            [
                "Trace duas linhas de fora a fora. Comece e termine fora da peça.",
                "Faça um contorno fechado. Para um anel, desenhe outro dentro dele.",
                "Cubra cada extremidade com uma forma fechada. A parte que sobrar será o meio.",
                "Clique em uma região da mesma cor. Gire para conferir. Limpar redefine a projeção.",
            ][self.kind.currentIndex()]
        )
        for j, b in enumerate(self.tools):
            if cut and 1 <= j <= 5:
                b.setToolTip(TOOLS[j] + " · Traçar limite de corte")
            else:
                b.setToolTip(TOOLS[j] + " · " + HELP[j])
            b.setAccessibleDescription(b.toolTip())
            b.setEnabled(
                j == 8
                if self.v.cut == 3
                else not cut or (1 <= j <= 5 and (self.v.cut != 0 or j <= 3))
            )
        self.choose(1 if cut and self.v.cut != 3 else 8, force=True)
        self.cutstatus()
        self.update_gallery()

    def cutstatus(self):
        if not self.result.isHidden():
            return
        self.settings()
        self.auto_cut.setEnabled(not self.drawing())
        self.gallery.setEnabled(not self.drawing())
        n = len(self.v.paths)
        mode = self.v.cut
        ready = mode >= 0 and not self.v.nodes and n >= (1 if mode in (1, 3) else 2)
        if self.v.nodes and self.v.tool in (1, 2):
            missing = (2 if mode == 0 else 3) - len(self.v.nodes)
        else:
            missing = 0
        if mode == 3:
            text = "Região selecionada" if n else "Selecione uma região"
        elif missing > 0:
            text = "Adicione mais um ponto" if missing == 1 else "Adicione mais dois pontos"
        elif self.v.nodes:
            text = (
                "Enter conclui o traço"
                if self.v.tool in (1, 2)
                else "Solte para concluir"
            )
        elif n == 1 and mode == 1:
            text = "1 contorno pronto · segundo opcional"
        else:
            text = f"{n} de 2 limites" if mode != 1 or n else "Desenhe um contorno"
        if ready and mode != 1:
            text = "Prévia disponível"
        elif mode in (0, 2) and not self.v.nodes:
            text = "Desenhe o segundo limite" if n else "Desenhe o primeiro limite"
        self.npaths.setText(text)
        self.cut_back.setVisible(mode != 3)
        self.cut_back.setEnabled(self.drawing())
        self.cut_clear.setEnabled(self.drawing())
        self.run.setAccessibleDescription(text)
        self.run.setEnabled(ready)

    def slice(self):
        if not self.run.isEnabled():
            return
        frame = np.column_stack((self.v.cut_basis, self.m.center))
        try:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                parts = split(
                    self.m,
                    self.v.paths,
                    frame,
                    self.v.cut,
                    self.depth.value() or None,
                    self.v.cut_front if self.v.cut == 3 else None,
                )
            finally:
                QApplication.restoreOverrideCursor()
            counts = np.bincount(self.m.slots(), minlength=len(self.m.colors))
            order = list(map(int, np.argsort(-counts)))
            first = self.v.cut_slot if self.v.cut_slot is not None else self.active
            order.remove(first)
            order.insert(0, first)
            self.preview_parts(parts, {name: order[i % len(order)] for i, name in enumerate(parts)})
        except (ValueError, RuntimeError, OSError) as error:
            self.note(str(error))
            self.npaths.setText(str(error))

    def depth_changed(self, value):
        self.v.cut_depth = value
        self.v.update()

    def auto_split(self):
        try:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                parts, slots = separate_colors(self.m, self.v.basis())
            finally:
                QApplication.restoreOverrideCursor()
            self.preview_parts(parts, slots)
        except (ValueError, RuntimeError, OSError) as error:
            self.note(str(error))
            self.npaths.setText(str(error))

    def preview_parts(self, parts, slots):
        if self.preview is not None:
            return
        if not parts:
            self.note("Nenhuma peça para visualizar.")
            return
        preview = CutPreview(self, parts, slots)
        self.preview = preview
        for shortcut in self.editor_keys:
            shortcut.setEnabled(False)
        self.header.setEnabled(False)
        self.workspace.addWidget(preview)
        self.workspace.setCurrentWidget(preview)
        preview.view.setFocus()
        self.note("Clique em uma peça para destacá-la. Esc volta sem aplicar.")

    def leave_preview(self):
        preview = self.preview
        if preview is None:
            return
        self.preview = None
        self.workspace.setCurrentWidget(self.editor)
        self.workspace.removeWidget(preview)
        preview.view.w.Finalize()
        preview.deleteLater()
        self.header.setEnabled(True)
        for shortcut in self.editor_keys:
            shortcut.setEnabled(True)
        self.scene().setFocus()
        self.note("De volta ao projeto.")

    def commit_preview(self):
        preview = self.preview
        try:
            result = plates.pieces(preview.parts, preview.slots)
        except (ValueError, RuntimeError, OSError) as error:
            self.note(str(error))
            return
        self.leave_preview()
        self.install_parts(result)

    def export_preview(self):
        path = QFileDialog.getSaveFileName(
            self, "Salvar peças", "RV-Corte.zip", "ZIP (*.zip)"
        )[0]
        if path:
            try:
                write_parts(self.preview.parts, path)
                self.note(f"{len(self.preview.parts)} peças exportadas. Prévia mantida.")
            except (ValueError, RuntimeError, OSError) as error:
                self.note(str(error))

    def scene(self):
        return self.v if self.result.isHidden() else self.result

    def apply_parts(self, parts, slots):
        self.install_parts(plates.pieces(parts, slots))

    def install_parts(self, result):
        self.checkpoint()
        self.m.parts = result
        self.v.clear()
        self.refresh()
        self.gallery.setCurrentIndex(2)
        self.result.setFocus()
        self.note(f"{len(result)} peças em {len(plates.groups(self.m))} mesas · Ctrl+S salva no projeto.")

    def update_gallery(self):
        with QSignalBlocker(self.gallery):
            self.gallery.clear()
            self.gallery.addItem("Modelo original · cortar", "source")
            if self.m.parts:
                self.gallery.addItem(tool_icon("assembly"), "Montagem", "assembly")
                self.gallery.addItem(tool_icon("plates"), "Todas as mesas", "all")
                for i, (slot, group) in enumerate(plates.groups(self.m).items(), 1):
                    text = f"Mesa {i} · F{slot+1:02}  {self.m.colors[slot]} · {len(group)} {"peça" if len(group)==1 else "peças"}"
                    self.gallery.addItem(text, slot)
        while self.plate_buttons.count():
            old = self.plate_buttons.takeAt(0).widget()
            old.hide()
            old.deleteLater()
        self.plate_buttons_list = []
        self.plate_title.setText(f"{len(self.m.parts)} PEÇAS   /   {len(plates.groups(self.m))} MESAS")
        for i in range(1, self.gallery.count()):
            title = self.gallery.itemText(i)
            key = self.gallery.itemData(i)
            entries = plates.groups(self.m).get(key, [])
            if entries:
                title += "\n" + ", ".join(p.name.replace("_", " ") for p in entries)[:32]
            b = button(self.plate_buttons, title, lambda i=i: self.gallery.setCurrentIndex(i))
            b.setCheckable(True)
            b.setStyleSheet("QPushButton {text-align:left; padding:7px;}")
            b.setIcon(tool_icon("assembly" if i == 1 else "plates",
                                self.m.colors[key] if entries else "#D7C2FF"))
            self.plate_buttons_list.append(b)
        self.platebar.setVisible(bool(self.m.parts) and self.v.cut >= 0)
        self.display_plate()

    def display_plate(self, *_):
        key = self.gallery.currentData()
        show = key not in (None, "source") and self.v.cut >= 0
        if not show and not self.result.isHidden():
            plates.grid(self.result, [])
            self.result.m = self.result.picker = self.result.poly = self.result.img = None
            self.result.mapper.RemoveAllInputs()
        self.v.setVisible(not show)
        self.result.setVisible(show)
        self.cutpanel.setVisible(not show and self.v.cut >= 0)
        self.cutpanel.setEnabled(not show)
        self.results_panel.setVisible(show)
        self.export_btn.setText("Exportar mesas" if show else "Exportar 3MF")
        self.sidebar.setVisible(not show)
        for i, b in enumerate(self.plate_buttons_list, 1):
            b.setChecked(i == self.gallery.currentIndex())
        if not show:
            self.settings()
            return
        model, beds = plates.layout(self.m, key)
        plates.grid(self.result, beds)
        self.result.load(model, redraw=False)
        self.result.yaw, self.result.pitch = (.08, .86) if beds else (.62, .48)
        if beds:
            self.result.mag = min(1.32, self.result.width() / max(1, self.result.height()))
        self.result.recolor()
        self.step.setText(self.gallery.currentText())
        self.step.show()
        self.hint.setText("Direito gira · Roda aproxima · Botão central desloca")
        for b in (self.apply_btn, self.escape, self.point_back):
            b.hide()

    def edit_parts(self):
        self.preview_parts({p.name: p.solid() for p in self.m.parts},
                           {p.name: p.slot for p in self.m.parts})

    def save_plates(self):
        path = QFileDialog.getSaveFileName(self, "Salvar mesas", "Mesas.zip", "ZIP (*.zip)")[0]
        if path:
            try:
                plates.export_plates(self.m, path)
                self.note("Mesas em 3MF e peças alinhadas em STL exportadas.")
            except (ValueError, RuntimeError, OSError) as error:
                self.note(str(error))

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
            self.m.parts,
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
            for part in state[-2]:
                if id(part) not in seen:
                    total += part.p.nbytes + part.f.nbytes
                    seen.add(id(part))
            if id(m) not in seen:
                total += m.p.nbytes + m.f.nbytes + m.base.nbytes
                seen.add(id(m))
            if total > 240 * 1024**2 and i:
                self.undo = self.undo[-i:]
                break
        self.redo = []
        self.dirty = True

    def restore(self, src, dst):
        if self.drawing():
            return self.note("Conclua ou limpe os contornos antes de restaurar.")
        if src:
            self.v.end_review()
            dst.append(self.snapshot())
            prev = self.m
            layers, colors, self.i, groups, folders, self.active, parts, self.m = src.pop()
            self.m.parts = parts
            self.m.folders = folders
            self.m.layers, self.m.colors, self.m.groups = layers, colors, groups
            if self.m is not prev:
                self.v.load(self.m, False, redraw=False)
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
        v.guide_key = None
        v.snap_key = None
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
        self.update_gallery()
        self.tree.set_data(self.m.layers, self.m.folders, self.m.colors, self.i)
        self.detail()
        self.v.recolor()
        self.ub.setEnabled(bool(self.undo or self.drawing()))
        self.rb.setEnabled(bool(self.redo))
        self.status.setText(
            f"{len(self.m.f):,} faces   •   "
            + " × ".join(f"{x:.2f}" for x in np.ptp(self.m.p, axis=0))
            + f" mm    •    Máscaras em {native_masks.backend()}    •    RV PaintCut 3D  0.10"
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
        if self.v.cut >= 0:
            return self.note("Volte a Pintura para editar geometrias.")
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
        if self.v.cut == 3:
            try:
                paths, front = region_paths(self.m, face, self.v.basis())
            except (ValueError, RuntimeError) as error:
                self.npaths.setText(str(error) + (" Seleção anterior mantida." if self.v.paths else ""))
                return self.note(str(error))
            self.v.paths, self.v.cut_front = paths, front
            self.v.cut_basis = self.v.plane = self.v.basis()
            self.v.cut_slot = int(self.m.slots()[face])
            if self.depth.value() == 0 and np.ptp(self.m.slots()) == 0:
                # A full projection of a single-colour piece leaves no remainder.
                span = np.ptp((self.m.p - self.m.center) @ self.v.basis()[:, 2])
                self.depth.setValue(max(.01, round(float(span) * .5, 2)))
                self.note("Modelo de uma cor. Sugerida metade da profundidade. Ajuste antes da prévia.")
            self.v.changed.emit()
            self.v.update()
            return
        i = self.at_face(face)
        if i is not None:
            self.select(i)
        else:
            self.slot(int(self.m.slots()[face]))

    def at_face(self, face, drop=False):
        for i in reversed(range(len(self.m.layers))):
            l = self.m.layers[i]
            if l.visible and (l.filled or drop or not l.origin) and l.contains(face):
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
        self.v.load(out, False, self.v.prepared_picker, False)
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
        if not len(ids) and not self.blank.isChecked():
            return self.note("Nenhuma face atingida.")
        out = self.v.prepared or self.m
        fallback = self.v.used_fallback
        op = (
            operation
            if operation is not None
            else (1 if subtract else self.op.currentIndex())
        )
        mask = np.zeros(len(out.f), bool)
        mask[ids] = True
        if not len(ids) and (op or not direct.drawn_path(self.v)):
            return self.note("Nenhuma face atingida.")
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
            self.v.load(out, False, self.v.prepared_picker, False)
        if not op:
            self.i = len(out.layers)
            title = (
                self.shape.currentText()
                if self.v.tool in (4, 5)
                else TOOLS[self.v.tool]
            )
            out.layers.append(
                Layer(
                    (name or title) + f" {self.i + 1}",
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
            f"{self.layer.name} · {int(mask.sum())} faces · "
            + ("Recorte vetorial indisponível. Usei subdivisão local."
               if fallback else "Selecione a geometria para editar os nós.")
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
            self.note("Projeto salvo com as camadas e os cortes aplicados.")

    def export(self):
        if not self.result.isHidden():
            return self.save_plates()
        path = QFileDialog.getSaveFileName(
            self, "Exportar pintura", "Pintura.3mf", "3MF (*.3mf)"
        )[0]
        if path:
            write3mf(self.m, path)
            self.note("3MF exportado. Confira os filamentos no fatiador.")

    def closeEvent(self, event):
        if (self.dirty or self.drawing() or self.preview is not None) and not self.ask(
            "Fechar e descartar alterações e contornos provisórios?"
        ):
            event.ignore()
        else:
            if self.preview is not None:
                self.leave_preview()
            self.result.w.Finalize()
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
