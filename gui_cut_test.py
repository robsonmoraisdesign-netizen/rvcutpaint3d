"""Run with QT_QPA_PLATFORM=offscreen and an OpenGL backend."""

import numpy as np
from PySide6.QtCore import QTimer, Qt, QPoint
from PySide6.QtTest import QTest
from main import QApplication, Window, STYLE
from tests import box
from cut_preview import CutPreview

app = QApplication([])
app.setStyleSheet(STYLE)
w = Window()
w.resize(1366, 768)
w.show()
app.processEvents()
v = w.v
m = box()
m.base[(m.p[m.f, 2] == 5).all(1)] = 1
w.load(m, "Cubo")
v.camera(0, np.pi / 2)
w.cut.click()
assert v.cut == 1 and w.tools[4].isEnabled() and not w.run.isEnabled()
w.tools[4].click()
x, y = v.width() // 2, v.height() // 2
QTest.mousePress(v, Qt.LeftButton, pos=QPoint(x - 70, y - 60))
QTest.mouseRelease(v, Qt.LeftButton, pos=QPoint(x + 70, y + 60))
assert w.run.isEnabled() and len(v.paths) == 1
checked = []


def inspect():
    d = app.activeModalWidget()
    if isinstance(d, CutPreview):
        checked.append(d.choice.count())
        d.choice.setCurrentIndex(2)
        d.transparent.setChecked(False)
        d.reject()
    elif d:
        d.reject()


for mode in [1, 3]:
    if mode == 3:
        v.clear()
        w.kind.setCurrentIndex(3)
        QTest.mouseClick(v, Qt.LeftButton, pos=QPoint(x, y))
        assert v.cut_front == 5
        w.depth.setValue(2)
    assert w.run.isEnabled()
    QTimer.singleShot(300, inspect)
    w.run.click()
    assert v.paths and w.run.isEnabled()
assert checked == [3, 3], (checked, w.tip.text())
v.clear()
w.dirty = False
w.close()
print("Prévia, isolamento e cancelamento OK")
