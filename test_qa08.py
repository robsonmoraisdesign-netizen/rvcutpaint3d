"""Independent regression checks for paint ownership, persistence and cut alignment."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

import manifold3d as md
import numpy as np

from core import Layer, Mark, Model, edgekeys, split
from formats import write_parts


def block():
    mesh = md.Manifold.cube([12, 8, 6], True).translate([30, -17, 4]).to_mesh()
    return Model(mesh.vert_properties.copy(), mesh.tri_verts.copy())


class IndependentQA(unittest.TestCase):
    def test_band_orientations_and_exported_alignment(self):
        m = block()
        before = (m.p.copy(), m.f.copy(), m.slots())
        frame = np.column_stack((np.eye(3), m.center))
        lower = np.array([[-7.0, -2.0], [7.0, -2.0]])
        upper = np.array([[-7.0, 1.0], [7.0, 1.0]])
        for second in (upper, upper[::-1].copy()):
            with self.subTest(second=second.tolist()), TemporaryDirectory() as root:
                parts = split(m, [lower, second], frame, 0)
                self.assertEqual(len(parts), 2)
                self.assertAlmostEqual(sum(p.volume() for p in parts.values()), 576.0)
                for part in parts.values():
                    self.assertEqual(part.status(), md.Error.NoError)
                    self.assertGreater(part.volume(), 0.0)
                self.assertAlmostEqual(parts["recorte"].volume(), 216.0)
                path = Path(root) / "cut.zip"
                write_parts(parts, path)
                with ZipFile(path) as z:
                    self.assertIsNone(z.testzip())
                    data = z.read("recorte.stl")
                    count = int.from_bytes(data[80:84], "little")
                    self.assertEqual(len(data), 84 + 50 * count)
                    vertices = np.ndarray((count, 3, 3), "<f4", data, 96, (50, 12, 4))
                    np.testing.assert_allclose(vertices.min((0, 1)), [24, -19, 1])
                    np.testing.assert_allclose(vertices.max((0, 1)), [36, -16, 7])
                for expected, actual in zip(before, (m.p, m.f, m.slots())):
                    np.testing.assert_array_equal(expected, actual)

    def test_reject_empty_cut_without_mutation(self):
        m = block()
        m.layers[0].marks = [Mark("face", 0, np.array([1, 3], "i"))]
        before = m.slots()
        outside = np.array([[7.0, 0.0], [12.0, 0.0], [7.0, 4.0]])
        with self.assertRaises(ValueError):
            split(m, [outside], np.column_stack((np.eye(3), m.center)), 1)
        np.testing.assert_array_equal(before, m.slots())

    def test_paint_partition_after_refine_and_reopen(self):
        m = block()
        a = np.arange(0, len(m.f), 2, dtype="i")
        b = a + 1
        border = np.repeat(m.p[m.f[0, :2], None, :], 3, axis=1)
        m.layers = [
            Layer(
                f"região {i}",
                i,
                marks=[Mark("parte", 0, ids)],
                vector=dict(kind="surface", paths=[path.tolist()], closed=[False]),
                origin=True,
            )
            for i, (ids, path) in enumerate(((a, border), (b, border[::-1])))
        ]
        m.layers.append(Layer("esboço", 2, filled=False, marks=[Mark("área", 0, a)]))
        m.groups["pares"] = a
        before = m.slots()
        m.refine()
        with TemporaryDirectory() as root:
            path = Path(root) / "paint.rvp"
            m.save(path)
            restored = Model.load(path)
        np.testing.assert_array_equal(restored.slots(), before.repeat(4))
        left, right, sketch = restored.layers
        self.assertFalse(sketch.filled)
        n = len(restored.f)
        self.assertTrue(np.all(left.mask(n) ^ right.mask(n)))
        np.testing.assert_array_equal(
            restored.groups["pares"], np.flatnonzero(left.mask(n))
        )
        np.testing.assert_array_equal(
            left.vector["paths"][0], right.vector["paths"][0][::-1]
        )
        self.assertTrue(
            np.all(np.unique(edgekeys(restored.f), return_counts=True)[1] == 2)
        )

    def test_nonfinite_node_cannot_replace_existing_project(self):
        m = block()
        with TemporaryDirectory() as root:
            path = Path(root) / "initial.rvp"
            m.save(path)
            before = path.read_bytes()
            data = np.zeros((2, 3, 3))
            data[0, 0, 0] = np.nan
            m.layers[0].vector = dict(kind="surface", paths=[data], closed=[False])
            with self.assertRaises(ValueError):
                m.save(path)
            self.assertEqual(path.read_bytes(), before)


class PaintBoundaryQA(unittest.TestCase):
    def assert_closed(self, m):
        counts = np.unique(edgekeys(m.f), return_counts=True)[1]
        self.assertTrue(
            (counts == 2).all(), "Aresta aberta ou compartilhada em excesso"
        )
        t = m.p[m.f].astype(float)
        area = (
            np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1) / 2
        )
        self.assertTrue((area > 0).all())
        self.assertAlmostEqual(area.sum(), 432.0, delta=0.0003)
        self.assertAlmostEqual(
            np.einsum("ij,ij->", t[:, 0], np.cross(t[:, 1], t[:, 2])) / 6,
            576.0,
            delta=0.0003,
        )
        return area

    def test_projected_paint_and_group_ownership(self):
        from painting import Picker, conform

        for x, y, w, h in ((-1.7, -1.1, 4.3, 2.5), (2.1, 2.5, 0.3, 0.4)):
            with self.subTest(rect=(x, y, w, h)):
                m = block()
                top = np.flatnonzero((m.p[m.f, 2] == 7).all(1)).astype("i")
                m.groups["top"] = top
                m.layers[0].marks = [Mark("Topo", 0, top)]
                xy = np.array([[x, y], [x + w, y], [x + w, y + h], [x, y + h]])
                out = conform(m, np.eye(3), [xy])
                area = self.assert_closed(out)
                self.assertEqual(len(m.f), 12)
                np.testing.assert_array_equal(m.groups["top"], top)
                front = (out.p[out.f, 2] == 7).all(1)
                np.testing.assert_array_equal(out.slots(), front)
                np.testing.assert_array_equal(
                    np.sort(out.groups["top"]), np.flatnonzero(front)
                )
                picked = Picker(out).project(
                    np.eye(3), lambda uv: ((uv > [x, y]) & (uv < [x + w, y + h])).all(1)
                )
                self.assertTrue(front[picked].all())
                self.assertAlmostEqual(area[picked].sum(), w * h, delta=0.0001)

    def test_open_divider_follows_diagonal_without_cracks(self):
        from painting import conform

        m = block()
        curve = np.array([[-7.0, -1.5], [7.0, 2.0]])
        out = conform(m, np.eye(3), [curve], closed=False)
        self.assert_closed(out)
        t = out.p[out.f].astype(float) - m.center
        top = t[(t[:, :, 2] == 3.0).all(1)]
        signed = top[:, :, 1] - 0.25 * top[:, :, 0] - 0.25
        self.assertFalse(((signed.max(1) > 1e-5) & (signed.min(1) < -1e-5)).any())


if __name__ == "__main__":
    unittest.main()
