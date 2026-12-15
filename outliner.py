"""Árvore de geometrias. As alterações são aplicadas pelo editor via sinais."""

from html import escape

from PySide6.QtCore import QMimeData, QSignalBlocker, QSize, Qt, Signal
from PySide6.QtGui import QDrag, QPainter, QPen, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QMenu,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from colorpanel import _swatch
from icons import icon

_COLOR = "application/x-rv-color"
_ITEM = "application/x-rv-geometry"


def _key(item):
    """Uma pasta tem chave de texto e uma geometria tem índice inteiro."""
    return item.data(0, Qt.UserRole) if item is not None else None


class _Tree(QTreeWidget):
    def __init__(self, panel):
        super().__init__(panel)
        self.panel = panel
        self.target = None
        self.setAccessibleName("Pastas e geometrias")
        self.setAccessibleDescription(
            "Espaço alterna a visibilidade. Arraste uma geometria para outra pasta "
            "ou solte uma cor sobre uma geometria ou pasta."
        )
        self.setColumnCount(2)
        self.setHeaderHidden(True)
        self.header().setStretchLastSection(False)
        self.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.header().setSectionResizeMode(1, QHeaderView.Fixed)
        self.setColumnWidth(1, 54)
        self.setIndentation(15)
        self.setIconSize(QSize(18, 18))
        self.setUniformRowHeights(True)
        self.setMinimumHeight(115)
        self.setDragDropMode(QAbstractItemView.DragDrop)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(False)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)

    def startDrag(self, actions):
        index = _key(self.currentItem())
        if not isinstance(index, int):
            return
        mime = QMimeData()
        mime.setData(_ITEM, str(index).encode("ascii"))
        drag = QDrag(self)
        drag.setMimeData(mime)
        drag.setPixmap(self.viewport().grab(self.visualItemRect(self.currentItem())))
        drag.exec(Qt.MoveAction)
        drag.deleteLater()

    def _payload(self, event):
        mime = event.mimeData()
        if mime.hasFormat(_COLOR):
            kind, limit = Qt.CopyAction, self.panel.color_count
            raw = bytes(mime.data(_COLOR))
        elif event.source() is self and mime.hasFormat(_ITEM):
            kind, limit = Qt.MoveAction, len(self.panel.items)
            raw = bytes(mime.data(_ITEM))
        else:
            return None
        if not (kind & event.possibleActions()) or not (0 < len(raw) <= 9):
            return None
        if raw.isdigit() and int(raw) < limit:
            return kind, int(raw)
        return None

    def dragEnterEvent(self, event):
        payload = self._payload(event)
        if payload:
            event.setDropAction(payload[0])
            event.accept()
        else:
            event.ignore()

    def _destination(self, event, action):
        row = self.itemAt(event.position().toPoint())
        if action == Qt.MoveAction:
            if row is None:
                return self.panel.groups[""]
            return row.parent() or row
        return row if _key(row) != "" else None

    def dragMoveEvent(self, event):
        payload = self._payload(event)
        self.target = self._destination(event, payload[0]) if payload else None
        self.viewport().update()
        if self.target is None:
            event.ignore()
            return
        event.setDropAction(payload[0])
        event.accept()
        y = event.position().y()
        bar = self.verticalScrollBar()
        if y < 10 or y > self.viewport().height() - 10:
            bar.setValue(bar.value() + (-1 if y < 10 else 1))

    def dragLeaveEvent(self, event):
        self.target = None
        self.viewport().update()
        event.accept()

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.target is not None:
            with QPainter(self.viewport()) as painter:
                painter.setPen(QPen(Qt.white, 2))
                painter.drawRoundedRect(
                    self.visualItemRect(self.target).adjusted(1, 1, -1, -1), 4, 4
                )

    def dropEvent(self, event):
        self.target = None
        self.viewport().update()
        payload = self._payload(event)
        if not payload:
            event.ignore()
            return
        action, value = payload
        key = _key(self._destination(event, action))
        if key is None:
            event.ignore()
            return
        event.setDropAction(action)
        event.accept()
        if action == Qt.MoveAction:
            if _key(self.panel.items[value].parent()) != key:
                self.panel.move_item.emit(value, key)
        elif isinstance(key, int):
            self.panel.paint_item.emit(key, value)
        else:
            self.panel.paint_folder.emit(key, value)


