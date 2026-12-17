"""Cross-check the visible ink, topology and binary STL exports."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from zipfile import ZipFile

import numpy as np

from core import split, edgekeys
from formats import write_parts
from main import demo
from painting import brush_paths, conform, inside_paths, Picker
from tests import box, square


class Stroke09(TestCase):
    def test_disk_and_ring(self):
        disk = brush_paths([[0, 0]], 1, .02)
        ring = brush_paths(np.vstack([square(-2, 2), [-2, -2]]), 1, .02)
        pts = np.array([[0, 0], [.95, 0], [2, 1], [3.1, 1]])
        np.testing.assert_array_equal(inside_paths(pts, disk), [1, 1, 0, 0])
        np.testing.assert_array_equal(inside_paths(pts, ring), [0, 0, 1, 0])

    def test_demo_vase(self):
        m = demo()
        b = np.array([[1., 0, 0], [0, 0, -1], [0, 1, 0]])
        t = np.linspace(-1.6, 1.6, 60)
        path = np.column_stack([6*np.sin(t), 10-4*np.cos(t)])
        paths = brush_paths(path, 2, .05)
        out = conform(m, b, paths)
        picker = Picker(out)
        ids = picker.project(b, lambda uv: inside_paths(uv, paths))
        self.assertLess(len(out.f)-len(m.f), 10000)
        self.assertTrue((np.unique(edgekeys(out.f), return_counts=True)[1] == 2).all())
        ink = np.zeros(len(out.f), bool)
        ink[ids] = True
        for pt in path:
            self.assertTrue(ink[picker.hit(pt, b)[0]])
        self.assertTrue((out.p[out.f[ids], 1] < 0).all())

    def test_all_stl_exports(self):
        band = [np.array([[-6., y], [6., y]]) for y in (-1, 1)]
        for mode, paths in enumerate([band, [square(-3, 3), square(-1, 1)],
                                      [square(-6, -1), square(1, 6)], [square(-5, 5)]]):
            with self.subTest(mode=mode), TemporaryDirectory() as d:
                parts = split(box(), paths, np.eye(4)[:3], mode, 2 if mode == 3 else None)
                file = Path(d) / "parts.zip"
                write_parts(parts, file)
                with ZipFile(file) as z:
                    self.assertEqual(len(z.namelist()), 3 if mode == 2 else 2)
                    for name, solid in parts.items():
                        data = z.read(name+".stl")
                        self.assertEqual(len(data), 84 + 50*solid.num_tri())
                        self.assertEqual(int.from_bytes(data[80:84], "little"), solid.num_tri())
