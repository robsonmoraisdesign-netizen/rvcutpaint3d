"""Check identical physical strokes at two zoom levels, with isolated settings."""
from tempfile import TemporaryDirectory
from unittest.mock import patch
import numpy as np
from PySide6.QtCore import QSettings
from main import QApplication, Window, STYLE
from tests import box
import native_masks


def check():
    app = QApplication([])
    app.setStyleSheet(STYLE)
    with TemporaryDirectory() as folder, patch.object(native_masks, "surface", None):
        prefs = QSettings(folder + "/test.ini", QSettings.IniFormat)
        with patch("main.QSettings", return_value=prefs):
            w = Window()
        w.resize(1366, 768)
        w.show()
        app.processEvents()
        v = w.v
        w.choose(0)
        assert w.quality.isVisible() and v.detail_mm == .10
        w.quality.setCurrentIndex(2)
        assert v.detail_mm == .05 and prefs.value("paint/detail") == .05
        w.smooth.setChecked(False)
        assert not w.quality.isVisible() and not v.adaptive
        w.smooth.setChecked(True)
        w.choose(2)
        w.space.setCurrentIndex(1)
        assert not w.quality.isVisible() and v.anchored
        w.space.setCurrentIndex(0)
        for tool in (0, 1, 2, 3, 4, 5):
            outputs = []
            for zoom in (1, 3):
                w.load(box(), "Cubo")
                w.choose(tool)
                v.camera(0, 0)
                v.mag = zoom
                v.plane = v.basis()
                coords = [(-.8, -.5), (.8, -.5), (.8, .5), (-.8, .5)]
                if tool in (0, 4, 5):
                    coords = coords[::2]
                v.nodes = [[np.array(q), np.zeros(2), -1] for q in coords]
                if tool == 2:
                    v.nodes[0][1][1] = -.5
                v.finish()
                assert not w.layer.origin and len(w.layer.marks[0].ids), w.tip.text()
                outputs.append((w.m.p, w.m.f, w.m.slots()))
                w.back()
                assert len(w.m.f) == 12
            for first, second in zip(*outputs):
                np.testing.assert_array_equal(first, second)
        w.dirty = False
        w.close()


if __name__ == "__main__":
    check()
