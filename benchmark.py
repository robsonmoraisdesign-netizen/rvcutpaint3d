"""Mede o tempo de uma seleção visível com a janela em 1000 × 720."""

from time import perf_counter
import numpy as np
import psutil
from PySide6.QtWidgets import QApplication
from main import demo
from viewport import View

app = QApplication([])
m = demo()
m.refine()
m.refine()
v = View()
v.resize(1000, 720)
t = perf_counter()
v.load(m)
a = perf_counter()
ids = np.unique(v.visible()[300:390, 400:600])
b = perf_counter()
print(
    len(m.f),
    "faces",
    round(a - t, 3),
    "s de carga gráfica",
    round(b - a, 3),
    "s mapa de seleção",
    len(ids),
    "IDs",
    psutil.Process().memory_info().rss // 1048576,
    "MiB RSS",
)
v.w.Finalize()
