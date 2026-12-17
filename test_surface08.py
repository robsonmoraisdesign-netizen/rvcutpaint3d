from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
import numpy as np
from core import Mark, Layer, region_paths, split, edgekeys
from tests import box, square
from painting import Picker, conform, polygon_test
from formats import write3mf, read
from direct import update_mask, visible


def area(m, ids):
    a, b, c = m.p[m.f[ids]].astype(float).transpose(1, 0, 2)
    return np.linalg.norm(np.cross(b - a, c - a), axis=1).sum() / 2


class Surface(unittest.TestCase):
    def test_convex_arc_and_occlusion(self):
        import manifold3d as md
        from core import Model

        mesh = md.Manifold.sphere(10, 128).to_mesh()
        m = Model(mesh.vert_properties.copy(), mesh.tri_verts.copy())
        pick = Picker(m)
        v = SimpleNamespace(
            m=m, basis=lambda: np.eye(3), picker=pick, factor=lambda: 0.01
        )
        a, b = [pick.hit(np.array([x, 0]), np.eye(3))[1] for x in (-2, 2)]
        points = np.linspace(a, b, 13)
        self.assertFalse(visible(v, points).all())
        self.assertTrue(visible(v, points, 12).all())
        points[:, 2] *= -1
        self.assertFalse(visible(v, points, 12).any())

    def test_region_and_depth(self):
        m = box()
        m.base[(m.p[m.f, 2] == 5).all(1)] = 1
        m.base[(m.p[m.f, 2] == -5).all(1)] = 1
        seed = np.flatnonzero((m.p[m.f, 2] == 5).all(1))[0]
        paths, front = region_paths(m, seed, np.eye(3))
        self.assertEqual(front, 5)
        parts = split(m, paths, np.eye(4)[:3], 3, 2, front)
        np.testing.assert_allclose([p.volume() for p in parts.values()], [200, 800])
        for bad in [[], [np.full((3, 2), np.nan)]]:
            with self.assertRaises(ValueError):
                split(m, bad, np.eye(4)[:3], 1)

    def test_shared(self):
        b = np.eye(3)
        m = conform(box(), b, [np.array([[0, -6], [0, 6]])], False)
        pts = np.array([[0.0, -5, 5], [0.0, 0, 5], [0.0, 5, 5]])
        old = np.repeat(pts[:, None, :], 3, axis=1)
        new = old.copy()
        new[1, :, 0] = 2
        centers = m.p[m.f].mean(1)
        left = centers[:, 0] < 0
        m.layers = [
            Layer(
                str(i),
                i,
                origin=True,
                marks=[Mark("cor", 0, np.flatnonzero(sel).astype("i"))],
                vector=dict(kind="surface", paths=[old.copy()], closed=[False]),
            )
            for i, sel in enumerate([left, ~left])
        ]
        v = SimpleNamespace(
            m=m,
            basis=lambda: b,
            picker=Picker(m),
            loop_flags=[False],
            factor=lambda: 0.02,
        )
        out = update_mask(v, 0, 0, old, new)
        self.assertTrue(
            (out.layers[0].mask(len(out.f)) ^ out.layers[1].mask(len(out.f))).all()
        )
        np.testing.assert_allclose(out.layers[1].vector["paths"][0], new)
        np.testing.assert_allclose(m.layers[0].vector["paths"][0], old)
        front = (out.p[out.f, 2] == 5).all(1)
        self.assertAlmostEqual(area(out, front & (out.slots() == 0)), 60, places=4)

    def test_ring_export(self):
        a, b = square(-3, 3), square(-1, 1)
        m = conform(box(), np.eye(3), [a, b])
        ids = Picker(m).project(
            np.eye(3), lambda pts: polygon_test(pts, a) ^ polygon_test(pts, b)
        )
        m.layers[0].marks = [Mark("anel", 0, ids)]
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "out.3mf"
            write3mf(m, path)
            out = read(path)
        self.assertAlmostEqual(area(out, out.slots() == 1), 32, places=4)
        self.assertTrue((np.unique(edgekeys(out.f), return_counts=True)[1] == 2).all())
