"""Projected brush regressions on coarse solids with only two faces per side."""

import unittest

import manifold3d as md
import numpy as np

from core import Mark, edgekeys
from painting import Picker, refine_stroke, stroke_test
from tests import box


class BrushTests(unittest.TestCase):
    def test_dot_and_open_stroke(self):
        # No original face centre lies within the dot.
        for path, length in (
            (np.array([[0.0, 0.0]]), 0.0),
            (np.array([[-2.0, 0.0], [-2.0, 0.0], [2.0, 0.0]]), 4.0),
        ):
            with self.subTest(length=length):
                basis = np.eye(3)
                radius = 0.5
                out = refine_stroke(box(), basis, path, radius, 0.05)
                ids = Picker(out).project(
                    basis, lambda uv: stroke_test(uv, path, radius)
                )
                tri = out.p[out.f[ids]]
                self.assertTrue((tri[:, :, 2] == 5).all(), "back faces were painted")
                areas = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])[:, 2] / 2
                expected = np.pi * radius**2 + 2 * radius * length
                self.assertAlmostEqual(areas.sum(), expected, delta=expected * 0.025)
                # Every painted vertex lies within one small cell of the swept circle.
                self.assertTrue(
                    stroke_test(tri[:, :, :2].reshape(-1, 2), path, 0.58).all()
                )

    def test_closed_mesh_undo_and_masks(self):
        m = box()
        m.warning = "Imported"
        m.base[m.p[m.f, 2].mean(1) == -5] = 4
        m.groups["front"] = np.flatnonzero(m.p[m.f, 2].mean(1) == 5).astype("i")
        m.layers[0].marks.append(Mark("paint", 0, m.groups["front"]))
        m.layers[0].marks.append(Mark("erase", 1, m.groups["front"][:1]))
        before = m.f.copy(), m.p.copy(), m.slots()
        path = np.array([[-3, -2], [0, 2], [3, -2]])
        out = refine_stroke(m, np.eye(3), path, 1, 0.02, budget=3000)
        self.assertGreater(len(out.f), len(m.f))
        self.assertLessEqual(len(out.f), len(m.f) + 3000)
        self.assertEqual(out.warning, m.warning)
        for actual, original in zip((m.f, m.p, m.slots()), before):
            np.testing.assert_array_equal(actual, original)
        _, counts = np.unique(edgekeys(out.f), return_counts=True)
        self.assertTrue((counts == 2).all())
        solid = md.Manifold(md.Mesh(out.p, out.f.astype("uint32")))
        self.assertAlmostEqual(solid.volume(), 1000)
        z = out.p[out.f, 2].mean(1)
        np.testing.assert_array_equal(out.groups["front"], np.flatnonzero(z == 5))
        np.testing.assert_array_equal(out.slots() == 4, z == -5)
        self.assertTrue((out.slots()[out.layers[0].marks[1].ids] == 0).all())
        self.assertTrue((out.slots() == 1).any())

    def test_displaced_model_has_no_collapsed_triangles(self):
        from core import Model

        original = box()
        m = Model(original.p + 1e6, original.f)
        out = refine_stroke(m, np.eye(3), [[0, 0]], 0.5, 0.05)
        tri = out.p[out.f]
        normal = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        self.assertGreater(len(out.f), len(m.f))
        self.assertFalse((normal == 0).all(1).any())

    def test_unchanged_and_invalid(self):
        m = box()
        for path in ([], [[100, 100]], [[-99, 99], [99, 99]]):
            self.assertIs(m, refine_stroke(m, np.eye(3), path, 1, 0.05))
        self.assertIs(m, refine_stroke(m, np.eye(3), [[0, 0]], 1, 0.05, budget=1))
        for path, radius in (([[np.nan, 0]], 1), ([[0, 0]], -1)):
            with self.assertRaises(ValueError):
                refine_stroke(m, np.eye(3), path, radius, 0.05)


if __name__ == "__main__":
    unittest.main()
