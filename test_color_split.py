"""Regressions for the automatic plate generator."""

import unittest

import manifold3d as md
import numpy as np

from color_split import separate_colors
from core import Model
from tests import box


class SeparateColors(unittest.TestCase):
    def test_painted_cube_and_hidden_color(self):
        m = box()
        z = m.p[m.f, 2]
        top = np.flatnonzero((z == 5).all(1))
        m.base[top[0]] = 1
        m.base[(z == -5).all(1)] = 2
        before = m.base.copy()
        parts, slots = separate_colors(m, np.eye(3))
        self.assertEqual(set(slots.values()), {0, 1})
        for part in parts.values():
            self.assertAlmostEqual(part.volume(), 500, places=4)
            self.assertEqual(part.status(), md.Error.NoError)
        np.testing.assert_array_equal(m.base, before)
        with self.assertRaisesRegex(ValueError, "uma cor visível"):
            separate_colors(m, np.diag([1., -1., -1.]))

    def test_occluded_bodies_keep_own_color(self):
        cube = box()
        m = Model(np.vstack([cube.p + [10, 20, 15*i] for i in range(3)]),
                  np.vstack([cube.f + len(cube.p)*i for i in range(3)]),
                  np.repeat([0, 1, 0], len(cube.f)))
        parts, slots = separate_colors(m, np.eye(3))
        self.assertEqual(len(parts), 2)
        by_slot = {slots[k]: v for k, v in parts.items()}
        np.testing.assert_allclose(by_slot[1].bounding_box(), [5, 15, 10, 15, 25, 20])
        self.assertAlmostEqual(by_slot[0].volume(), 2000, places=4)
        self.assertEqual(len(by_slot[0].decompose()), 2)

    def test_demo_conserves_volume(self):
        from main import demo

        m = demo()
        parts, slots = separate_colors(m, np.array([[1., 0, 0], [0, 0, -1], [0, 1, 0]]))
        self.assertEqual(set(slots.values()), {0, 3, 4, 5})
        self.assertAlmostEqual(sum(p.volume() for p in parts.values()), 21184.674, places=2)

    def test_guardrails(self):
        m = box()
        with self.assertRaisesRegex(ValueError, "duas cores"):
            separate_colors(m, np.eye(3))
        for basis in [np.eye(2), np.diag([-1., 1., 1.]), np.full((3, 3), np.nan)]:
            with self.assertRaises(ValueError):
                separate_colors(m, basis)
        m.f = m.f[:-1]
        m.base = m.base[:-1]
        m.base[0] = 2
        with self.assertRaisesRegex(ValueError, "fechados"):
            separate_colors(m, np.eye(3))
