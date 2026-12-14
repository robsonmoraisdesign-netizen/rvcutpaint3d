"""RV CutPaint 3D. Execute com Python 3.12."""

import sys, traceback, math
from pathlib import Path
import numpy as np
import manifold3d as md
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QShortcut, QKeySequence, QIcon, QPixmap
from PySide6.QtWidgets import (
    QMainWindow,
    QApplication,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QListWidget,
    QListWidgetItem,
    QFileDialog,
    QComboBox,
    QCheckBox,
    QSpinBox,
    QColorDialog,
    QInputDialog,
    QMessageBox,
    QGridLayout,
    QScrollArea,
)
from core import Model, Layer, Mark, split
from formats import read, write3mf, write_parts
from viewport import View

TOOLS = [
    "Pincel",
    "Caneta",
    "Bézier",
    "Laço livre",
    "Elipse",
    "Retângulo",
    "Preencher",
    "Interior",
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
]
STYLE = """
QWidget {background:#191e28;color:#ebeff6;font:10pt 'Segoe UI';}
QLabel {background:transparent;}
QLabel#title {font-size:16pt;font-weight:700;color:#68e6c6}
QLabel#section {font-size:9pt;font-weight:600;color:#a1b1c7;padding-top:8px;}
QLabel#hint {color:#b6c7da;font-size:9pt;}
QPushButton,QSpinBox,QComboBox {background:#282f3c;border:1px solid #3b4453;padding:7px;border-radius:6px;}
QPushButton:hover {background:#354150}
QPushButton:checked {background:#19413d;color:#74f7d5;border-color:#328572;}
QPushButton:disabled {color:#637080;}
QPushButton#primary {background:#68e6c6;color:#0e2d28;font-weight:bold;}
QListWidget {background:#141922;border:1px solid #323d4d;border-radius:6px;outline:none;}
QListWidget::item {padding:6px;}
QListWidget::item:selected {background:#264a4b;color:#bbfff0}
QScrollArea {border:0}
QToolTip {color:white;background:#263142}
"""


