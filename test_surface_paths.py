"""World-space boundaries for closed, open and branched 3D meshes."""

import json
import unittest

import manifold3d as md
import numpy as np

from core import Model
from surface_paths import extract, extract_all
from tests import box


class SurfacePathsTests(unittest.TestCase):
    def test_cube_opposite_sides_and_simplification(self):
        m = box()
        for _ in range(4):
            m.refine()
        z = m.p[m.f, 2].mean(1)
        m.base[np.abs(z) == 5] = 2
        old = m.slots()
        doc = extract(m, old == 2)
        self.assertEqual(doc["kind"], "surface")
        self.assertEqual(doc["closed"], [True, True])
        self.assertEqual(doc, json.loads(json.dumps(doc, allow_nan=False)))
        xyz = np.asarray(doc["paths"])
        self.assertEqual(xyz.shape, (2, 4, 3, 3))
        self.assertEqual(set(xyz[:, 0, 0, 2]), {-5, 5})
        np.testing.assert_array_equal(xyz[:, :, 0], xyz[:, :, 1])
        np.testing.assert_array_equal(xyz[:, :, 0], xyz[:, :, 2])
        np.testing.assert_array_equal(old, m.slots())
        self.assertEqual(extract_all(m), {0: doc, 2: doc})
        self.assertEqual(extract_all(m, [2]), {2: doc})
        self.assertEqual(extract(m, old == 1)["paths"], [])
        self.assertEqual(extract(m, old != 1)["paths"], [])
        with self.assertRaises(ValueError):
            extract(m, old[:3] == 1)

    def test_band_around_cylinder(self):
        obj = md.Manifold.cylinder(30, 8, 8, 128).to_mesh()
        m = Model(obj.vert_properties.copy(), obj.tri_verts.copy())
        m.refine()
        m.refine()
        z = m.p[m.f, 2].mean(1)
        doc = extract(m, (z > 7.5) & (z < 22.5))
        self.assertEqual(doc["closed"], [True, True])
        levels = set()
        for path in doc["paths"]:
            a, i, o = np.asarray(path).transpose(1, 0, 2)
            levels.add(a[0, 2])
            self.assertTrue((a[:, 2] == a[0, 2]).all())
            np.testing.assert_allclose(np.linalg.norm(a[:, :2], axis=1), 8, atol=0.01)
            self.assertTrue((np.linalg.norm(o - a, axis=1) > 0).all())
            np.testing.assert_allclose(a - i, o - a, atol=1e-7)
        self.assertEqual(levels, {7.5, 22.5})

    def test_open_interface_and_mesh_rim(self):
        m = Model(
            [[0, 0, 1], [1, 0, 1], [1, 1, 1], [0, 1, 1]],
            [[0, 1, 2], [0, 2, 3]],
        )
        self.assertEqual(extract(m, [True, True])["closed"], [True])
        doc = extract(m, [True, False])
        self.assertEqual(doc["closed"], [False, False])
        self.assertEqual(list(map(len, doc["paths"])), [2, 3])
        self.assertEqual(
            {tuple(node[0]) for node in doc["paths"][0]}, {(0, 0, 1), (1, 1, 1)}
        )

    def test_four_incident_faces(self):
        # Both colours own two of the four triangles meeting at the central edge.
        m = Model(
            [[0, 0, 0], [0, 0, 1], [0, 1, 0], [1, 0, 0], [0, -1, 0], [-1, 0, 0]],
            [[0, 1, 2], [1, 0, 3], [0, 1, 4], [1, 0, 5]],
            [0, 0, 1, 1],
        )
        for doc in extract_all(m).values():
            self.assertFalse(doc["closed"][0])
            self.assertEqual(
                {tuple(node[0]) for node in doc["paths"][0]}, {(0, 0, 0), (0, 0, 1)}
            )


if __name__ == "__main__":
    unittest.main()
