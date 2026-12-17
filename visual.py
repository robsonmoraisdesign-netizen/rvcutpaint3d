"""Componentes visuais do RV PaintCut."""

from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QPushButton, QSplashScreen

from icons import icon

ASSETS = Path(__file__).resolve().parent / "assets"
STYLE = """
QWidget {color:#F5F3FC;background:#1D1B2B;font:13px "Segoe UI", "Inter", sans-serif;
    selection-color:#FFFFFF;selection-background-color:#58428B;}
QMainWindow,QWidget#center {background:#151321;}
QLabel {background:transparent;}
QLabel#hint {color:#C5C0D8;font-size:12px;}
QLabel#section {color:#C6BDE4;font-size:11px;letter-spacing:1px;font-weight:600;padding:3px 0;}
QLabel#step {color:#E1D4FF;font-size:13px;font-weight:600;padding:5px 8px;background:#302749;border-radius:6px;}
QPushButton,QAbstractSpinBox,QComboBox,QLineEdit {
    background:#2B283F;border:1px solid #514A68;border-radius:6px;padding:5px 8px;min-height:18px;
}
QComboBox QAbstractItemView,QMenu {background:#29253C;border:1px solid #64567E;padding:3px;}
QMenu::item {padding:5px 20px 5px 9px;border-radius:4px;}
QMenu::item:selected {background:#514176;color:white;}
QMenu::separator {height:1px;background:#514A68;margin:4px;}
QMenu::item:disabled {color:#A19CB7;}
QPushButton:hover,QComboBox:hover,QAbstractSpinBox:hover,QLineEdit:hover {background:#393354;border-color:#8C79C3;}
QPushButton:checked {background:#443371;color:#FFFFFF;border-color:#B494FF;font-weight:600;}
QPushButton:pressed {background:#493784;}
QPushButton#tool,QPushButton#outlinerButton {
    text-align:center;padding:0;border:2px solid transparent;border-radius:7px;
}
QPushButton#tool {background:#242136;min-width:36px;max-width:36px;min-height:36px;max-height:36px;}
QPushButton#outlinerButton {min-width:28px;max-width:28px;min-height:28px;max-height:28px;}
QPushButton#tool:hover,QPushButton#outlinerButton:hover {background:#393354;border-color:#8C79C3;}
QPushButton#tool:checked,QPushButton#outlinerButton:checked {background:#513487;border-color:#B494FF;}
QPushButton#tool:pressed,QPushButton#outlinerButton:pressed {background:#624396;}
QPushButton#primary {background:#7035E8;color:white;font-weight:600;border:1px solid #996BFF;padding:6px 10px;}
QPushButton#primary:hover {background:#7941EC;}
QPushButton#primary:pressed {background:#5828BE;}
QPushButton:disabled,QPushButton#primary:disabled,QPushButton#tool:disabled,QPushButton#outlinerButton:disabled,
QComboBox:disabled,QAbstractSpinBox:disabled,QLineEdit:disabled {
    background:#211F30;color:#A19BB7;border-color:#322F42;
}
QTreeWidget,QListWidget {
    background:#171523;alternate-background-color:#201D30;border:1px solid #49425F;
    border-radius:6px;outline:none;padding:2px;
}
QTreeWidget {padding:3px;}
QHeaderView::section {background:#26223A;color:#D6CCE9;padding:4px 6px;border:0;border-bottom:1px solid #514A68;}
QTreeWidget::item,QListWidget::item {padding:3px;border:1px solid transparent;border-radius:4px;}
QTreeWidget::item:hover,QListWidget::item:hover {background:#302A45;}
QTreeWidget::item:selected,QListWidget::item:selected {background:#49366F;color:white;}
QTreeWidget::item:focus,QListWidget::item:focus {border-color:#BFA0FF;}
QCheckBox {padding:2px 0;spacing:6px;border:1px solid transparent;border-radius:4px;}
QTreeWidget::indicator:unchecked,QListWidget::indicator:unchecked,QCheckBox::indicator:unchecked {
    background:#1B192A;border:1px solid #A19BB7;border-radius:3px;
}
QTreeWidget::indicator:unchecked:hover,QListWidget::indicator:unchecked:hover,QCheckBox::indicator:unchecked:hover {
    background:#302749;border-color:#E5D5FF;
}
QAbstractSpinBox {qproperty-buttonSymbols: PlusMinus;}
QAbstractSpinBox::up-button,QAbstractSpinBox::down-button {width:19px; height:13px;}
QCheckBox:disabled {color:#9C97AD;}
QPushButton#primary:focus,QPushButton#tool:focus,QPushButton#outlinerButton:focus,
QPushButton:focus,QComboBox:focus,QAbstractSpinBox:focus,QLineEdit:focus,
QListWidget:focus,QTreeWidget:focus,QCheckBox:focus {border-color:#E5D5FF;}
QScrollArea {border:0;}
QScrollBar:vertical {background:#191727;width:9px;}
QScrollBar:horizontal {background:#191727;height:9px;}
QScrollBar::handle {background:#847BA1;border-radius:4px;}
QScrollBar::handle:hover {background:#AC97DA;}
QScrollBar::handle:vertical {min-height:30px;}
QScrollBar::handle:horizontal {min-width:30px;}
QScrollBar::add-line,QScrollBar::sub-line {height:0;width:0;}
QScrollBar::add-page,QScrollBar::sub-page {background:transparent;}
QTabWidget::pane {border:0;}
QTabBar::tab {color:#C7C2DD;padding:6px 8px;border-bottom:2px solid #3A3550;}
QTabBar::tab:hover {background:#2B283F;}
QTabBar::tab:selected {color:#FFFFFF;border-bottom:2px solid #AE8AFF;font-weight:600;}
QTabBar::tab:focus {background:#443371;border-bottom-color:#E5D5FF;}
QToolTip {color:white;background:#37314B;border:1px solid #8C79C3;padding:5px;}
"""


