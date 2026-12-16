"""Local edits must preserve global topology, layer ordering and selection."""

import unittest
from time import perf_counter
from unittest.mock import patch

import numpy as np

from core import Layer, Mark, edgekeys
from painting import Picker, refine_stroke, stroke_test
from tests import box


class LocalEditTests(unittest.TestCase):
    def test_projection_limits_are_inclusive(self):
        m = box()
        for _ in range(4):
            m.refine()
        picker = Picker(m)
        basis = np.eye(3)
        for through in (True, False):
            all_ids = picker.project(basis, lambda q: np.ones(len(q), bool), through)
            uv = picker.centers[all_ids] @ (basis[:, :2].astype("f") / picker.scale)
            low = uv[len(uv) // 3]
            high = uv.max(0)
            expected = all_ids[(uv >= low).all(1)]
            seen = []

            def only_in_bounds(points, low=low, high=high, seen=seen):
                self.assertTrue(((points >= low) & (points <= high)).all())
                seen.append(len(points))
                return np.ones(len(points), bool)

            actual = picker.project(basis, only_in_bounds, through, bounds=(low, high))
            np.testing.assert_array_equal(actual, expected)
            self.assertLess(sum(seen), len(m.f))

        def fail(_):
            self.fail("An empty bounding box should skip the mask entirely")

        self.assertFalse(picker.project(basis, fail, bounds=([10, 10], [11, 11])).size)
        with self.assertRaises(ValueError):
            picker.project(basis, fail, bounds=([1, 0], [0, 0]))

    def test_local_edges_and_reference_result(self):
        m = box()
        for _ in range(5):
            m.refine()
        m.native = True
        m.folders = ["grupo"]
        m.base = (np.arange(len(m.f), dtype="i") % 3).astype("B")
        m.layers[0].folder = "grupo"
        m.layers[0].origin = True
        m.layers[0].vector = {"kind": "surface", "paths": [], "closed": []}
        m.layers[0].marks = [
            Mark("adicionar", 0, np.arange(0, len(m.f), 3)),
            Mark("subtrair", 1, np.arange(0, len(m.f), 9)),
        ]
        m.layers[0].under = [Mark("cor vizinha", 3, np.arange(0, len(m.f), 5))]
        m.groups["borda"] = np.arange(0, len(m.f), 7)
        m.groups["sem ordem"] = np.array([5, 12, 5, 2])
        m.groups["vazio"] = np.empty(0, dtype="i")
        before = m.slots()
        basis, _ = np.linalg.qr(np.random.default_rng(42).normal(size=(3, 3)))
        path = [[0.1, 0.2], [0.35, 0.33]]
        with patch("painting.edgekeys", wraps=edgekeys) as work:
            out = refine_stroke(m, basis, path, 0.4, 0.045)
        self.assertGreater(len(out.f), len(m.f))
        self.assertLess(max(len(c.args[0]) for c in work.call_args_list), len(m.f))
        with patch(
            "painting._local_faces", return_value=np.arange(len(m.f), dtype="i")
        ):
            reference = refine_stroke(m, basis, path, 0.4, 0.045)
        np.testing.assert_array_equal(out.p, reference.p)
        np.testing.assert_array_equal(out.f, reference.f)
        np.testing.assert_array_equal(out.base, reference.base)
        np.testing.assert_array_equal(out.slots(), reference.slots())
        np.testing.assert_array_equal(out.groups["borda"], reference.groups["borda"])
        self.assertFalse(out.groups["vazio"].size)
        self.assertTrue((np.diff(out.groups["sem ordem"]) > 0).all())
        np.testing.assert_array_equal(m.slots(), before)
        self.assertEqual(m.layers[0].vector, out.layers[0].vector)
        self.assertEqual(m.folders, out.folders)
        self.assertTrue(out.native and out.layers[0].origin)
        self.assertTrue((np.unique(edgekeys(out.f), return_counts=True)[1] == 2).all())


def benchmark(path):
    """Optional benchmark on a local model. Omit loading and rendering time."""
    from formats import read

    m = read(path)
    m.layers = [
        Layer(
            str(k),
            int(k),
            marks=[Mark("cor", 0, np.flatnonzero(m.base == k).astype("i"))],
        )
        for k in np.unique(m.base)
    ]
    b = np.eye(3)
    ps = (
        np.array([[-3.0, 0.0], [2.0, 2.0], [4.0, 1.0]])
        + (m.p[m.f[min(10000, len(m.f) - 1)]].mean(0) - m.center)[:2]
    )
    t = perf_counter()
    out = refine_stroke(m, b, ps, 1, 0.08)
    print(len(m.f), "→", len(out.f), "faces em", round(perf_counter() - t, 3), "s")
    picker = Picker(out)
    expected = picker.project(b, lambda xy: stroke_test(xy, ps, 1))
    for bounds in (None, (ps.min(0) - 1, ps.max(0) + 1)):
        times = []
        for _ in range(5):
            t = perf_counter()
            ids = picker.project(b, lambda xy: stroke_test(xy, ps, 1), bounds=bounds)
            times.append(perf_counter() - t)
            np.testing.assert_array_equal(ids, expected)
        print(
            "Projeção",
            "local" if bounds is not None else "completa",
            len(ids),
            "faces",
            round(np.median(times) * 1000, 2),
            "ms",
        )


if __name__ == "__main__":
    import sys

    if len(sys.argv) == 2:
        benchmark(sys.argv[1])
    else:
        unittest.main()
