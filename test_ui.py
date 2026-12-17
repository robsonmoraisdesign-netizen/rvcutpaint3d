"""Testes de integração da interface sem arquivos pessoais."""

import unittest
from PySide6.QtCore import Qt, QPoint, QTimer
from PySide6.QtWidgets import QApplication, QScrollArea, QTabWidget
from PySide6.QtTest import QTest
from main import Window, STYLE


class EditorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyleSheet(STYLE)

    def setUp(self):
        self.w = Window()
        self.w.resize(1000, 660)
        self.w.show()
        self.app.processEvents()

    def tearDown(self):
        self.w.ask = lambda _: True
        self.w.close()
        self.app.processEvents()

    def test_icons_and_compact_view(self):
        w = self.w
        self.assertFalse(w.windowIcon().isNull())
        for tool in w.tools:
            self.assertTrue(tool.accessibleName() and tool.toolTip())
            self.assertFalse(tool.icon().pixmap(22, 22).isNull())
        w.choose(1)
        self.app.processEvents()
        self.assertLessEqual(w.minimumSizeHint().width(), 1024)
        self.assertLessEqual(w.minimumSizeHint().height(), 680)
        for panel in w.findChildren(QScrollArea):
            self.assertEqual(panel.horizontalScrollBar().maximum(), 0)
        w.choose(4)
        self.assertFalse(w.contours.model().item(1).isEnabled())

    def test_preserve_and_cancel(self):
        w = self.w
        w.choose(2)
        v = w.v
        QTest.mouseClick(v, Qt.LeftButton, pos=QPoint(120, 120))
        w.ask = lambda _: False
        w.tools[2].click()
        w.paint.click()
        w.tabs.setCurrentIndex(2)
        w.tools[1].click()
        w.cut.click()
        self.assertEqual((v.tool, v.cut, len(v.nodes)), (2, -1, 1))
        w.ask = lambda _: True
        w.cut.click()
        self.assertEqual((v.tool, v.cut, len(v.nodes)), (1, 1, 0))
        self.assertTrue(w.tools[4].isEnabled() and w.tools[5].isEnabled())
        self.assertFalse(v.anchored)
        self.assertFalse(w.run.isEnabled())

    def test_help(self):
        observed = []

        def inspect():
            dialog = QApplication.activeModalWidget()
            if dialog:
                observed.append(dialog.findChild(QTabWidget).count())
                dialog.reject()

        QTimer.singleShot(120, inspect)
        QTest.keyClick(self.w, Qt.Key_F1)
        self.assertEqual(observed, [4])


if __name__ == "__main__":
    unittest.main()