def render_svg(name, width, height):
    pix = QPixmap(width, height)
    pix.fill(Qt.transparent)
    painter = QPainter(pix)
    svg = QSvgRenderer(str(ASSETS / name))
    svg.render(painter)
    painter.end()
    return pix


def app_icon():
    out = QIcon()
    for size in (16, 20, 24, 32, 40, 48, 64, 96, 128, 256):
        out.addPixmap(render_svg("mini.svg" if size <= 32 else "icon.svg", size, size))
    return out


def splash():
    pix = QPixmap(500, 210)
    pix.fill(QColor("#151321"))
    p = QPainter(pix)
    p.drawPixmap(64, 48, render_svg("logo.svg", 372, 71))
    p.setPen(QColor("#BEB5DC"))
    p.drawText(74, 164, "Iniciando o editor 3D…")
    p.drawText(386, 164, "0.10")
    p.end()
    return QSplashScreen(pix)


BUTTONS = {
    "Pré-visualizar corte": ("eye", "Conferir volumes antes de exportar"),
    "Abrir": ("open", "Abrir modelo ou projeto  ·  Ctrl+O"),
    "Salvar projeto": ("save", "Salvar geometria, camadas e grupos em .rvp  ·  Ctrl+S"),
    "Exportar 3MF": ("export", "Exportar as cores visíveis para o fatiador"),
    "Desfazer": ("undo", "Desfazer  ·  Ctrl+Z"),
    "Refazer": ("redo", "Refazer  ·  Ctrl+Y"),
    "Ajuda": ("help", "Abrir guia rápido e atalhos  ·  F1"),
    "Frente": ("front", "Vista frontal"),
    "Topo": ("top", "Vista superior"),
    "Lado": ("side", "Vista lateral"),
    "3D": ("iso", "Vista oblíqua"),
    "Enquadrar": ("fit", "Centralizar sem mudar a orientação"),
    "Pintura": ("paint", "Pintar as faces do modelo"),
    "Corte": ("cut", "Separar o sólido em peças"),
    "Concluir": ("check", "Concluir traçado  ·  Enter"),
    "Voltar um ponto": ("back", "Remover o último ponto ou contorno  ·  Backspace"),
    "Cancelar": ("cancel", "Cancelar o traçado  ·  Esc"),
    "Nova": ("plus", "Criar uma camada de pintura"),
    "Editar cor": ("palette", "Mudar este filamento em todas as camadas"),
    "Filamento": ("plus", "Adicionar um filamento"),
    "↑": ("up", "Subir camada"),
    "↓": ("down", "Descer camada"),
    "Nome": ("rename", "Renomear camada"),
    "Excluir": ("trash", "Excluir camada"),
    "Remover": ("trash", "Remover a marcação selecionada"),
    "Mover para…": ("move", "Transferir a marcação para outra camada"),
    "Inverter máscara da camada": (
        "invert",
        "Inverter todas as faces desta camada, inclusive o verso",
    ),
    "Refinar malha ×4": ("refine", "Dividir cada triângulo em quatro"),
    "Salvar grupo": ("group", "Guardar uma cópia da máscara desta camada"),
    "Aplicar": ("check", "Aplicar o grupo à camada ativa"),
    "Excluir grupo": ("trash", "Excluir o grupo selecionado"),
    "Exportar peças (.zip)": (
        "export",
        "Cortar o modelo e salvar arquivos STL alinhados",
    ),
    "Voltar": ("back", "Remover um ponto ou contorno"),
    "Limpar": ("cancel", "Descartar os contornos de corte"),
}


def button(layout, text, callback, style=""):
    b = QPushButton(text)
    b.setObjectName(style)
    if style == "tool" and text:
        b.setAccessibleName(text)
        b.setToolTip(text)
    if text in BUTTONS:
        key, tip = BUTTONS[text]
        b.setIcon(icon(key, "#FFFFFF" if style == "primary" else "#D6C7FF", 18))
        b.setIconSize(QSize(18, 18))
        b.setToolTip(tip)
        b.setAccessibleName(tip)
        if text in ("↑", "↓", "Desfazer", "Refazer", "Excluir grupo"):
            b.setText("")
    b.setCursor(Qt.PointingHandCursor)
    b.clicked.connect(lambda _: callback())
    layout.addWidget(b)
    return b
