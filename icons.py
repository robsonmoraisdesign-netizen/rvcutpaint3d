"""Ícones do RV PaintCut 3D em uma grade vetorial de 24 unidades."""

from functools import lru_cache

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer


def _line(path):
    return f'<path d="{path}"/>'


def _solid(path):
    return f'<path d="{path}" fill="COLOR" stroke="none"/>'


def _dot(x, y, r=1.6):
    return f'<circle cx="{x}" cy="{y}" r="{r}" fill="COLOR" stroke="none"/>'


def _node(x, y):
    return _solid(f"M{x - 2} {y - 2}h4v4h-4Z")


def _node_action(add):
    arc = _line("M3 18Q5 6 17 5") + _node(3, 18) + _node(17, 5)
    return arc + _line("M12 17H22" + ("M17 12V22" if add else ""))


def _folder():
    return _line("M2 18V6Q2 4 4 4H9L12 7H20Q22 7 22 9V18Q22 20 20 20H4Q2 20 2 18Z")


def _cube(face=None):
    # A orientação das três vistas é a mesma. A face destacada é a vista escolhida.
    faces = {
        "front": "M3 7L12 12V22L3 17Z",
        "top": "M3 7L12 2L21 7L12 12Z",
        "side": "M12 12L21 7V17L12 22Z",
    }
    return (_solid(faces[face]) if face else "") + _line(
        "M12 2L21 7V17L12 22L3 17V7ZM3 7L12 12L21 7M12 12V22"
    )


