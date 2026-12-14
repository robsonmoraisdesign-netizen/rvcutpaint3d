"""Reproduz uma máscara retangular na frente de um vaso denso."""

from time import perf_counter
import numpy as np
import psutil
from PySide6.QtWidgets import QApplication
from main import demo
from viewport import View
from painting import polygon_test

app = QApplication([])
m = demo()
m.refine()
m.refine()
v = View()
v.resize(1000, 720)
t = perf_counter()
v.load(m)
v.camera(0, 0)
a = perf_counter()
rectangle = v.local(np.array([[400, 300], [600, 300], [600, 390], [400, 390]]))
ids = v.picker.project(v.basis(), lambda q: polygon_test(q, rectangle))
b = perf_counter()
# Independent reference on the exterior of a hollow vase. At these heights,
# the outer wall has radius above 23. Inner wall radii vary. Use oriented
# faces on the camera side to exclude both the cavity and the back wall.
tri = m.p[m.f]
c = tri.mean(1)
x, y = v.screen((c - m.center) @ v.basis()[:, :2]).T
front = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])[:, 1] < 0
expected = np.flatnonzero(
    (x > 400) & (x < 600) & (y > 300) & (y < 390) & front & (c[:, 1] < 0)
)
print(
    len(m.f),
    "faces",
    round(a - t, 3),
    "s de carga gráfica",
    round(b - a, 3),
    "s seleção",
    len(ids),
    "faces",
    psutil.Process().memory_info().rss // 1048576,
    "MiB RSS",
)
print(
    "omitidas",
    len(np.setdiff1d(expected, ids)),
    "extras",
    len(np.setdiff1d(ids, expected)),
)
np.testing.assert_array_equal(ids, expected)
v.w.Finalize()
