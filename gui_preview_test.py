"""Run with QT_QPA_PLATFORM=offscreen on headless Linux."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from PySide6.QtCore import QPoint
from PySide6.QtTest import QTest

from main import QApplication, Window, STYLE, Qt, QFileDialog


def check():
    app = QApplication([])
    app.setStyleSheet(STYLE)
    w = Window()
    w.resize(1366, 768)
    w.show()
    app.processEvents()
    w.start_region_cut()
    assert w.v.cut == 3
    w.auto_split()
    app.processEvents()
    preview = w.preview
    assert preview is not None, w.status.text()
    assert preview.window() == w and not w.v.isVisible()
    preview.explode.setValue(70)
    app.processEvents()
    assert len(preview.actors) >= 2
    view = preview.view
    for i, actor in enumerate(preview.actors):
        view.r.SetWorldPoint(*actor.GetCenter(), 1)
        view.r.WorldToDisplay()
        x, y, _ = view.r.GetDisplayPoint()
        QTest.mouseClick(view, Qt.LeftButton, pos=QPoint(round(x), view.height() - 1 - round(y)))
        if preview.choice.currentIndex():
            break
    assert preview.choice.currentIndex() == i + 1
    preview.transparent.setChecked(False)
    assert sum(a.GetVisibility() for a in preview.actors) == 1
    preview.colors[preview.names[0]].setCurrentIndex(1)
    with TemporaryDirectory() as folder:
        dest = Path(folder) / "cut.zip"
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(dest), "")):
            preview.export_button.click()
        with ZipFile(dest) as z:
            assert len(z.namelist()) == len(preview.parts)
    assert w.preview is preview and not w.m.parts
    QTest.keyClick(view, Qt.Key_Escape)
    app.processEvents()
    assert w.preview is None and w.v.isVisible() and not w.m.parts
    w.auto_split()
    w.preview.colors[w.preview.names[0]].setCurrentIndex(1)
    w.preview.apply_button.click()
    app.processEvents()
    assert w.m.parts[0].slot == 1 and w.gallery.currentData() == "all"
    w.edit_parts()
    w.preview.back.click()
    assert w.result.isVisible() and w.gallery.currentData() == "all"
    w.back()
    assert not w.m.parts
    w.dirty = False
    w.close()


if __name__ == "__main__":
    check()