def button(layout, text, callback, style=""):
    b = QPushButton(text)
    b.clicked.connect(lambda _: callback())
    b.setObjectName(style)
    layout.addWidget(b)
    return b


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
    m.base[(z > 13) & (z < 30)] = 1
    m.base[(z > 30) & (z < 36)] = 4
    return m


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("RV CutPaint 3D   •   0.2")
        self.resize(1310, 845)
        self.busy = False
        self.dirty = False
        self.undo = []
        self.redo = []
        center = QWidget()
        self.setCentralWidget(center)
        outer = QVBoxLayout(center)
        outer.setContentsMargins(14, 10, 14, 8)
        top = row(outer)
        label(top, "RV CutPaint 3D", "title")
        self.filename = label(top, "Vaso de demonstração", "hint")
        top.addStretch()
        self.ub = button(top, "Desfazer", self.back)
        self.rb = button(top, "Refazer", lambda: self.restore(self.redo, self.undo))
        button(top, "Abrir", self.open)
        button(top, "Salvar projeto", self.save)
        button(top, "Exportar 3MF", self.export, "primary")
        main = row(outer)
        left = QWidget()
        left.setFixedWidth(160)
        main.addWidget(left)
        l = QVBoxLayout(left)
        l.setContentsMargins(0, 2, 9, 2)
        label(l, "FERRAMENTAS")
        self.tools = []
        for i, t in enumerate(TOOLS):
            b = button(l, t, lambda i=i: self.choose(i))
            b.setCheckable(True)
            self.tools.append(b)
        self.spin = QSpinBox()
        self.spin.setRange(1, 180)
        self.spin.setValue(30)
        l.addWidget(self.spin)
        self.hint = label(l, "", "hint")
        l.addStretch()
        self.apply_btn = button(l, "Pintar  ↵", lambda: self.v.finish(), "primary")
        button(l, "Voltar um ponto", lambda: self.v.undo_point())
        button(l, "Cancelar  Esc", lambda: self.v.cancel())
        middle = QVBoxLayout()
        main.addLayout(middle, 1)
        views = row(middle)
        views.addStretch()
        self.v = View()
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
        controls.addWidget(self.reverse)
        self.reverse.setToolTip(
            "Usar todas as faces fora do desenho, inclusive no verso"
        )
        self.reverse.toggled.connect(lambda value: setattr(self.v, "invert", value))
        self.space.currentIndexChanged.connect(self.settings)
        self.distance.valueChanged.connect(self.settings)
        self.contours.currentIndexChanged.connect(self.settings)
        middle.addWidget(self.options)
        middle.addWidget(self.v, 1)
        self.tip = label(
            middle,
            "Direito gira   •   Roda aproxima   •   Botão central desloca",
            "hint",
        )
        self.tip.setAlignment(Qt.AlignCenter)
        right = QScrollArea()
        right.setFixedWidth(299)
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
        label(p, "FILAMENTOS")
        self.palette = QGridLayout()
        p.addLayout(self.palette)
        cr = row(p)
        button(cr, "Editar cor", self.tint)
        button(cr, "+ Filamento", lambda: self.tint(True))
        lr = row(p)
        label(lr, "CAMADAS")
        button(lr, "+ Nova", self.add)
        self.layers = QListWidget()
        self.layers.setMinimumHeight(82)
        self.layers.setMaximumHeight(165)
        p.addWidget(self.layers)
        self.layers.currentRowChanged.connect(self.select)
        self.layers.itemChanged.connect(self.visibility)
        lr = row(p)
        for t, fn in [
            ("↑", lambda: self.shift(1)),
            ("↓", lambda: self.shift(-1)),
            ("Nome", self.rename),
            ("Excluir", self.delete),
        ]:
            button(lr, t, fn)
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
        self.count = label(p, "MARCAÇÕES")
        self.marks = QListWidget()
        self.marks.setMinimumHeight(70)
        self.marks.setMaximumHeight(150)
        p.addWidget(self.marks)
        mr = row(p)
        button(mr, "Mover para…", self.transfer)
        button(mr, "Remover", lambda: self.transfer(True))
        label(p, "GRUPOS DE FACES")
        self.groups = combo(p, [])
        g = row(p)
        button(g, "Salvar", self.save_group)
        button(g, "Aplicar", self.apply_group)
        button(g, "Excluir", self.delete_group)
        button(p, "Inverter máscara da camada", self.flip_layer)
        button(p, "Refinar malha ×4", self.refine)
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
        self.kind.currentIndexChanged.connect(lambda _: self.mode(True))
        self.instructions = label(c, "", "hint")
        self.npaths = label(c, "")
        cr = row(c)
        button(cr, "Voltar", self.v.undo_point)
        button(cr, "Limpar", self.v.clear)
        self.run = button(c, "Cortar e salvar STL", self.slice, "primary")
        label(
            c,
            "O corte atravessa todo o sólido. As peças saem alinhadas em um ZIP. A pintura permanece no projeto.",
            "hint",
        )
        r.addStretch()
        self.status = label(outer, "", "hint")
        self.v.notice.connect(self.note)
        self.v.changed.connect(self.cutstatus)
        self.v.clicked.connect(self.fill)
        self.v.selected.connect(self.mark)
        self.spin.valueChanged.connect(lambda n: setattr(self.v, "brush", n))
        for key, fn in [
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
        self.m = m
        self.i = len(m.layers) - 1
        self.undo = []
        self.redo = []
        self.dirty = False
        self.filename.setText(name[:44])
        self.v.load(m)
        self.mode(False)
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
        v.snap = pen and self.space.currentIndex() == 1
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
            not v.snap and 1 <= v.tool <= 5 and len(self.m.f) < 2000000
        )
        self.through.setEnabled(not v.snap and v.tool <= 5)
        self.reverse.setEnabled(v.tool <= 5)
        self.apply_btn.setEnabled(v.tool in (1, 2))
        if v.cut >= 0:
            self.apply_btn.setText("Concluir ↵")
        elif v.multi and not v.pending:
            self.apply_btn.setText("Próximo ↵")
        else:
            self.apply_btn.setText("Pintar ↵")
        if v.cut < 0 and v.multi == 1:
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

    def choose(self, i):
        if self.v.tool != i and self.v.cut < 0:
            self.v.pending = []
        self.v.reset()
        self.v.tool = i
        self.hint.setText(HELP[i])
        for j, b in enumerate(self.tools):
            b.setChecked(i == j)
        self.spin.setVisible(i in (0, 6))
        self.spin.setSuffix("°" if i == 6 else " px")
        self.settings()
        self.v.update()

    def mode(self, cut):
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
        self.choose(1 if cut else 0)

    def cutstatus(self):
        self.settings()
        n = len(self.v.paths)
        self.npaths.setText(f"{n} de 2 contornos")
        self.run.setEnabled(n >= (1 if self.v.cut == 1 else 2))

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
            [Layer(l.name, l.slot, l.visible, l.marks.copy()) for l in self.m.layers],
            self.m.colors.copy(),
            self.i,
            self.m.groups.copy(),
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
            dst.append(self.snapshot())
            prev = self.m
            layers, colors, self.i, groups, self.m = src.pop()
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

    def refresh(self):
        self.busy = True
        self.layers.clear()
        for l in reversed(self.m.layers):
            item = QListWidgetItem(f"{l.name}   ·   {len(l.marks)}")
            icon = QPixmap(14, 14)
            icon.fill(QColor(self.m.colors[l.slot]))
            item.setIcon(QIcon(icon))
            item.setCheckState(Qt.Checked if l.visible else Qt.Unchecked)
            self.layers.addItem(item)
        self.layers.setCurrentRow(len(self.m.layers) - 1 - self.i)
        self.busy = False
        self.detail()
        self.v.recolor()
        self.ub.setEnabled(bool(self.undo))
        self.rb.setEnabled(bool(self.redo))
        self.status.setText(
            f"{len(self.m.f):,} faces   •   "
            + " × ".join(f"{x:.2f}" for x in np.ptp(self.m.p, axis=0))
            + " mm    •    RV CutPaint 3D  0.2"
        )

    def detail(self):
        self.v.feedback = QColor(self.m.colors[self.layer.slot])
        name = self.groups.currentText()
        self.groups.clear()
        self.groups.addItems(list(self.m.groups))
        if name in self.m.groups:
            self.groups.setCurrentText(name)
        while self.palette.count():
            widget = self.palette.takeAt(0).widget()
            widget.hide()
            widget.deleteLater()
        for i, color in enumerate(self.m.colors):
            b = QPushButton(str(i + 1))
            b.setFixedSize(36, 36)
            border = "2px solid white" if self.layer.slot == i else "1px solid #475569"
            fg = "#141b26" if QColor(color).lightness() > 140 else "white"
            b.setStyleSheet(
                f"background:{color};border:{border};border-radius:18px;color:{fg};padding:0;"
            )
            b.clicked.connect(lambda _, j=i: self.slot(j))
            self.palette.addWidget(b, i // 6, i % 6)
        self.marks.clear()
        for j, m in enumerate(self.layer.marks):
            self.marks.addItem(
                f"{'+−±'[m.op]}  {m.name} {j + 1}   ·   {len(m.ids)} faces"
            )
        self.count.setText(
            f"MARCAÇÕES  ·  {self.layer.mask(len(self.m.f)).sum()} faces"
        )

    def select(self, row):
        if self.busy or row < 0:
            return
        self.i = len(self.m.layers) - row - 1
        self.detail()

    def visibility(self, item):
        if self.busy:
            return
        self.checkpoint()
        self.m.layers[-self.layers.row(item) - 1].visible = (
            item.checkState() == Qt.Checked
        )
        self.v.recolor()
        self.ub.setEnabled(True)
        self.rb.setEnabled(False)

    def slot(self, i):
        self.checkpoint()
        self.layer.slot = i
        self.refresh()

    def tint(self, new=False):
        if new and len(self.m.colors) >= 15:
            return self.note("Limite de 15 filamentos.")
        c = QColorDialog.getColor(
            QColor(self.m.colors[self.layer.slot]), self, "Cor do filamento"
        )
        if c.isValid():
            self.checkpoint()
            if new:
                self.layer.slot = len(self.m.colors)
                self.m.colors.append(c.name())
            else:
                self.m.colors[self.layer.slot] = c.name()
            self.refresh()

    def add(self):
        self.checkpoint()
        n = len(self.m.layers)
        self.m.layers.append(
            Layer(f"Camada {n + 1}", (self.layer.slot + 1) % len(self.m.colors))
        )
        self.i = n
        self.refresh()

    def shift(self, d):
        j = self.i + d
        if 0 <= j < len(self.m.layers):
            self.checkpoint()
            self.m.layers[self.i], self.m.layers[j] = self.m.layers[j], self.layer
            self.i = j
            self.refresh()

    def rename(self):
        name, ok = QInputDialog.getText(self, "Camada", "Nome", text=self.layer.name)
        if ok and name.strip():
            self.checkpoint()
            self.layer.name = name.strip()
            self.refresh()

    def delete(self):
        if len(self.m.layers) > 1:
            self.checkpoint()
            self.m.layers.pop(self.i)
            self.i = max(0, self.i - 1)
            self.refresh()
        else:
            self.note("Crie outra camada antes de excluir esta.")

    def transfer(self, remove=False):
        j = self.marks.currentRow()
        if j < 0:
            return self.note("Selecione uma marcação na lista.")
        if not remove:
            opts = {
                f"{i + 1} • {l.name}": l
                for i, l in enumerate(self.m.layers)
                if i != self.i
            }
            if not opts:
                return self.note("Crie uma camada de destino.")
            key, ok = QInputDialog.getItem(
                self, "Mover", "Camada de destino", list(opts), 0, False
            )
            if not ok:
                return
        self.checkpoint()
        m = self.layer.marks.pop(j)
        if not remove:
            opts[key].marks.append(m)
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
        self.checkpoint()
        self.layer.marks.append(
            Mark("Inversão", 2, np.arange(len(self.m.f), dtype="i"))
        )
        self.refresh()

    def mark(self, ids, subtract=False, name=None):
        if not len(ids):
            return self.note("Nenhuma face atingida. Aproxime ou refine a malha.")
        self.checkpoint()
        if self.v.prepared is not None:
            self.m = self.v.prepared
            self.v.load(self.m, False)
        self.layer.visible = True
        self.layer.marks.append(
            Mark(
                name or TOOLS[self.v.tool],
                1 if subtract else self.op.currentIndex(),
                ids,
            )
        )
        self.refresh()
        n = np.count_nonzero(self.m.slots()[ids] == self.layer.slot)
        self.note(
            f"{len(ids)} faces atingidas   •   {self.layer.name}"
            if n or subtract or self.op.currentIndex() != 0
            else "Outra camada cobre a pintura. Mova esta camada para cima."
        )

    def fill(self, seed):
        loop = self.v.tool == 7
        barrier = self.layer.mask(len(self.m.f)) if loop else None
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
            self.m.refine()
            self.undo = []
            self.redo = []
            self.dirty = True
            self.v.load(self.m, False)
            self.refresh()

    def ask(self, text):
        return QMessageBox.question(self, "RV CutPaint 3D", text) == QMessageBox.Yes

    def open(self):
        path = QFileDialog.getOpenFileName(
            self,
            "Abrir modelo ou projeto",
            "",
            "Modelo ou projeto (*.stl *.obj *.3mf *.rvp)",
        )[0]
        if path and (not self.dirty or self.ask("Descartar alterações não salvas?")):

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
            self, "Salvar projeto", "Projeto.rvp", "RV CutPaint (*.rvp)"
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
        if self.dirty and not self.ask("Fechar sem salvar as alterações?"):
            event.ignore()
        else:
            self.v.w.Finalize()
            event.accept()


def run():
    app = QApplication(sys.argv)
    app.setStyleSheet(STYLE)

    def report(kind, error, tb):
        traceback.print_exception(kind, error, tb)
        QMessageBox.warning(
            None,
            "RV CutPaint 3D",
            str(error) or "Não foi possível concluir a operação.",
        )

    sys.excepthook = report
    window = Window()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    run()
