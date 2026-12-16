"""Formas planas editáveis do RV PaintCut 3D, com alças Bézier absolutas."""

from functools import lru_cache
from math import sqrt
from operator import index

import numpy as np

SHAPE_OPTIONS = {
    4: [
        ("Elipse por caixa", "ellipse_box"),
        ("Círculo por centro e raio", "circle_radius"),
        ("Círculo por diâmetro", "circle_diameter"),
        ("Elipse pelo centro", "ellipse_center"),
    ],
    5: [
        ("Retângulo por dois cantos", "rect_box"),
        ("Retângulo pelo centro", "rect_center"),
        ("Quadrado", "square"),
        ("Retângulo arredondado", "rounded_rect"),
        ("Rasgo / cápsula", "capsule"),
        ("Polígono regular", "polygon"),
    ],
}
DEFAULT_MODES = {tool: options[0][1] for tool, options in SHAPE_OPTIONS.items()}
_MODES = {mode: tool for tool, options in SHAPE_OPTIONS.items() for _, mode in options}
# Comprimento da alça de um arco cúbico de 90° por unidade de raio.
_K = 4 * (sqrt(2) - 1) / 3


def _straight(vertices):
    return np.repeat(np.asarray(vertices, dtype=float)[:, None, :], 3, axis=1)


def _ellipse(center, u, v):
    offsets = np.array([u, v, -u, -v])
    anchors = center + offsets
    handles = np.roll(offsets, -1, axis=0) * _K
    return np.stack((anchors, anchors - handles, anchors + handles), axis=1)


def _rounded(center, half, capsule):
    x, y = half
    r = min(x, y) * (1 if capsule else 0.4)
    h = _K * r
    vertices = [
        (-x + r, -y),
        (x - r, -y),
        (x, -y + r),
        (x, y - r),
        (x - r, y),
        (-x + r, y),
        (-x, y - r),
        (-x, -y + r),
    ]
    result = _straight(vertices)
    # Os quatro cantos são arcos. Nas retas, as alças ficam sobre a âncora.
    result[1::2, 2] += [(h, 0), (0, h), (-h, 0), (0, -h)]
    result[::2, 1] += [(-h, 0), (0, -h), (h, 0), (0, h)]
    if capsule:
        # Onde a reta tem comprimento zero o nó herda as alças dos dois arcos.
        keep = np.ones(8, bool)
        for i in (0, 2, 4, 6):
            if np.array_equal(result[i, 0], result[i + 1, 0]):
                result[i, 2] = result[i + 1, 2]
                keep[i + 1] = False
        result = result[keep]
    return result + center


def shape_nodes(tool, mode, a, b, sides=6, shift=False):
    """Devolve N×3×2 em ordem âncora, entrada e saída, sem repetir o início.

    a é o primeiro clique e b o cursor. Shift iguala os lados da caixa com base
    no maior deslocamento. Círculos e polígonos usam a direção real do arraste.
    Um traço sem área devolve um array vazio para a prévia.
    """
    if tool not in SHAPE_OPTIONS:
        raise ValueError("Selecione uma ferramenta de forma.")
    if mode is None or mode == "":
        mode = DEFAULT_MODES[tool]
    if _MODES.get(mode) != tool:
        raise ValueError("Modo incompatível com a ferramenta de forma.")
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    if a.shape != (2,) or b.shape != (2,) or not np.isfinite([a, b]).all():
        raise ValueError("Use dois pontos planos com coordenadas finitas.")
    if mode == "polygon":
        try:
            sides = index(sides)
        except TypeError as error:
            raise ValueError("O número de lados precisa ser inteiro.") from error
        if not 3 <= sides <= 128:
            raise ValueError("Escolha de 3 a 128 lados.")
    delta = b - a
    if not delta.any():
        return np.empty((0, 3, 2), dtype=float)
    if mode in ("circle_radius", "circle_diameter"):
        u = delta if mode == "circle_radius" else delta * 0.5
        center = a if mode == "circle_radius" else a + u
        return _ellipse(center, u, np.array([-u[1], u[0]]))
    if mode == "polygon":
        t = np.arange(sides) * (2 * np.pi / sides)
        normal = np.array([-delta[1], delta[0]])
        return _straight(a + np.outer(np.cos(t), delta) + np.outer(np.sin(t), normal))
    if shift or mode == "square":
        delta = np.copysign(np.abs(delta).max(), delta)
    if (delta == 0).any():
        return np.empty((0, 3, 2), dtype=float)
    centered = mode in ("ellipse_center", "rect_center")
    center = a if centered else a + delta / 2
    half = np.abs(delta) if centered else np.abs(delta) / 2
    if tool == 4:
        return _ellipse(center, np.array([half[0], 0.0]), np.array([0.0, half[1]]))
    if mode in ("rounded_rect", "capsule"):
        return _rounded(center, half, mode == "capsule")
    corners = np.array([[-1, -1], [1, -1], [1, 1], [-1, 1]])
    return _straight(center + corners * half)


def shape_icon(mode, color="#D6C7FF", size=20):
    """Constrói o ícone do modo usando os mesmos nós do desenho vetorial."""
    from PySide6.QtGui import QColor, QGuiApplication, QIcon

    if QGuiApplication.instance() is None:
        raise RuntimeError("Inicialize QApplication antes dos ícones.")
    tint = QColor(color)
    if (
        mode not in _MODES
        or not tint.isValid()
        or not isinstance(size, int)
        or size <= 0
    ):
        raise ValueError("Modo, cor ou tamanho de ícone inválido.")
    return QIcon(_render_icon(mode, tint.name(), size))


@lru_cache(maxsize=64)
def _render_icon(mode, color, size):
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap

    center = (12, 12)
    a, b = (3, 6), (21, 18)
    if mode in ("ellipse_center", "rect_center"):
        a = center
    elif mode in ("circle_radius", "polygon"):
        a, b = center, (12, 3)
    elif mode == "circle_diameter":
        a, b = (3, 12), (21, 12)
    elif mode == "square":
        a, b = (4, 4), (20, 20)
    elif mode == "capsule":
        a, b = (2, 7), (22, 17)
    nodes = shape_nodes(_MODES[mode], mode, a, b)
    path = QPainterPath(QPointF(*nodes[0, 0]))
    for previous, current in zip(nodes, np.roll(nodes, -1, axis=0)):
        path.cubicTo(QPointF(*previous[2]), QPointF(*current[1]), QPointF(*current[0]))
    path.closeSubpath()
    result = QIcon()
    for scale in (1, 2, 3):
        pixmap = QPixmap(size * scale, size * scale)
        pixmap.fill(Qt.transparent)
        with QPainter(pixmap) as painter:
            painter.setRenderHint(QPainter.Antialiasing)
            painter.scale(size * scale / 24, size * scale / 24)
            painter.setPen(
                QPen(QColor(color), 1.9, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
            )
            painter.drawPath(path)
            if mode in ("circle_radius", "circle_diameter"):
                painter.drawLine(QPointF(*a), QPointF(*b))
            if mode in (
                "ellipse_box",
                "rect_box",
                "circle_radius",
                "circle_diameter",
                "ellipse_center",
                "rect_center",
            ):
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor(color))
                for pt in [a] if a == center else [a, b]:
                    painter.drawEllipse(QPointF(*pt), 1.9, 1.9)
        pixmap.setDevicePixelRatio(scale)
        result.addPixmap(pixmap)
        result.addPixmap(pixmap, QIcon.Selected)
    return result
