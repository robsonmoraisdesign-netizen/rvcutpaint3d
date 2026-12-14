"""Regressions for visibility, planar projection and surface masks."""

import unittest
import tempfile
from pathlib import Path
import numpy as np
import manifold3d as md
from painting import Picker, Surface, polygon_test, join_band, local_refine, stroke_test
from core import Model, Mark, edgekeys
from tests import box, square


class PaintTests(unittest.TestCase):
    def test_depth_and_hidden_shell(self):
        m = box()
        for _ in range(5):
            m.refine()
        # Two shells perfectly superimposed in XY.
        p = np.vstack((m.p, m.p + [0, 0, 20]))
        f = np.vstack((m.f, m.f + len(m.p)))
        a = Model(p, f)
        picker = Picker(a)
        test = lambda uv: polygon_test(uv, square(-3, 3))
        hits = picker.project(np.eye(3), test)
        c = a.p[a.f].mean(1)
        expected = np.flatnonzero((np.abs(c[:, :2]) < 3).all(1) & (c[:, 2] == 25))
        np.testing.assert_array_equal(hits, expected)
        self.assertEqual(len(picker.project(np.eye(3), test, True)), 4 * len(hits))
        self.assertAlmostEqual(picker.hit(np.zeros(2), np.eye(3))[1][2], 25)
        self.assertIsNone(picker.hit(np.array([8, 8]), np.eye(3)))

    def test_adaptive_closed(self):
        m = box()
        m.groups["lado"] = m.flood(0, 1)
        m.layers[0].marks.append(Mark("cor", 0, m.groups["lado"].copy()))
        out = local_refine(m, np.eye(3), [square(-2, 2)], 0.2)
        _, counts = np.unique(edgekeys(out.f), return_counts=True)
        self.assertTrue((counts == 2).all())
        self.assertGreater(len(out.f), len(m.f))
        obj = md.Manifold(md.Mesh(out.p, out.f.astype("uint32")))
        self.assertAlmostEqual(obj.volume(), 1000)
        np.testing.assert_array_equal(out.groups["lado"], np.flatnonzero(out.slots()))
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "m.rvp"
            out.save(path)
            r = Model.load(path)
            np.testing.assert_array_equal(out.groups["lado"], r.groups["lado"])
            r.refine()
            np.testing.assert_array_equal(r.groups["lado"], np.flatnonzero(r.slots()))

    def test_crossing_and_band(self):
        xy = np.array([[0, 0], [0, 2], [0, -2], [2, 0]], float)
        band = join_band(np.array([[-3, 1], [3, 1]]), np.array([[-3, -1], [3, -1]]))
        np.testing.assert_array_equal(polygon_test(xy, band), [1, 0, 0, 1])
        bow = np.array([[-3, -3], [3, 3], [-3, 3], [3, -3]])
        np.testing.assert_array_equal(polygon_test(xy[1:], bow), [1, 1, 0])
        np.testing.assert_array_equal(
            stroke_test(xy, np.array([[-3, 0], [3, 0]]), 0.2), [1, 0, 0, 1]
        )

    def test_connected_arm(self):
        # Dense cylinder including caps. A pair of circumferential loops separates only the arm band.
        obj = md.Manifold.cylinder(30, 8, 8, 64).to_mesh()
        m = Model(obj.vert_properties.copy(), obj.tri_verts.copy())
        for _ in range(3):
            m.refine()
        surface = Surface(m)
        loops = []
        for z in [7.5, 18.75]:
            coords = np.where(
                (m.p[:, 2] == z) & (np.linalg.norm(m.p[:, :2], axis=1) > 7)
            )[0]
            angle = np.arctan2(m.p[coords, 1], m.p[coords, 0])
            coords = coords[np.argsort(angle)]
            loops.append(np.r_[coords, coords[0]])
        ids = surface.regions(loops)
        c = m.p[m.f[ids]].mean(1)
        self.assertTrue(((c[:, 2] > 7.5) & (c[:, 2] < 18.75)).all())
        self.assertTrue(len(c) > 0)
        with self.assertRaises(ValueError):
            surface.regions([loops[0][:-1]])


if __name__ == "__main__":
    unittest.main()
