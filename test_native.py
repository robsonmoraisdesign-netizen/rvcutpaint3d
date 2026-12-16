import unittest
from unittest.mock import patch
import numpy as np
import native_masks as native
from painting import polygon_test, stroke_test, _polygon_numpy, _stroke_numpy


class MaskTests(unittest.TestCase):
    def test_invalid_radius(self):
        for r in [-1.0, float("inf"), float("nan")]:
            with self.assertRaises(ValueError):
                stroke_test(np.zeros((1, 2)), np.zeros((1, 2)), r)

    def test_decimal_boundary(self):
        line = np.array([[-61.350330851458644, 2], [4.314473009509112, 1]])
        p = np.array([[-61.850330851458644, 2]])
        for fn in (stroke_test, _stroke_numpy):
            self.assertTrue(fn(p, line, 0.5)[0])

    def test_tangent(self):
        line = np.array([[0.0, 0.0], [69.0, 92.0]])
        points = np.array([[67, 81], [68, 81], [3, 4]], "f")
        for f in [stroke_test, _stroke_numpy]:
            np.testing.assert_array_equal(f(points, line, 5.0), [1, 0, 1])
            np.testing.assert_array_equal(f(points, line, 0.0), [0, 0, 1])

    def test_fallback(self):
        with patch.object(native, "_engine", None):
            self.assertEqual(native.backend(), "NumPy")
            pts = np.array([[1.0, 1.0], [10.0, 10.0]])
            np.testing.assert_array_equal(
                polygon_test(pts, np.array([[0.0, 0.0], [4.0, 0.0], [0.0, 4.0]])),
                [1, 0],
            )
            np.testing.assert_array_equal(stroke_test(pts, pts[:1], 1), [1, 0])

    @unittest.skipUnless(
        native.backend() == "Rust", "Compile o motor Rust para a comparação"
    )
    def test_batches(self):
        rng = np.random.default_rng(730)
        for n in (1, 4, 8, 9, 76, 512):
            p = rng.uniform(-2, 2, (2001, 4)).astype("f")[:, ::2]
            p.flags.writeable = False
            path = rng.uniform(-1, 1, (n, 2))[::-1]
            with patch.object(native, "_BATCH", 309):
                np.testing.assert_array_equal(
                    native.classify(p, path), _polygon_numpy(p, path)
                )
                np.testing.assert_array_equal(
                    native.classify(p, path, 0.1), _stroke_numpy(p, path, 0.1)
                )

    @unittest.skipUnless(
        native.backend() == "Rust", "Compile o motor Rust para verificar a interface"
    )
    def test_shapes(self):
        for malformed in [np.zeros((5, 1)), np.zeros((5, 3)), np.zeros(6)]:
            with self.assertRaises(ValueError):
                native.classify(malformed, np.zeros((3, 2)))
            with self.assertRaises(ValueError):
                native.classify(np.zeros((3, 2)), malformed)
        self.assertEqual(native.classify(np.empty((0, 2)), np.zeros((3, 2))).size, 0)