_ART = {
    "select": _solid("M3 2L22 11L14 13L20 20L17 22L11 15L7 22Z"),
    "folder": _folder(),
    "folder_add": _folder() + _line("M8 13.5H16M12 9.5V17.5"),
    "folder_remove": _folder() + _line("M8 13.5H16"),
    "geometry": _line("M12 2L22 16L12 22L2 16ZM12 2V22M2 16L12 12L22 16"),
    "clear_fill": _line("M2 15L14 3L22 11L12 21H8ZM8 9L16 17M12 21H22")
    + _solid("M8 9L14 3L22 11L16 17Z"),
    "brush": _line("M8 13L17.8 3.1C20 1 23 4 20.9 6.2L11 16M13 8L16 11")
    + _solid("M1.5 21C5 19 2.4 13.2 8 12.5L11.5 16C11.1 21 7.9 22.2 1.5 21Z"),
    "pen": _line("M3 21L6 9L14 6L18 10L15 18ZM3 21L9 15M14 6L17 3L21 7L18 10")
    + _dot(10.5, 13.5, 2.1),
    "bezier": _line("M3 19C3 2 21 2 21 19")
    + '<path d="M3 6.25H21" stroke-width="1.35"/>'
    + _solid("M1 17H5V21H1ZM19 17H23V21H19ZM10 4.25H14V8.25H10Z")
    + _dot(3, 6.25)
    + _dot(21, 6.25),
    "lasso": _line(
        "M6 16C3 15 2 13 2 10C2 1 22 1 22 10C22 14 17 17 11 17"
        "M11 17C11 13.8 6 13.8 6 17C6 20 11 20 11 17C11 20 13 22 17 21"
    ),
    "ellipse": '<ellipse cx="12" cy="12" rx="10" ry="7.5"/>',
    "rect": '<rect x="2.5" y="4.5" width="19" height="15" rx="1"/>',
    "fill": _line("M2 12L11 3L20 12L12.5 19.5Q11 21 9.5 19.5ZM5 2L12 9M2 12H20")
    + _solid(
        "M3 12H19L11 20ZM20 14C19 16 17.5 17.8 17.5 19.3A2.5 2.5 0 0 0 22.5 19.3C22.5 17.8 21 16 20 14Z"
    ),
    "interior": _line("M7 3H16L22 11L17 20L8 22L2 13Z")
    + _solid("M9 7H14L17.5 11L14.5 16.5L9.8 17.5L6.5 12.5Z"),
    "vectorize": _line("M3 20Q3 4 20 4")
    + _node(3, 20)
    + _node(8, 8)
    + _node(20, 4)
    + _solid("M16 9C15 11 11 14 11 17A5 5 0 0 0 21 17C21 14 17 11 16 9Z"),
    "show_all": _line("M2 14C7 6 17 6 22 14C17 22 7 22 2 14ZM5 6L3 4M12 4V2M19 6L21 4")
    + _dot(12, 14, 3.2),
    "isolate_color": _line("M3 8V3H8M16 3H21V8M21 16V21H16M8 21H3V16")
    + _dot(12, 12, 4.4),
    "node_edit": _line("M3 17Q5 4 18 4")
    + _node(3, 17)
    + _node(18, 4)
    + _solid("M10 10L22 15L17.5 16.5L21 20L19 22L15.5 18.5L14 23Z"),
    "node_add": _node_action(True),
    "node_remove": _node_action(False),
    "node_smooth": _line("M3 18C14 18 10 6 21 6")
    + _node(12, 12)
    + _dot(3, 18)
    + _dot(21, 6),
    "node_corner": _line("M3 18L12 5L21 18")
    + _node(12, 5)
    + _dot(3, 18)
    + _dot(21, 18),
    "node_break": _line("M3 19L8 8M16 8L21 19")
    + _node(8, 8)
    + _node(16, 8)
    + _dot(3, 19)
    + _dot(21, 19),
    "open": _line("M2 19V6Q2 4 4 4H9L12 7H19Q21 7 21 9M2 19L5.5 10H22L19 19Z"),
    "save": _line(
        "M3 4Q3 3 4 3H16L21 8V20Q21 21 20 21H4Q3 21 3 20ZM7 3V9H15V3M7 21V14H17V21"
    ),
    "export": _line(
        "M12 15V2M6.5 7.5L12 2L17.5 7.5M3 14V19Q3 21 5 21H19Q21 21 21 19V14"
    ),
    "undo": _line("M9 4L3 10L9 16M3 10H14Q21 10 21 17V19"),
    "redo": _line("M15 4L21 10L15 16M21 10H10Q3 10 3 17V19"),
    "paint": _line(
        "M4 4Q4 3 5 3H17Q18 3 18 4V8Q18 9 17 9H5Q4 9 4 8ZM18 6H21V12L11 14V16"
    )
    + _solid("M9 15H13V21Q13 22.5 11 22.5Q9 22.5 9 21Z"),
    "cut": '<circle cx="6" cy="6" r="3.4"/><circle cx="6" cy="18" r="3.4"/>'
    + _line("M8.7 8L21 20M8.7 16L21 4"),
    "cut_band": _line("M3 7V3H21V7M3 17V21H21V17")
    + _solid("M3 9H21V15H3Z")
    + _line("M1.5 9H22.5M1.5 15H22.5"),
    "cut_contour": '<circle cx="12" cy="12" r="9"/>'
    + '<circle cx="12" cy="12" r="4.5"/>'
    + _node(12, 3)
    + _node(21, 12)
    + _node(12, 21)
    + _node(3, 12),
    "cut_ends": _solid("M1 6H6V18H1ZM18 6H23V18H18Z")
    + _line("M9 6H15V18H9Z"),
    "cut_color": _line("M3 9V3H9M15 3H21V9M21 15V21H15M9 21H3V15")
    + _solid("M12 4C10 8 6.5 11 6.5 14A5.5 5.5 0 0 0 17.5 14C17.5 11 14 8 12 4Z"),
    "plates": _line("M5 9L2 16H22L19 9M2 16V20H22V16")
    + _solid("M7 13V4H11V13ZM13 13V7H17V13Z"),
    "separate": _line(
        "M2 12L6 10L10 12V19L6 21L2 19ZM14 12L18 10L22 12V19L18 21L14 19Z"
        "M9 5H2L5 2M2 5L5 8M15 5H22L19 2M22 5L19 8"
    ) + _solid("M2 12L6 14V21L2 19ZM14 12L18 14V21L14 19Z"),
    "assembly": _line("M3 7L12 2L21 7V17L12 22L3 17ZM3 7L12 12L21 7M12 12V22"
                      "M7.5 4.5L16.5 9.5V19.5")
    + _solid("M3 7L7.5 4.5L16.5 9.5L12 12Z"),
    "front": _cube("front"),
    "top": _cube("top"),
    "side": _cube("side"),
    "iso": _cube(),
    "fit": _line("M3 9V3H9M15 3H21V9M21 15V21H15M9 21H3V15M8 8H16V16H8Z"),
    "check": _line("M3 12L9.5 18.5L21 5.5"),
    "cancel": _line("M5 5L19 19M19 5L5 19"),
    "back": _line("M3 12L10 5M3 12L10 19M3 12H21"),
    "plus": _line("M12 3V21M3 12H21"),
    "trash": _line(
        "M3 6H21M9 6V3H15V6M5 6L6 20Q6 21 7 21H17Q18 21 18 20L19 6M10 10V17M14 10V17"
    ),
    "up": _line("M5 11L12 4L19 11M12 4V20"),
    "down": _line("M5 13L12 20L19 13M12 20V4"),
    "rename": _line(
        "M3 21L4 16L17 3Q18 2 19 3L21 5Q22 6 21 7L8 20ZM14 6L18 10M13 21H21"
    ),
    "move": _line("M3 7L12 2L21 7L12 12ZM3 12L12 17L21 12M3 17L12 22L21 17"),
    "refine": _line("M12 2L22 20H2ZM7 11H17L12 20ZM12 2V11"),
    "eye": _line("M2 12C7 2.5 17 2.5 22 12C17 21.5 7 21.5 2 12Z")
    + '<circle cx="12" cy="12" r="3"/>',
    "invert": '<circle cx="12" cy="12" r="9.5"/>'
    + _solid("M12 2.5A9.5 9.5 0 0 0 12 21.5Z"),
    "group": _line("M3 3H16V8M3 3V16H8M8 8H21V21H8Z") + _solid("M11 11H18V18H11Z"),
    "palette": _line(
        "M12 2C6.5 2 2 6.5 2 12C2 17.5 6.5 22 12 22C17 22 10 15 16 15H18C25 15 22 2 12 2Z"
    )
    + _dot(6.5, 12)
    + _dot(10, 7)
    + _dot(16, 8),
    "help": '<circle cx="12" cy="12" r="9.5"/>'
    + _line("M9 9C9 5 16 5 15 9.5C14.5 11.5 12 11 12 14")
    + _dot(12, 17.3, 1.2),
}


