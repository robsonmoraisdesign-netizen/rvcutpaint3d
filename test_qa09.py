"""Independent tool switching and projected ownership checks on a 12-face cube.

Run with QT_QPA_PLATFORM=offscreen python -m unittest test_qa09.
"""
import unittest
import numpy as np
from PySide6.QtCore import Qt, QPoint
from PySide6.QtTest import QTest

from main import Window, QApplication, STYLE
from tests import box
from shapes import SHAPE_OPTIONS
from core import edgekeys, split


class ToolsQA(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyleSheet(STYLE)
        cls.w = Window()
        cls.w.resize(1366, 768)
        cls.w.show()
        cls.app.processEvents()
        cls.v = cls.w.v

    @classmethod
    def tearDownClass(cls):
        cls.w.ask = lambda _: True
        cls.w.close()
        cls.app.processEvents()

    def reset_cube(self):
        self.w.load(box(), "QA")
        self.v.camera(0, np.pi / 2)
        self.w.slot(2)
        self.app.processEvents()
        self.center = QPoint(self.v.width() // 2, self.v.height() // 2)

    def drag(self, *xy):
        a, *middle, b = [self.center + QPoint(x, y) for x, y in xy]
        QTest.mousePress(self.v, Qt.LeftButton, pos=a)
        for p in middle:
            QTest.mouseMove(self.v, p)
        QTest.mouseRelease(self.v, Qt.LeftButton, pos=b)
        self.app.processEvents()

    def click(self, x, y):
        QTest.mouseClick(self.v, Qt.LeftButton, pos=self.center + QPoint(x, y))

    def assert_ink(self):
        w = self.w
        m = w.m
        self.assertTrue(w.undo, w.tip.text())
        painted = m.slots() == 2
        self.assertTrue(painted.any(), w.tip.text())
        self.assertTrue((m.p[m.f[painted], 2] == 5).all(), "Tinta fora do topo")
        self.assertTrue((np.unique(edgekeys(m.f), return_counts=True)[1] == 2).all())
        self.assertTrue(w.layer.vector["paths"])
        w.back()
        self.assertEqual(len(w.m.f), 12)
        self.assertFalse(w.m.slots().any())

    def test_drawing_tools_and_variants(self):
        for tool in range(6):
            for variant in range(len(SHAPE_OPTIONS.get(tool, [None]))):
                with self.subTest(tool=tool, variant=variant):
                    self.reset_cube()
                    self.w.tools[tool].click()
                    self.assertEqual(self.v.tool, tool)
                    if tool in SHAPE_OPTIONS:
                        self.w.shape.setCurrentIndex(variant)
                        self.drag((-24, -18), (42, 30))
                    elif tool == 0:
                        self.w.diameter.setValue(0.75)
                        self.drag((-90, -8), (0, 30), (90, -8))
                    elif tool == 3:
                        self.drag((-56, -31), (52, -31), (42, 31), (-43, 42))
                    else:
                        self.click(-44, -40)
                        if tool == 2:
                            self.drag((48, -38), (66, -33))
                        else:
                            self.click(48, -38)
                        self.click(42, 46)
                        self.click(-44, 46)
                        QTest.keyClick(self.v, Qt.Key_Return)
                    self.assert_ink()

    def test_stable_screen_to_surface_mapping(self):
        # Changes to the action row must not move the projected drawing plane.
        for cutting in (False, True):
            for tool in range(int(cutting), 6):
                with self.subTest(cut=cutting, tool=tool):
                    self.reset_cube()
                    if cutting:
                        self.w.cut.click()
                        self.w.kind.setCurrentIndex(1)
                    self.w.tools[tool].click()
                    self.app.processEvents()
                    v = self.v
                    start = v.rect().center()
                    screen = np.array(start.toTuple())
                    uv = v.local(screen)
                    factor = v.factor()
                    QTest.mousePress(v, Qt.LeftButton, pos=start)
                    self.app.processEvents()
                    try:
                        np.testing.assert_allclose(v.local(screen), uv, atol=1e-6)
                        self.assertAlmostEqual(v.factor(), factor, places=7)
                    finally:
                        v.clear()
                        QTest.mouseRelease(v, Qt.LeftButton, pos=start)

    def test_pencil_is_open_and_continuous(self):
        self.w.load(box(), "Monocromático")
        self.v.camera(0, np.pi / 2)
        self.w.tools[0].click()
        self.app.processEvents()
        self.assertNotEqual(self.w.active, 0)
        self.center = self.v.rect().center()
        self.click(0, 0)
        self.assertTrue((self.w.m.slots() != 0).any(), self.w.tip.text())
        self.w.back()

        self.reset_cube()
        self.w.tools[0].click()
        self.w.diameter.setValue(0.7)
        self.drag((-90, -55), (0, 55), (90, -55))
        # The implicit closing edge of a polygon must remain unpainted.
        def slot(x, y):
            uv = self.v.local(np.array([self.center.x()+x, self.center.y()+y]))
            hit = self.v.picker.hit(uv, self.v.basis())
            self.assertIsNotNone(hit)
            return self.w.m.slots()[hit[0]]
        self.assertEqual(slot(0, -55), 0)
        for x in (-85, -63, -31, 2, 33, 63, 85):
            self.assertEqual(slot(x, round(55-abs(x)*110/90)), 2)
        self.assert_ink()

    def test_brush_edit_agrees_with_visible_vector(self):
        from direct import sample

        self.reset_cube()
        w, v = self.w, self.v
        w.tools[0].click()
        w.diameter.setValue(0.8)
        self.drag((-90, 0), (0, 0), (90, 0))
        w.select(len(w.m.layers) - 1)
        self.app.processEvents()
        self.assertEqual(v.loop_flags, [True])
        old = v.curves[0].copy()
        target = v.local(np.array(self.center.toTuple())) + [0, -0.4]
        j = np.argmin(np.linalg.norm(old[:, 0, :2] - target, axis=1))
        new = old.copy()
        new[j, :, :2] += [-0.3, -0.8]
        count = len(w.undo)
        w.edit_curve(0, old, new)
        self.assertEqual(len(w.undo), count + 1, w.tip.text())
        m = w.m
        tri = m.p[m.f].astype(float)
        top = (tri[:, :, 2] == 5).all(1)
        uv = tri[:, :, :2].mean(1)
        boundary = sample(new, True, 48)[:, :2]
        # Independent scanline intersection oracle. Ignore points at the
        # precision limit of the projected float32 mesh.
        expected = np.zeros(len(uv), bool)
        valid = top.copy()
        x, y = uv.T
        for start, stop in zip(boundary, boundary[1:]):
            dx, dy = stop - start
            if abs(dy) < 1e-12:
                valid &= (np.abs(y - start[1]) > 1e-5) | (
                    (x < min(start[0], stop[0]) - 1e-5)
                    | (x > max(start[0], stop[0]) + 1e-5)
                )
                continue
            rows = np.flatnonzero((y >= min(start[1], stop[1])) & (y < max(start[1], stop[1])))
            distance = x[rows] - start[0] - (y[rows] - start[1]) * dx / dy
            expected[rows] ^= distance > 0
            valid[rows] &= abs(distance) > 1e-5 * np.hypot(dx, dy) / abs(dy)
        ink = m.slots() == 2
        self.assertFalse((ink & ~top).any())
        self.assertTrue(expected[valid].any())
        np.testing.assert_array_equal(ink[valid], expected[valid])
        w.back()
        np.testing.assert_allclose(w.m.layers[-1].vector["paths"][0], old)

    def test_parallel_brush_passes(self):
        self.reset_cube()
        w = self.w
        w.tools[0].click()
        w.diameter.setValue(0.8)
        for j in range(10):
            y = j * 4
            before = len(w.undo)
            self.drag((-90, y), (0, y), (90, y))
            self.assertEqual(len(w.undo), before + 1, (j, w.tip.text()))
            self.assertTrue(w.layer.mask(len(w.m.f)).any())
        m = w.m
        self.assertTrue((m.p[m.f[m.slots() == 2], 2] == 5).all())
        self.assertTrue((np.unique(edgekeys(m.f), return_counts=True)[1] == 2).all())

    def test_four_cut_flows(self):
        for mode in (0, 1, 2, 3):
            with self.subTest(mode=mode):
                self.reset_cube()
                w, v = self.w, self.v
                w.cut.click()
                self.assertTrue(w.cut_modes[mode].isVisible())
                self.assertTrue(w.cut_modes[mode].accessibleName())
                w.cut_modes[mode].click()
                self.assertTrue(w.cut_modes[mode].isChecked())
                self.app.processEvents()
                self.assertEqual(v.cut, mode)
                self.assertFalse(w.run.isEnabled())
                if mode == 0:
                    w.cut_tools[1].click()
                    for y in (-55, 55):
                        self.click(-230, y)
                        self.click(230, y)
                        QTest.keyClick(v, Qt.Key_Return)
                elif mode == 1:
                    w.cut_tools[4].click()
                    w.shape.setCurrentIndex(0)
                    self.drag((-70, -60), (70, 60))
                elif mode == 2:
                    w.cut_tools[5].click()
                    w.shape.setCurrentIndex(0)
                    self.drag((-220, -205), (-91, 205))
                    self.drag((91, -205), (220, 205))
                else:
                    w.depth.setValue(2)
                    self.click(4, 0)
                self.assertTrue(w.run.isEnabled(), w.tip.text())
                parts = split(w.m, v.paths, np.column_stack((v.basis(), w.m.center)),
                              mode, w.depth.value() or None, v.cut_front)
                self.assertEqual(len(parts), 3 if mode == 2 else 2)
                self.assertAlmostEqual(sum(p.volume() for p in parts.values()), 1000, places=3)
                self.assertEqual(len(w.m.f), 12)
                w.cut_clear.click()
                self.assertFalse(w.run.isEnabled())
                w.depth.setValue(0)
                w.paint.click()
                self.assertEqual(v.cut, -1)
