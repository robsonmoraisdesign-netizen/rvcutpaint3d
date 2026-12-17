import numpy as np
from main import QApplication, Window, STYLE, Qt, demo
from PySide6.QtCore import QPoint
from PySide6.QtTest import QTest

app = QApplication([])
app.setStyleSheet(STYLE)
w = Window()
w.resize(1366, 768)
w.show()
app.processEvents()
v = w.v
print(v.size(), len(w.m.f))
# A verificação visual pode ser feita com w.grab().


def drag(a, b):
    QTest.mousePress(v, Qt.LeftButton, pos=QPoint(*a))
    QTest.mouseMove(v, QPoint(*b))
    QTest.mouseRelease(v, Qt.LeftButton, pos=QPoint(*b))


x, y = v.width() // 2, v.height() // 2
w.choose(4)
for i in (-90, 45):
    drag((x + i, y - 60), (x + i + 50, y - 10))
w.choose(2)
for a, b in [
    ((x - 65, y + 70), (x - 65, y + 40)),
    ((x, y + 30), (x + 35, y + 30)),
    ((x + 65, y + 70), (x + 65, y + 100)),
]:
    drag(a, b)
v.finish()
print([len(m.ids) for m in w.layer.marks])
assert sum(not l.origin for l in w.m.layers) == 3
w.slot(2)
before_layers = len(w.m.layers)
w.choose(0)
drag((x - 120, y + 130), (x + 120, y + 130))
w.back()
assert len(w.m.layers) == before_layers
w.kind.setCurrentIndex(0)
w.mode(True)
for j in (-80, 80):
    for i in (-260, 260):
        QTest.mouseClick(v, Qt.LeftButton, pos=QPoint(x + i, y + j))
    v.finish()
from core import split

parts = split(w.m, v.paths, np.column_stack((v.basis(), w.m.center)), 0)
print([p.volume() for p in parts.values()])
# A geometric change and a mask must be undone together.
w.v.clear()
w.mode(False)
w.load(demo(), "Teste")
w.choose(4)
before = len(w.m.f)
drag((x - 50, y - 40), (x + 50, y + 40))
after = len(w.m.f)
assert after > before
w.back()
assert len(w.m.f) == before and all(l.origin for l in w.m.layers)
w.restore(w.redo, w.undo)
assert len(w.m.f) == after and len(w.layer.marks) == 1
count = w.layer.mask(after).sum()
w.flip_layer()
assert w.layer.mask(after).sum() == after - count
w.back()
w.load(demo(), "Teste")
w.choose(1)
w.distance.setValue(12)
w.smooth.setChecked(False)


def click(dx, dy):
    QTest.mouseClick(v, Qt.LeftButton, pos=QPoint(x + dx, y + dy))


click(-42, -40)
click(42, -40)
basis = v.plane.copy()
a = v.to_world(v.nodes[0][0])
QTest.mousePress(v, Qt.RightButton, pos=QPoint(x, y))
QTest.mouseMove(v, QPoint(x + 45, y))
QTest.mouseRelease(v, Qt.RightButton, pos=QPoint(x + 45, y))
assert not np.allclose(v.basis(), basis)
np.testing.assert_allclose(a, v.to_world(v.nodes[0][0]))
click(25, 45)
click(-35, 45)
QTest.keyClick(v, Qt.Key_Return)
assert len(w.layer.marks) == 1
w.choose(3)
QTest.mousePress(v, Qt.LeftButton, pos=QPoint(x - 60, y - 50))
for dx, dy in [(70, -50), (50, 50), (-70, 50)]:
    QTest.mouseMove(v, QPoint(x + dx, y + dy))
QTest.mouseRelease(v, Qt.LeftButton, pos=QPoint(x - 60, y - 50))
assert sum(not l.origin for l in w.m.layers) == 2
w.load(demo(), "Vaso de demonstração")
w.choose(1)
w.space.setCurrentIndex(1)
w.contours.setCurrentIndex(2)
app.processEvents()
w.slot(2)
for z in (16, 28):
    for i in range(12):
        v.camera(i * np.pi / 6, 0)
        pos = v.screen(np.array([0, z - w.m.center[2]]))
        QTest.mouseClick(v, Qt.LeftButton, pos=QPoint(*map(int, pos)))
    assert len(v.nodes) == 12
    v.finish()
assert len(w.layer.marks) == 1
ids = w.layer.marks[0].ids
xyz = w.m.p[w.m.f[ids]].mean(1)
assert xyz[:, 2].min() > 15 and xyz[:, 2].max() < 29
assert xyz[:, 1].min() < -25 and xyz[:, 1].max() > 25
assert np.linalg.norm(xyz[:, :2], axis=1).min() > 25
print("Faixa de 360 graus", len(ids))
v.camera(0.3, 0.1)
app.processEvents()


w.dirty = False
w.close()
