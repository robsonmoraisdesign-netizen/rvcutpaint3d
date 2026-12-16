"""Geometria e ícones dos modos de desenho vetorial."""

import unittest

import numpy as np
from numpy.testing import assert_allclose
from PySide6.QtWidgets import QApplication

from shapes import DEFAULT_MODES, SHAPE_OPTIONS, shape_icon, shape_nodes
from vectors import flatten


class ShapeTests(unittest.TestCase):
    def assertBox(self, nodes, minimum, maximum):
        points = flatten(nodes)
        assert_allclose(points.min(0), minimum)
        assert_allclose(points.max(0), maximum)

    def test_defaults_and_reverse_drag(self):
        self.assertEqual(DEFAULT_MODES, {4: "ellipse_box", 5: "rect_box"})
        for tool, default in DEFAULT_MODES.items():
            expected = shape_nodes(tool, default, (-4, 2), (8, 6))
            self.assertBox(expected, (-4, 2), (8, 6))
            for mode in ("", None, default):
                assert_allclose(shape_nodes(tool, mode, (8, 6), (-4, 2)), expected)
        for tool, mode in [(4, "ellipse_center"), (5, "rect_center")]:
            self.assertBox(shape_nodes(tool, mode, (8, 6), (-4, 2)), (-4, 2), (20, 10))

    def test_shift_and_square(self):
        for tool, mode in [
            (4, "ellipse_box"),
            (5, "rect_box"),
            (5, "rounded_rect"),
            (5, "capsule"),
        ]:
            self.assertBox(
                shape_nodes(tool, mode, (4, 2), (-5, 5), shift=True), (-5, 2), (4, 11)
            )
        self.assertBox(shape_nodes(5, "square", (4, 2), (-5, 5)), (-5, 2), (4, 11))
        self.assertBox(
            shape_nodes(4, "ellipse_center", (0, 0), (0, -4), shift=True),
            (-4, -4),
            (4, 4),
        )

    def test_circle_drag_and_handles(self):
        for mode, center, radius in [
            ("circle_radius", (2, 4), 10),
            ("circle_diameter", (5, 8), 5),
        ]:
            nodes = shape_nodes(4, mode, (2, 4), (8, 12))
            assert_allclose(nodes[0, 0], (8, 12))
            if mode == "circle_diameter":
                assert_allclose(nodes[2, 0], (2, 4))
            assert_allclose(nodes[:, 1] + nodes[:, 2], 2 * nodes[:, 0])
            assert_allclose(
                np.linalg.norm(flatten(nodes) - center, axis=1), radius, rtol=0.00028
            )

    def test_round_corners_and_capsule(self):
        rounded = shape_nodes(5, "rounded_rect", (0, 0), (20, 10))
        self.assertEqual(len(rounded), 8)
        self.assertBox(rounded, (0, 0), (20, 10))
        # Centro e raio do primeiro arco, entre as duas primeiras retas.
        arc = flatten(rounded).reshape(8, -1, 2)[1]
        assert_allclose(np.linalg.norm(arc - (18, 2), axis=1), 2, rtol=0.00028)
        for end, n in [((20, 10), 6), ((10, 20), 6), ((10, 10), 4)]:
            nodes = shape_nodes(5, "capsule", (0, 0), end)
            self.assertBox(nodes, (0, 0), end)
            self.assertEqual(len(nodes), n)
            self.assertEqual(len(np.unique(nodes[:, 0], axis=0)), n)
            # A distância ao segmento central é constante em todo o contorno.
            pts = flatten(nodes)
            axis = np.clip(pts, (5, 5), np.array(end) - 5)
            assert_allclose(np.linalg.norm(pts - axis, axis=1), 5, rtol=0.00028)

    def test_polygon(self):
        for n in (3, 5, 6, 128):
            nodes = shape_nodes(5, "polygon", (3, 2), (6, 6), n)
            self.assertEqual(nodes.shape, (n, 3, 2))
            pts = nodes[:, 0]
            assert_allclose(pts[0], (6, 6))
            assert_allclose(nodes[:, 1], pts)
            assert_allclose(nodes[:, 2], pts)
            assert_allclose(np.linalg.norm(pts - (3, 2), axis=1), 5)
            assert_allclose(
                np.linalg.norm(np.roll(pts, -1, axis=0) - pts, axis=1),
                10 * np.sin(np.pi / n),
            )

    def test_empty_drag(self):
        for tool, options in SHAPE_OPTIONS.items():
            for _, mode in options:
                self.assertEqual(
                    shape_nodes(tool, mode, (1, 1), (1, 1)).shape, (0, 3, 2)
                )
        for tool in SHAPE_OPTIONS:
            self.assertEqual(shape_nodes(tool, None, (2, 1), (2, 9)).shape, (0, 3, 2))

    def test_invalid_options(self):
        for n in (2, 129, 3.5, "4"):
            with self.assertRaises(ValueError):
                shape_nodes(5, "polygon", (0, 0), (0, 1), n)
        for point in [(np.nan, 1), (0, np.inf), (0, 0, 0)]:
            with self.assertRaises(ValueError):
                shape_nodes(4, None, (0, 0), point)
        for tool, mode in [(3, None), (4, "rect_box"), (5, "unknown")]:
            with self.assertRaises(ValueError):
                shape_nodes(tool, mode, (0, 0), (1, 1))


class ShapeIconTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_distinct_icons(self):
        modes = [mode for options in SHAPE_OPTIONS.values() for _, mode in options]
        self.assertEqual(len(set(modes)), 10)
        for size in (16, 18, 20, 24):
            images = set()
            for mode in modes:
                pixmap = shape_icon(mode, size=size).pixmap(size, size)
                self.assertFalse(pixmap.isNull())
                image = pixmap.toImage()
                data = bytes(image.constBits())
                self.assertTrue(any(data))
                images.add(data)
            self.assertEqual(len(images), len(modes))