class Outliner(QWidget):
    selected = Signal(int)
    move_item = Signal(int, str)
    paint_item = Signal(int, int)
    paint_folder = Signal(str, int)
    visibility = Signal(int, bool)
    create_folder = Signal(str)
    delete_folder = Signal(str)
    rename_item = Signal(int, str)
    remove_item = Signal(int)
    clear_fill = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.groups = {}
        self.items = {}
        self.color_count = 0
        self._active = None
        self._structure = None
        self._filled = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        self.tree = _Tree(self)
        layout.addWidget(self.tree)
        buttons = QHBoxLayout()
        buttons.setSpacing(4)
        layout.addLayout(buttons)

        def button(symbol, label, callback):
            btn = QPushButton(icon(symbol, "#E1D5FF", 18), "")
            btn.setObjectName("outlinerButton")
            btn.setFixedSize(32, 32)
            btn.setToolTip(label)
            btn.setAccessibleName(label)
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(callback)
            buttons.addWidget(btn)
            return btn

        self.add = button("folder_add", "Criar pasta", self._new_folder)
        self.drop_folder = button(
            "folder_remove", "Remover pasta e manter as geometrias", self._delete_folder
        )
        buttons.addStretch()
        self.move_btn = button("move", "Mover geometria para outra pasta", self._move)
        self.rename = button("rename", "Renomear geometria · F2", self._rename)
        self.clear_btn = button(
            "clear_fill",
            "Tirar cor e manter a geometria",
            lambda: self._emit(self.clear_fill),
        )
        self.remove = button(
            "trash", "Excluir geometria", lambda: self._emit(self.remove_item)
        )
        shortcut = QShortcut("F2", self.tree)
        shortcut.setContext(Qt.WidgetShortcut)
        shortcut.activated.connect(self._rename)
        self.tree.currentItemChanged.connect(self._choose)
        self.tree.itemChanged.connect(self._visibility)
        self.set_data([], [], [], -1)

    def set_data(self, layers, folders, colors, active):
        self.color_count = len(colors)
        self._filled = [layer.filled for layer in layers]
        known = set(folders)
        parents = tuple(
            layer.folder if layer.folder in known else "" for layer in layers
        )
        structure = (tuple(folders), parents)
        previous = _key(self.tree.currentItem())
        with QSignalBlocker(self.tree):
            if structure != self._structure:
                closed = {
                    name for name, item in self.groups.items() if not item.isExpanded()
                }
                self.tree.target = None
                self.tree.clear()
                self.groups.clear()
                self.items.clear()
                for name in ("", *folders):
                    group = QTreeWidgetItem(self.tree, [name or "Sem pasta"])
                    group.setData(0, Qt.UserRole, name)
                    group.setIcon(0, icon("folder", "#CDB8FF", 18))
                    group.setFlags(
                        Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsDropEnabled
                    )
                    group.setExpanded(name not in closed)
                    self.groups[name] = group
                for i in reversed(range(len(layers))):
                    item = QTreeWidgetItem(self.groups[parents[i]])
                    item.setData(0, Qt.UserRole, i)
                    item.setFlags(
                        item.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsDragEnabled
                    )
                    self.items[i] = item
                for name, group in self.groups.items():
                    group.setText(1, str(group.childCount()))
                    group.setTextAlignment(1, Qt.AlignCenter)
                    total = group.childCount()
                    unit = "geometria" if total == 1 else "geometrias"
                    group.setToolTip(
                        0, f"<qt>{escape(name or 'Sem pasta')} · {total} {unit}</qt>"
                    )
                self._structure = structure
            for i, layer in enumerate(layers):
                item = self.items[i]
                item.setText(0, layer.name)
                item.setCheckState(0, Qt.Checked if layer.visible else Qt.Unchecked)
                filled = layer.filled and 0 <= layer.slot < len(colors)
                color = colors[layer.slot] if filled else "#CDB8FF"
                item.setIcon(0, icon("geometry", "#D6C7FF", 18))
                item.setText(1, str(layer.slot + 1) if filled else "—")
                item.setIcon(
                    1,
                    _swatch(color, False) if filled else icon("clear_fill", color, 18),
                )
                state = f"Cor {layer.slot + 1} · {color}" if filled else "Sem cor"
                item.setToolTip(
                    0,
                    f"<qt>{escape(layer.name)} · {escape(state)}<br>Espaço alterna a visibilidade.</qt>",
                )
                item.setToolTip(1, state)
                item.setData(0, Qt.AccessibleTextRole, f"{layer.name}, {state}")
            current = self.items.get(active)
            if active == self._active and previous in self.groups:
                current = self.groups[previous]
            if current is not self.tree.currentItem():
                if current and current.parent():
                    current.parent().setExpanded(True)
                self.tree.setCurrentItem(current)
            self._active = active
        self._buttons()

    def _buttons(self):
        key = _key(self.tree.currentItem())
        is_item = isinstance(key, int)
        self.drop_folder.setEnabled(isinstance(key, str) and bool(key))
        self.move_btn.setEnabled(is_item and len(self.groups) > 1)
        self.rename.setEnabled(is_item)
        self.remove.setEnabled(is_item)
        self.clear_btn.setEnabled(is_item and self._filled[key])

    def _choose(self, item, old):
        self._buttons()
        index = _key(item)
        if isinstance(index, int):
            self.selected.emit(index)

    def _visibility(self, item, column):
        index = _key(item)
        if isinstance(index, int) and column == 0:
            self.visibility.emit(index, item.checkState(0) == Qt.Checked)

    def _emit(self, signal):
        key = _key(self.tree.currentItem())
        if isinstance(key, int):
            signal.emit(key)

    def _new_folder(self):
        name, ok = QInputDialog.getText(self, "Criar pasta", "Nome da pasta")
        if ok and name.strip():
            self.create_folder.emit(name.strip())

    def _delete_folder(self):
        key = _key(self.tree.currentItem())
        if isinstance(key, str) and key:
            self.delete_folder.emit(key)

    def _rename(self):
        item = self.tree.currentItem()
        key = _key(item)
        if isinstance(key, int):
            name, ok = QInputDialog.getText(
                self, "Renomear geometria", "Novo nome", text=item.text(0)
            )
            if ok and name.strip() and name.strip() != item.text(0):
                self.rename_item.emit(key, name.strip())

    def _move(self):
        item = self.tree.currentItem()
        key = _key(item)
        if not isinstance(key, int):
            return
        menu = QMenu(self)
        for name, group in self.groups.items():
            entry = menu.addAction(name.replace("&", "&&") or "Sem pasta")
            entry.setEnabled(group is not item.parent())
            entry.setData(name)
        action = menu.exec(self.move_btn.mapToGlobal(self.move_btn.rect().bottomLeft()))
        if action:
            self.move_item.emit(key, action.data())
        menu.deleteLater()
