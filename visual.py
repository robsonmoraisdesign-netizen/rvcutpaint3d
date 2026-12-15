"""Componentes visuais do RV PaintCut."""

from pathlib import Path
from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QIcon, QPixmap, QPainter, QColor
from PySide6.QtWidgets import QPushButton, QSplashScreen
from PySide6.QtSvg import QSvgRenderer
from icons import icon

ASSETS = Path(__file__).resolve().parent / "assets"
STYLE = """
QWidget {color:#F5F3FC;background:#1D1B2B;font:13px "Segoe UI", "Inter", sans-serif;}
QMainWindow,QWidget#center {background:#151321;}
QLabel {background:transparent;}
QLabel#hint {color:#C5C0D8;font-size:12px;}
QLabel#section {color:#BEB5DC;font-size:11px;letter-spacing:1.3px;font-weight:600;padding:4px 0;}
QLabel#step {color:#D9C9FF;font-size:13px;font-weight:600;padding:6px 8px;background:#302749;border-radius:6px;}
QPushButton,QSpinBox,QComboBox {background:#2B283F;border:1px solid #423D58;border-radius:7px;padding:7px 9px;min-height:17px;}
QPushButton:hover,QComboBox:hover {background:#393354;border:1px solid #7461A8;}
QPushButton:pressed {background:#493784;}
QPushButton:checked {background:#41316C;color:#FFFFFF;border:1px solid #AA83FF;font-weight:600;}
QPushButton#tool {text-align:left;padding:7px 10px;}
QPushButton#primary {background:#7035E8;color:white;font-weight:600;border:1px solid #9066F0;padding:8px 12px;}
QPushButton#primary:hover {background:#8147F8;}
QPushButton:disabled,QPushButton#primary:disabled,QComboBox:disabled,QSpinBox:disabled {background:#211F30;color:#918BA7;border:1px solid #322F42;}
QPushButton#primary:focus,QPushButton:focus,QComboBox:focus,QSpinBox:focus,QListWidget:focus,QCheckBox:focus {border:1px solid #D3BAFF;}
QListWidget {background:#171523;border:1px solid #38334C;border-radius:7px;outline:none;padding:2px;}
QListWidget::item {padding:6px;border-radius:4px;}
QListWidget::item:selected {background:#423464;color:#FFFFFF;}
QCheckBox {padding:3px 0;spacing:6px;}
QCheckBox:disabled {color:#9C97AD;}
QScrollArea {border:0;}
QScrollBar:vertical {background:#191727;width:8px;}
QScrollBar::handle:vertical {background:#847BA1;border-radius:4px;min-height:30px;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;}
QTabWidget::pane {border:0;}
QTabBar::tab {color:#C1BCD5;padding:8px 11px;border-bottom:2px solid #343045;}
QTabBar::tab:selected {color:#FFFFFF;border-bottom:2px solid #AE8AFF;font-weight:600;}
QToolTip {color:white;background:#37314B;border:1px solid #736798;padding:5px;}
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
    p.drawText(386, 164, "0.4")
    p.end()
    return QSplashScreen(pix)


BUTTONS = {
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
