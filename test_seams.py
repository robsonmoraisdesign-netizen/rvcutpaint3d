import unittest
from tempfile import TemporaryDirectory
from pathlib import Path

import numpy as np
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from main import Window, QApplication, Model
import direct
from surface_paths import extract_all


def grid():
    x, y = np.meshgrid(np.arange(-12, 13), np.arange(-12, 13))
    points = np.stack([x, y, x * 0], axis=-1).reshape(-1, 3)
    a = np.arange(x.size).reshape(x.shape)[:-1, :-1].ravel()
    f = np.vstack([np.stack([a, a + 1, a + 26], 1), np.stack([a, a + 26, a + 25], 1)])
    return Model(points, f, points[f, 0].mean(1) > 0)


class SeamTests(unittest.TestCase):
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
        self.w.dirty = False
        self.w.close()

    def test_three_colors(self):
        m = grid()
        m.base[(m.base == 1) & (m.p[m.f, 1].mean(1) > 0)] = 2
        docs = extract_all(m)
        for i, j in [(0, 1), (0, 2), (1, 2)]:
            self.assertTrue(any(path in docs[j]["paths"] for path in docs[i]["paths"]))

    def test_exchange(self):
        w, v = self.w, self.v
        w.load(grid(), "Plano")
        v.camera(0, np.pi / 2)
        w.select(0)
        old = v.curves[0]
        self.assertEqual(len(old), 2)
        mid = (old[0] + old[1]) / 2
        w.edit_curve(0, old, np.insert(old, 1, mid, axis=0))
        for owner, x in [(0, 3.0), (1, -2.0), (0, 1.0)]:
            w.select(owner)
            old = v.curves[0]
            new = old.copy()
            new[1, :, 0] = x
            w.edit_curve(0, old, new)
            m = w.m
            self.assertEqual(
                m.layers[0].vector["paths"][0], m.layers[1].vector["paths"][0]
            )
            a, b = [l.mask(len(m.f)) for l in m.layers]
            self.assertTrue(np.all(a ^ b))
            px, py = m.p[m.f].mean(1)[:, :2].T
            margin = px - x * (1 - abs(py) / 12)
            self.assertFalse(np.any((abs(margin) > 0.06) & ((margin > 0) != b)))
        w.back()
        self.assertAlmostEqual(w.v.curves[0][1, 0, 0], -2.0)

    def test_empty_sketch(self):
        w, v = self.w, self.v
        w.choose(4)
        w.blank.setChecked(True)
        w.shape.setCurrentIndex(1)
        p = QPoint(58, 60)
        q = p + QPoint(25, 0)
        QTest.mousePress(v, Qt.LeftButton, pos=p)
        QTest.mouseMove(v, q)
        QTest.mouseRelease(v, Qt.LeftButton, pos=q)
        w.choose(1)
        self.assertTrue(v.guides)
        self.assertFalse(w.layer.filled)
        self.assertFalse(w.layer.mask(len(w.m.f)).any())
        self.assertEqual(len(w.layer.vector["paths"][0]), 4)
        with TemporaryDirectory() as d:
            f = Path(d) / "test.rvp"
            w.m.save(f)
            doc = w.layer.vector
            w.load(Model.load(f), "Teste")
            self.assertEqual(w.layer.vector, doc)
            w.choose(2)
            self.assertTrue(v.guides)
            anchor = v.project(np.array(doc["paths"][0])[0, 0])
            np.testing.assert_allclose(direct.magnetic(v, anchor + [3, 0]), anchor)

    def test_reverse_splice(self):
        old = np.repeat(
            np.array([[0.0, 0, 0], [2.0, 0, 0], [2.0, 2, 0], [0.0, 2, 0]])[:, None],
            3,
            axis=1,
        )
        new = np.insert(old, 1, [[1.0, 0, 0], [0.75, 0, 0], [1.25, 0, 0]], axis=0)
        other = old[[1, 0, 3]].copy()
        linked = direct._splice(other.copy(), True, old, new, 1e-7)
        np.testing.assert_array_equal(linked[1], new[1, [0, 2, 1]])
        np.testing.assert_array_equal(
            direct._splice(linked, True, new, old, 1e-7), other
        )