_ART["cut_ring"] = _ART["cut_contour"]


@lru_cache(maxsize=192)
def _render(name, color, size):
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" '
        f'viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.9" '
        f'stroke-linecap="round" stroke-linejoin="round">'
        + _ART[name].replace("COLOR", color)
        + "</svg>"
    )
    renderer = QSvgRenderer(QByteArray(svg.encode("ascii")))
    if not renderer.isValid():
        raise ValueError(f"Ícone inválido: {name}")
    result = QIcon()
    for scale in (1, 2, 3):
        bitmap = QPixmap(size * scale, size * scale)
        bitmap.fill(Qt.transparent)
        with QPainter(bitmap) as painter:
            painter.setRenderHint(QPainter.Antialiasing)
            renderer.render(painter)
        bitmap.setDevicePixelRatio(scale)
        result.addPixmap(bitmap)
        # Mantém a cor do desenho ao selecionar uma linha na árvore de objetos.
        result.addPixmap(bitmap, QIcon.Selected)
        # Evita a conversão automática para cinza claro em temas escuros.
        muted = bitmap.copy()
        with QPainter(muted) as painter:
            painter.setCompositionMode(QPainter.CompositionMode_SourceIn)
            painter.fillRect(0, 0, size, size, QColor("#918BA7"))
        result.addPixmap(muted, QIcon.Disabled)
    return result


def icon(name, color="#C8C5D8", size=24):
    """Cria um QIcon independente com variantes para telas de alta densidade."""
    if QGuiApplication.instance() is None:
        raise RuntimeError("Inicialize QApplication antes dos ícones.")
    tint = QColor(color)
    if not tint.isValid() or not isinstance(size, int) or size <= 0:
        raise ValueError("Cor ou dimensão inválida.")
    return QIcon(_render(name, tint.name(), size))
