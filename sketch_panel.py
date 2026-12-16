"""Painel de desenho sobre a vista, sem criar outra janela nativa."""

from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from icons import icon


class SketchPanel(QFrame):
    def __init__(self, view):
        super().__init__(view)
        self.setObjectName("sketch")
        self.setAccessibleName("Opções da ferramenta")
        self.setAttribute(Qt.WA_NoMousePropagation)
        self.setStyleSheet("""
            QFrame#sketch {
                background:#1D1B2B; border:1px solid #78659B; border-radius:9px;
            }
            QLabel#sketchTitle {
                color:#F3EAFF; font-weight:600; padding-left:5px;
            }
            QPushButton#fold {
                background:#32294B; border:1px solid #69558C; padding:0;
            }
            QPushButton#fold:hover {background:#473568;}
            QPushButton#fold:focus {border:2px solid #E5D5FF;}
        """)
        self._drag = None
        self._pinned = True
        outer = QVBoxLayout(self)
        outer.setContentsMargins(8, 6, 8, 6)
        outer.setSpacing(5)
        top = QHBoxLayout()
        top.setSpacing(4)
        outer.addLayout(top)
        self.symbol = QLabel()
        self.symbol.setAttribute(Qt.WA_TransparentForMouseEvents)
        top.addWidget(self.symbol)
        self.title = QLabel()
        self.title.setObjectName("sketchTitle")
        self.title.setCursor(Qt.OpenHandCursor)
        self.title.setToolTip(
            "Arraste para mover. Clique duas vezes para recolher ou expandir."
        )
        self.title.installEventFilter(self)
        top.addWidget(self.title, 1)
        self.fold = QPushButton()
        self.fold.setObjectName("fold")
        self.fold.setFixedSize(28, 26)
        self.fold.setCheckable(True)
        self.fold.setCursor(Qt.PointingHandCursor)
        self.fold.toggled.connect(self._fold)
        top.addWidget(self.fold)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setMinimumHeight(0)
        self.body = QWidget()
        self.controls = QVBoxLayout(self.body)
        self.controls.setContentsMargins(1, 1, 1, 2)
        self.controls.setSpacing(4)
        self.controls.setAlignment(Qt.AlignTop)
        self.scroll.setWidget(self.body)
        outer.addWidget(self.scroll)
        view.installEventFilter(self)
        self._fold(False)

    def set_tool(self, name, symbol):
        self.title.setText(name)
        self.symbol.setPixmap(symbol.pixmap(20, 20))
        self.setAccessibleName("Opções de " + name)

    def _fold(self, collapsed):
        self.scroll.setVisible(not collapsed)
        self.fold.setIcon(icon("down" if collapsed else "up", "#E5D5FF", 16))
        text = "Expandir opções" if collapsed else "Recolher opções"
        self.fold.setToolTip(text)
        self.fold.setAccessibleName(text)
        self.reflow()

    def reflow(self):
        """Mantém o cabeçalho alcançável quando a vista ou a ferramenta muda."""
        view = self.parentWidget()
        collapsed = self.fold.isChecked()
        self.controls.activate()
        content = 0 if collapsed else self.body.sizeHint().height() + 5
        width = 178 if collapsed else 264
        self.setFixedSize(
            min(width, view.width() - 16), min(40 + content, view.height() - 16)
        )
        self._place(self.pos())

    def _place(self, pos):
        edge = (
            self.parentWidget().rect().bottomRight()
            - self.rect().bottomRight()
            - QPoint(8, 8)
        )
        x = edge.x() if self._pinned else min(edge.x(), max(8, pos.x()))
        y = 8 if self._pinned else min(edge.y(), max(8, pos.y()))
        self.move(x, y)

    def eventFilter(self, obj, event):
        kind = event.type()
        if obj is self.parentWidget() and kind == QEvent.Resize:
            self.reflow()
        if obj is self.title:
            if kind == QEvent.MouseButtonDblClick and event.button() == Qt.LeftButton:
                self.fold.click()
                return True
            if kind == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
                self._drag = event.globalPosition().toPoint() - self.pos()
                self.title.setCursor(Qt.ClosedHandCursor)
                return True
            if kind == QEvent.MouseMove and self._drag is not None:
                self._pinned = False
                self._place(event.globalPosition().toPoint() - self._drag)
                return True
            if kind == QEvent.MouseButtonRelease:
                self._drag = None
                self.title.setCursor(Qt.OpenHandCursor)
                return True
        return super().eventFilter(obj, event)
