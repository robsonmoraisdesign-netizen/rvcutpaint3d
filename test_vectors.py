"""Regression tests for projected vector layers, colour selection and project files."""

import tempfile
from pathlib import Path
import unittest

import numpy as np
from PySide6.QtWidgets import QApplication
from main import Window
from core import Model
from tests import box
from formats import read, write3mf
from vectors import trace, apply, validate


class VectorTests(unittest.TestCase):
    def test_islands_and_holes(self):
        area = np.zeros((64, 64), bool)
        area[4:40, 4:40] = True
        area[10:18, 10:18] = False
        area[40:55, 40:55] = True
        rings = trace(area)
        self.assertEqual(len(rings), 3)
        self.assertEqual([len(r) for r in rings], [4, 4, 4])
        with self.assertRaises(ValueError):
            trace(~np.ones((20, 20), bool))

    def test_edit_restore_occlusion(self):
        m = box()
        for _ in range(6):
            m.refine()
        xyz = m.p[m.f].mean(1)
        m.base[(xyz[:, 2] == 5) & (xyz[:, 0] < 0)] = 2
        m.base[xyz[:, 2] == -5] = 4
        mask = np.zeros((100, 100), bool)
        mask[:, :50] = True
        ring = trace(mask)[0]
        new = ring.copy()
        new[new[:, 0, 0] == 50, :, 0] = 35
        doc = dict(
            size=[100, 100],
            pan=[0, 0],
            step=0.1,
            basis=np.eye(3).tolist(),
            source=[ring.tolist()],
            paths=[new.tolist()],
        )
        out, i = apply(m, doc, 2)
        c = out.p[out.f].mean(1)
        self.assertTrue(np.all(out.slots()[c[:, 2] == -5] == 4))
        self.assertTrue(np.all(out.slots()[(c[:, 2] == 5) & (c[:, 0] > -1.45)] == 0))
        self.assertTrue(np.all(out.slots()[(c[:, 2] == 5) & (c[:, 0] < -1.55)] == 2))
        self.assertIs(apply(out, doc, 2, i)[0], out)
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "test.rvp"
            out.save(path)
            loaded = Model.load(path)
            np.testing.assert_array_equal(out.slots(), loaded.slots())
            self.assertEqual(loaded.layers[i].vector, doc)
            write3mf(loaded, path.with_suffix(".3mf"))
            np.testing.assert_array_equal(
                read(path.with_suffix(".3mf")).slots(), loaded.slots()
            )
        out.layers[i].visible = False
        restored, _ = apply(out, dict(doc, paths=doc["source"]), 2, i)
        self.assertFalse(restored.layers[i].visible)
        np.testing.assert_array_equal(restored.slots(), restored.base)
        for bad in [
            dict(step=0),
            dict(size=[-1, 100]),
            dict(paths=[]),
            dict(pan=[float("nan"), 0]),
        ]:
            with self.assertRaises(ValueError):
                validate(dict(doc, **bad))

    def test_window(self):
        app = QApplication.instance() or QApplication([])
        w = Window()
        w.show()
        app.processEvents()
        try:
            w.mark(np.array([1, 2], dtype="i"))
            before = w.m.slots()
            w.colors_panel.list.setCurrentRow(3)
            self.assertEqual(w.active, 3)
            np.testing.assert_array_equal(before, w.m.slots())
            w.mark(np.array([3], dtype="i"))
            self.assertEqual(w.m.slots()[3], 3)
            self.assertEqual(w.m.slots()[1], before[1])
            before = w.m.slots()
            count = len(w.undo)
            w.select(w.i)
            self.assertEqual(len(w.undo), count)
            self.assertTrue(w.m.native)
            self.assertTrue(all(l.vector["kind"] == "surface" for l in w.m.layers))
            self.assertEqual(len([l for l in w.m.layers if not l.origin]), 2)
            np.testing.assert_array_equal(before, w.m.slots())
            w.back()
            self.assertEqual(len([l for l in w.m.layers if not l.origin]), 1)
        finally:
            w.dirty = False
            w.close()


if __name__ == "__main__":
    unittest.main()
