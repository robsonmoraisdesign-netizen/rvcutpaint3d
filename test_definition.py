"""Physical paint resolution and topology regressions."""
import unittest
import numpy as np
import manifold3d as md
from core import Model, edgekeys, Mark
from painting import (align_boundary, local_refine, polygon_test, brush_paths,
                      curve_steps, Picker, refine_stroke, inside_paths)
from tests import box, square


def error(m, mask, center, radius):
    # Interior boundary of the front surface, in model millimetres.
    faces = m.f[(m.p[m.f, 2] == 5).all(1)]
    flags = mask(m.p[faces, :2].mean(1))
    keys, counts = np.unique(edgekeys(faces[flags]), return_counts=True)
    border = keys[counts == 1]
    verts = np.unique(np.r_[border >> 32, border & 0xffffffff])
    return np.abs(np.linalg.norm(m.p[verts, :2] - center, axis=1) - radius).max()


class DefinitionTests(unittest.TestCase):
    def check_solid(self, m):
        _, counts = np.unique(edgekeys(m.f), return_counts=True)
        self.assertTrue((counts == 2).all())
        solid = md.Manifold(md.Mesh(m.p, m.f.astype("I")))
        self.assertEqual(solid.status(), md.Error.NoError)
        self.assertAlmostEqual(solid.volume(), 1000, places=4)

    def test_round_boundary(self):
        center = np.array([.271, -.39])
        ring = brush_paths([center], 2, .05)[0]
        mask = lambda uv: polygon_test(uv, ring)
        m = box()
        m.groups["all"] = np.arange(len(m.f))
        m.layers[0].marks.append(Mark("cor", 0, m.groups["all"]))
        base = local_refine(m, np.eye(3), [ring], .05)
        out = align_boundary(base, np.eye(3), mask)
        self.check_solid(out)
        np.testing.assert_array_equal(out.groups["all"], np.arange(len(out.f)))
        np.testing.assert_array_equal(out.groups["all"], np.flatnonzero(out.slots()))
        before, after = [error(item, mask, center, 2) for item in (base, out)]
        print("Desvio radial máximo (mm)", before, after)
        self.assertLess(after, before * .5)

    def test_coincident_edges(self):
        for offset in [0, .00001, .123]:
            ring = square(-2.5, 2.5) + offset
            m = local_refine(box(), np.eye(3), [ring], .1)
            self.check_solid(align_boundary(m, np.eye(3), lambda uv: polygon_test(uv, ring)))

    def test_small_feature(self):
        m = box()
        m = Model(m.p * 10, m.f.copy())
        ring = square(.13, .73)
        mask = lambda uv: polygon_test(uv, ring)
        m = local_refine(m, np.eye(3), [ring], .05)
        m = align_boundary(m, np.eye(3), mask)
        ids = Picker(m).project(np.eye(3), mask)
        tri = m.p[m.f[ids]].astype(float)
        self.assertTrue((tri[:, :, 2] == 50).all())
        a, b, c = tri.transpose(1, 0, 2)
        area = np.linalg.norm(np.cross(b-a, c-a), axis=1).sum()/2
        print("Área pintada (mm²)", area)
        self.assertAlmostEqual(area, .36, delta=.003)

    def test_brush_reversal(self):
        path = np.array([[-2., 0], [2., .6], [-2., 0]])
        rings = brush_paths(path, .2, .05)
        m = refine_stroke(box(), np.eye(3), path, .2, .05)
        m = align_boundary(m, np.eye(3), lambda uv: inside_paths(uv, rings))
        self.check_solid(m)

    def test_cubic_density(self):
        points = np.array([[[0., 0], [0, 0], [1, 4]], [[3, 0], [2, 4], [3, 0]]])
        self.assertGreater(curve_steps(points, .0025), curve_steps(points, .03))
        self.assertGreater(curve_steps(points * 10, .0025), curve_steps(points, .0025))


if __name__ == "__main__":
    unittest.main()
