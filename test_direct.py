"""End-to-end Qt tests for masks in the actual model viewport."""

from pathlib import Path
import unittest
from tempfile import TemporaryDirectory
import numpy as np
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QDragEnterEvent, QDropEvent, QDragMoveEvent
from PySide6.QtTest import QTest
from main import Window, QApplication, Model


class DirectTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.w = Window()
        self.w.resize(1366, 768)
        self.w.show()
        self.app.processEvents()
        self.v = self.w.v

    def tearDown(self):
        self.w.ask = lambda _: True
        self.w.close()
        self.app.processEvents()

    def drag(self, p, q, button=Qt.LeftButton):
        QTest.mousePress(self.v, button, pos=p)
        QTest.mouseMove(self.v, q)
        QTest.mouseRelease(self.v, button, pos=q)
        self.app.processEvents()

    def drop(self, widget, pos, slot):
        lst = self.w.colors_panel.list
        mime = lst.mimeData([lst.item(slot)])
        for E in (QDragEnterEvent, QDragMoveEvent, QDropEvent):
            ev = E(
                QPointF(pos) if E is QDropEvent else pos,
                Qt.CopyAction,
                mime,
                Qt.LeftButton,
                Qt.NoModifier,
            )
            self.app.sendEvent(widget, ev)
            self.assertTrue(ev.isAccepted())
        self.app.processEvents()

    def test_select_drag_rotate_restore(self):
        v, w = self.v, self.w
        center = v.rect().center()
        QTest.mouseClick(v, Qt.LeftButton, pos=center)
        self.assertEqual(w.active, w.colors_panel.list.currentRow())
        self.assertEqual(
            w.colors_panel.hex.text().upper(), w.m.colors[w.active].upper()
        )
        self.assertTrue(w.layer.origin)
        self.drag(center, center + QPoint(45, 5), Qt.RightButton)
        self.assertTrue(v.handles)
        key = min(v.handles, key=lambda k: np.linalg.norm(v.handles[k] - v.origin()))
        p = QPoint(*np.round(v.handles[key]).astype(int))
        before = w.m.slots()
        old = v.curves[key[0]].copy()
        self.drag(p, p + QPoint(4, 18))
        self.assertFalse(np.array_equal(old, v.curves[key[0]]))
        self.assertTrue(np.any(w.m.slots() != w.m.base))
        self.assertTrue(
            np.all(
                sum(l.mask(len(w.m.f)).astype(int) for l in w.m.layers if l.origin) == 1
            )
        )
        w.back()
        np.testing.assert_array_equal(before, w.m.slots())
        np.testing.assert_array_equal(v.curves[key[0]], old)

    def test_blank_folder_drop(self):
        w, v = self.w, self.v
        p = v.rect().center()
        w.choose(4)
        w.blank.setChecked(True)
        n = len(w.m.layers)
        for x in [-42, 42]:
            self.drag(p + QPoint(x - 30, -30), p + QPoint(x + 30, 30))
            self.assertFalse(w.layer.filled)
            self.assertTrue(w.layer.vector["paths"])
        np.testing.assert_array_equal(w.m.slots(), w.m.base)
        w.colors_panel.add_btn.click()
        s = w.active
        self.drop(v, p + QPoint(-42, 0), s)
        self.assertTrue(w.m.layers[n].filled)
        self.assertFalse(w.m.layers[n + 1].filled)
        w.back()
        w.create_folder("Detalhes")
        for i in [n, n + 1]:
            w.move_item(i, "Detalhes")
        w.visibility(n, False)
        tree = w.tree.tree
        folder = w.tree.groups["Detalhes"]
        tree.scrollToItem(folder)
        self.app.processEvents()
        self.drop(tree.viewport(), tree.visualItemRect(folder).center(), s)
        self.assertFalse(w.m.layers[n].visible)
        for l in w.m.layers[n:]:
            self.assertTrue(l.filled and l.slot == s and l.folder == "Detalhes")
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "design.rvp"
            w.m.save(path)
            r = Model.load(path)
            self.assertEqual(r.folders, ["Detalhes"])
            self.assertEqual(r.layers[n].vector, w.m.layers[n].vector)
            np.testing.assert_array_equal(r.slots(), w.m.slots())
        w.delete_folder("Detalhes")
        self.assertFalse(w.m.layers[n].folder)
        w.back()
        self.assertEqual(w.m.layers[n].folder, "Detalhes")
