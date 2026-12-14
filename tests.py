import tempfile, unittest
from pathlib import Path
from zipfile import ZipFile
import numpy as np
import manifold3d as md
from core import Model, Mark, split
from formats import read, write3mf, write_parts


def box():
    a = md.Manifold.cube([10] * 3, True).to_mesh()
    return Model(a.vert_properties.copy(), a.tri_verts.copy())


def square(a, b):
    return np.array([[a, a], [b, a], [b, b], [a, b]], float)


class Test(unittest.TestCase):
    def test_cuts(self):
        for mode, paths, volumes in [
            (
                0,
                [np.array([[-6, 2], [6, 2]]), np.array([[-6, -2], [6, -2]])],
                [400, 600],
            ),
            (1, [square(-4, 4), square(-2, 2)], [480, 520]),
            (2, [square(-6, -2), square(2, 6)], [820, 90, 90]),
            (1, [np.array([[-4, -4], [4, 4], [-4, 4], [4, -4]])], [320, 680]),
        ]:
            parts = split(box(), paths, np.eye(4)[:3], mode)
            np.testing.assert_allclose([s.volume() for s in parts.values()], volumes)
            with tempfile.TemporaryDirectory() as d:
                dest = Path(d) / "parts.zip"
                write_parts(parts, dest)
                with ZipFile(dest) as z:
                    for name in z.namelist():
                        m = read(z.extract(name, d))
                        self.assertGreater(len(m.f), 0)

    def test_masks(self):
        m = box()
        ids = m.flood(0, 10)
        self.assertEqual(len(ids), 2)
        m.layers[0].marks.append(Mark("Frente", 0, ids))
        m.refine()
        self.assertEqual(m.slots().sum(), 8)
        self.assertEqual(len(m.flood(0, 180)), 48)
        block = m.slots().astype(bool)
        self.assertEqual(len(m.flood(np.where(~block)[0][0], 180, block)), 40)

    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            m = box()
            while len(m.f) < 24000:
                m.refine()
            m.layers[0].marks.append(Mark("Cor", 0, np.arange(80, dtype="i")))
            m.layers[0].slot = 4
            for ext in (".rvp", ".3mf"):
                path = Path(d) / ("test" + ext)
                if ext == ".rvp":
                    m.save(path)
                else:
                    write3mf(m, path)
                r = read(path)
                np.testing.assert_array_equal(m.slots(), r.slots())
                np.testing.assert_array_equal(m.p, r.p)
                np.testing.assert_array_equal(m.f, r.f)


if __name__ == "__main__":
    unittest.main()
