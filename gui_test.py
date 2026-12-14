import numpy as np
from main import QApplication, Window, STYLE, Qt
from PySide6.QtCore import QPoint
from PySide6.QtTest import QTest

app = QApplication([])
app.setStyleSheet(STYLE)
w = Window()
w.show()
app.processEvents()
v = w.v
print(v.size(), len(w.m.f), np.unique(v.visible()).size)
w.grab().save("/tmp/rv.png")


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
assert len(w.layer.marks) == 3
w.slot(2)
w.add()
w.choose(0)
drag((x - 120, y + 130), (x + 120, y + 130))
w.back()
assert len(w.layer.marks) == 0
w.mode(True)
for j in (-80, 80):
    for i in (-260, 260):
        QTest.mouseClick(v, Qt.LeftButton, pos=QPoint(x + i, y + j))
    v.finish()
from core import split

parts = split(w.m, v.paths, np.column_stack((v.basis(), w.m.center)), 0)
print([p.volume() for p in parts.values()])
w.dirty = False
w.close()
