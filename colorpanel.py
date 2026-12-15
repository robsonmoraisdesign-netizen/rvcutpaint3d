"""Seletor de filamentos e inspeção das faces do modelo."""

from functools import lru_cache

from PySide6.QtCore import Qt, QSize, Signal, QSignalBlocker
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from icons import icon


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


class ColorPanel(QWidget):
    """As cores usam índices a partir de zero. O painel nunca altera a malha."""

    picked = Signal(int)
    vectorize = Signal()
    isolate = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._colors = []
        self._counts = []
        self._active = -1
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(5)
        self.list = QListWidget()
        self.list.setAccessibleName("Cor do próximo traço e número de faces")
        self.list.setAccessibleDescription("Use as setas para escolher uma cor.")
        self.list.setUniformItemSizes(True)
        self.list.setIconSize(QSize(24, 24))
        self.list.setMinimumHeight(120)
        self.list.setMaximumHeight(188)
        self.list.setStyleSheet(
            "QListWidget::item { padding: 3px 5px; }"
            "QListWidget::item:selected { background: #7035E8; color: white; }"
            "QListWidget:focus { border: 1px solid #CDB8FF; }"
        )
        self.list.currentRowChanged.connect(self._pick)
        layout.addWidget(self.list)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.isolate_box = QCheckBox("Destacar cor")
        self.isolate_box.setToolTip(
            "Atenuar outras cores na vista 3D, sem alterar o modelo."
        )
        self.isolate_box.toggled.connect(self.isolate.emit)
        row.addWidget(self.isolate_box)
        row.addStretch()
        self.show_all_btn = QPushButton(icon("show_all", "#CDB8FF", 18), "Mostrar tudo")
        self.show_all_btn.setToolTip("Voltar a mostrar todas as cores na vista 3D.")
        self.show_all_btn.clicked.connect(self._show_all)
        row.addWidget(self.show_all_btn)
        self.vector_btn = QPushButton(icon("vectorize", "#FFFFFF", 18), "Vetorizar cor")
        self.vector_btn.setObjectName("primary")
        self.vector_btn.clicked.connect(lambda: self.vectorize.emit())
        layout.addWidget(self.vector_btn)
        for control in (self.isolate_box, self.show_all_btn, self.vector_btn):
            control.setCursor(Qt.PointingHandCursor)
            control.setAccessibleName(control.text())
        self.set_colors([], [], -1)

    def set_colors(self, colors, counts, active):
        """Atualiza as contagens sem transformar uma atualização em clique."""
        self._colors = [QColor(c).name().upper() for c in colors]
        self._counts = [
            int(counts[i]) if i < len(counts) else 0 for i in range(len(colors))
        ]
        self._active = active if 0 <= active < len(colors) else -1
        with QSignalBlocker(self.list):
            while self.list.count() > len(colors):
                self.list.takeItem(self.list.count() - 1)
            for i, code in enumerate(self._colors):
                item = self.list.item(i) or QListWidgetItem(self.list)
                count = self._counts[i]
                amount = f"{count:,}".replace(",", ".")
                faces = f"{amount} {'face' if count == 1 else 'faces'}"
                item.setText(f"{i + 1:02}   {code}   ·   {faces}")
                item.setIcon(_swatch(code, i == self._active))
                info = f"Filamento {i + 1}, {code}, {faces}"
                item.setData(Qt.AccessibleTextRole, info)
                item.setToolTip(f"{info}. Usar no próximo traço.")
            if self.list.currentRow() != self._active:
                self.list.setCurrentRow(self._active)
        self._update_actions()

    def _pick(self, index):
        if index < 0 or index == self._active:
            return
        if self._active >= 0:
            previous = self.list.item(self._active)
            previous.setIcon(_swatch(self._colors[self._active], False))
        self._active = index
        self.list.item(index).setIcon(_swatch(self._colors[index], True))
        self._update_actions()
        self.picked.emit(index)

    def _update_actions(self):
        used = self._active >= 0 and self._counts[self._active] > 0
        if not used:
            self.isolate_box.setChecked(False)
        self.isolate_box.setEnabled(used)
        self.vector_btn.setEnabled(used)
        self.vector_btn.setToolTip(
            "Criar contornos a partir das faces desta cor."
            if used
            else "Escolha uma cor com pelo menos uma face para vetorizar."
        )

    def clear_isolation(self):
        """Sincroniza a caixa quando a vista já saiu do modo isolado."""
        with QSignalBlocker(self.isolate_box):
            self.isolate_box.setChecked(False)

    def _show_all(self):
        self.clear_isolation()
        self.isolate.emit(False)
