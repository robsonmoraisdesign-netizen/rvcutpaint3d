"""Independent checks of the cut plane during Qt navigation and project changes."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np
from PySide6.QtCore import Qt, QPoint, QPointF
from PySide6.QtGui import QWheelEvent
from PySide6.QtTest import QTest

from core import Model, split
from main import QApplication, STYLE, Window
from tests import box


class CutNavigation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyleSheet(STYLE)
        cls.w = Window()
        cls.w.resize(1366, 768)
        cls.w.show()
        cls.v = cls.w.v
        cls.app.processEvents()

    @classmethod
    def tearDownClass(cls):
        cls.w.ask = lambda _: True
        cls.w.close()
        cls.app.processEvents()

    def start(self, mode):
        m = box()
        m.p[:] += [32., -17., 21.]
        m.center = (m.p.min(0) + m.p.max(0)) / 2
        m.base[(m.p[m.f, 2] == 26).all(1)] = 1
        self.w.load(m, "QA")
        self.w.cut.click()
        self.w.cut_modes[mode].click()
        self.w.depth.setValue(0)
        self.v.camera(0., np.pi / 2)
        self.app.processEvents()
        self.initial = self.v.basis().copy()

    def click(self, x, y):
        # Project an independent point on the original world XY plane.
        world = self.w.m.center + [x, y, 0.]
        pos = QPoint(*np.rint(self.v.project(world)).astype(int))
        QTest.mouseClick(self.v, Qt.LeftButton, pos=pos)
        self.app.processEvents()

    def navigate(self, button):
        p = self.v.rect().center()
        end = p + QPoint(39, -36)
        QTest.mousePress(self.v, button, pos=p)
        QTest.mouseMove(self.v, end)
        QTest.mouseRelease(self.v, button, pos=end)
        self.app.processEvents()

    def volumes(self):
        v = self.v
        frame = np.column_stack((v.cut_basis, self.w.m.center))
        parts = split(self.w.m, v.paths, frame, v.cut,
                      self.w.depth.value() or None, v.cut_front)
        return [p.volume() for p in parts.values()]

    def test_rotate_between_nodes_and_lines(self):
        self.start(0)
        w, v = self.w, self.v
        w.cut_tools[1].click()
        self.click(-6, -1)
        self.navigate(Qt.RightButton)
        self.assertFalse(np.allclose(self.initial, v.basis()))
        self.assertEqual(len(v.nodes), 1)
        self.click(6, -1)
        QTest.keyClick(v, Qt.Key_Return)
        self.assertEqual(len(v.paths), 1)
        np.testing.assert_allclose(v.paths[0], [[-6, -1], [6, -1]], atol=.04)
        v.camera(-.23, 1.16)
        self.assertAlmostEqual(v.pitch, 1.16)
        self.navigate(Qt.MiddleButton)
        self.assertGreater(np.linalg.norm(v.pan), 0)
        center = QPointF(v.rect().center())
        wheel = QWheelEvent(center, center, QPoint(), QPoint(0, 120),
                            Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
        self.app.sendEvent(v, wheel)
        self.assertGreater(v.mag, 1.)
        self.click(-6, 2)
        self.click(6, 2)
        QTest.keyClick(v, Qt.Key_Return)
        self.assertTrue(w.run.isEnabled(), w.tip.text())
        np.testing.assert_allclose(v.cut_basis, self.initial)
        np.testing.assert_allclose(v.paths[1], [[-6, 2], [6, 2]], atol=.04)
        np.testing.assert_allclose(self.volumes(), [300., 700.], atol=5.)
        w.cut_back.click()
        self.assertEqual(len(v.paths), 1)
        self.assertFalse(w.run.isEnabled())
        np.testing.assert_allclose(v.cut_basis, self.initial)
        w.cut_clear.click()
        self.assertFalse(v.paths)
        self.click(-2, 0)
        self.click(2, 0)
        QTest.keyClick(v, Qt.Key_Return)
        np.testing.assert_allclose(v.cut_basis, v.basis())

    def test_color_depth_survives_rotation(self):
        self.start(3)
        self.w.depth.setValue(2)
        self.click(2, 1)
        self.assertTrue(self.w.run.isEnabled())
        before = [path.copy() for path in self.v.paths]
        self.navigate(Qt.RightButton)
        self.assertFalse(np.allclose(self.initial, self.v.basis()))
        np.testing.assert_allclose(self.v.cut_basis, self.initial)
        self.assertEqual(len(before), len(self.v.paths))
        for old, current in zip(before, self.v.paths):
            np.testing.assert_array_equal(old, current)
        np.testing.assert_allclose(self.volumes(), [200., 800.], atol=1e-4)
        # Verify the actual UI command uses the captured frame, not the
        # current view. Stop before launching the modal preview.
        with patch("main.split", side_effect=ValueError("QA")) as op:
            self.w.run.click()
        op.assert_called_once()
        args = op.call_args.args
        np.testing.assert_allclose(args[2], np.column_stack((self.initial, self.w.m.center)))
        self.assertEqual(len(self.v.paths), len(before))
        self.w.depth.setValue(3)
        np.testing.assert_allclose(self.volumes(), [300., 700.], atol=1e-4)
        self.w.cut_clear.click()
        self.assertFalse(self.w.run.isEnabled())

    def test_apply_undo_save_reload_and_repaint(self):
        self.start(3)
        self.w.depth.setValue(2)
        self.click(2, 1)
        w, v = self.w, self.v
        model = w.m
        before = model.p.copy(), model.f.copy(), model.slots().copy()
        frame = np.column_stack((self.initial, model.center))
        parts = split(model, v.paths, frame, 3, 2, v.cut_front)
        w.apply_parts(parts, {"recorte": 1, "restante": 0})
        self.app.processEvents()
        self.assertTrue(w.dirty)
        self.assertFalse(v.paths)
        self.assertIsNone(v.cut_basis)
        self.assertEqual(sorted(p.slot for p in w.m.parts), [0, 1])
        for new, old in zip((w.m.p, w.m.f, w.m.slots()), before):
            np.testing.assert_array_equal(new, old)
        w.back()
        self.assertFalse(w.m.parts)
        w.restore(w.redo, w.undo)
        self.assertEqual(len(w.m.parts), 2)
        snapshot = [(p.name, p.slot, p.p.copy(), p.f.copy()) for p in w.m.parts]
        with TemporaryDirectory() as d:
            path = Path(d) / "Peças ①.rvp"
            with patch("main.QFileDialog.getSaveFileName", return_value=(str(path), "")):
                w.save()
            self.assertFalse(w.dirty)
            reopened = Model.load(path)
            self.assertEqual(len(reopened.parts), 2)
            w.load(reopened, path.name)
        for part, (name, slot, xyz, triangles) in zip(w.m.parts, snapshot):
            self.assertEqual((part.name, part.slot), (name, slot))
            np.testing.assert_array_equal(part.p, xyz)
            np.testing.assert_array_equal(part.f, triangles)
        # Refining the painted source creates a fresh Model. Retain the cut result.
        w.paint.click()
        w.tools[0].click()
        w.diameter.setValue(1.)
        w.slot(2)
        v.camera(0., np.pi / 2)
        self.app.processEvents()
        self.click(1, 2)
        self.assertGreater(len(w.m.f), 12, w.tip.text())
        self.assertEqual(len(w.m.parts), 2)

    def test_preview_filament_and_explosion_do_not_move_geometry(self):
        from cut_preview import CutPreview

        self.start(3)
        self.click(2, 1)
        frame = np.column_stack((self.initial, self.w.m.center))
        parts = split(self.w.m, self.v.paths, frame, 3, 2, self.v.cut_front)
        initial = {k: p.to_mesh().vert_properties.copy() for k, p in parts.items()}
        preview = CutPreview(self.w, parts)
        preview.show()
        self.app.processEvents()
        try:
            for field in preview.colors.values():
                field.setCurrentIndex(0)
            self.assertIn("1 mesa", preview.summary.text())
            preview.colors["recorte"].setCurrentIndex(1)
            self.assertIn("2 mesas", preview.summary.text())
            preview.explode.setValue(100)
            self.assertTrue(any(np.linalg.norm(a.GetPosition()) > 0 for a in preview.actors))
            p = preview.view.rect().center()
            QTest.mousePress(preview.view, Qt.RightButton, pos=p)
            QTest.mouseMove(preview.view, p + QPoint(31, -47))
            QTest.mouseRelease(preview.view, Qt.RightButton, pos=p + QPoint(31, -47))
            self.assertFalse(np.allclose(self.initial, preview.view.basis()))
            for k, piece in parts.items():
                np.testing.assert_array_equal(initial[k], piece.to_mesh().vert_properties)
            preview.explode.setValue(0)
            for a in preview.actors:
                np.testing.assert_allclose(a.GetPosition(), [0., 0., 0.])
        finally:
            preview.reject()
        self.assertTrue(self.v.paths)
        self.assertFalse(self.w.dirty)

    def test_gallery_mode_switch_and_export(self):
        from zipfile import ZipFile
        from formats import read

        self.start(3)
        w, v = self.w, self.v
        self.click(1, 1)
        frame = np.column_stack((self.initial, w.m.center))
        parts = split(w.m, v.paths, frame, 3, 2, v.cut_front)
        w.apply_parts(parts, {"recorte": 1, "restante": 0})
        self.app.processEvents()
        self.assertEqual(w.gallery.currentData(), "all")
        self.assertEqual(w.gallery.count(), 5)
        for key in ("all", 0, 1, "assembly", "source", 1):
            w.gallery.setCurrentIndex(w.gallery.findData(key))
            self.app.processEvents()
            self.assertEqual(w.cutpanel.isEnabled(), key == "source")
            self.assertEqual(w.result.isVisible(), key != "source")
            self.assertEqual(v.isVisible(), key == "source")
            if key in (0, 1):
                self.assertEqual(np.unique(w.result.m.slots()).tolist(), [key])
                self.assertAlmostEqual(w.result.m.p[:,2].min(), 0.)
            if key == "assembly":
                np.testing.assert_allclose(w.result.m.center, w.m.center)
        w.paint.click()
        self.app.processEvents()
        self.assertFalse(w.platebar.isVisible())
        self.assertTrue(v.isVisible())
        self.assertFalse(w.result.isVisible())
        w.cut.click()
        self.app.processEvents()
        self.assertTrue(w.platebar.isVisible())
        self.assertTrue(w.cutpanel.isEnabled())
        self.assertEqual(w.gallery.currentData(), "source")
        with TemporaryDirectory() as d:
            archive = Path(d) / "Mesa.zip"
            with patch("main.QFileDialog.getSaveFileName", return_value=(str(archive), "")):
                w.plate_export.click()
            with ZipFile(archive) as z:
                names = sorted(n for n in z.namelist() if n.endswith(".3mf"))
                self.assertEqual(len(names), 2)
                self.assertEqual(len([n for n in z.namelist() if n.endswith(".stl")]), 2)
                for index, name in enumerate(names):
                    plate = read(z.extract(name, d))
                    self.assertAlmostEqual(plate.p[:, 2].min(), 0.)
                    rgb = {plate.colors[s] for s in np.unique(plate.slots())}
                    self.assertEqual(rgb, {w.m.colors[index]})
