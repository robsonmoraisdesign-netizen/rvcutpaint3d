"""Regression checks for sparse face composition and hit testing."""

from unittest import TestCase
from unittest.mock import patch

import numpy as np
from core import Layer, Mark, Model


def mesh(n):
    return Model([[0, 0, 0], [1, 0, 0], [0, 1, 0]], np.tile([0, 1, 2], (n, 1)))


def reference(layer, n):
    mask = np.zeros(n, bool)
    for mark in layer.marks:
        if mark.op == 2:
            mask[mark.ids] ^= True
        else:
            mask[mark.ids] = mark.op == 0
    return mask


class SparseLayers(TestCase):
    def test_ordered_marks_and_inverted_duplicates(self):
        layer = Layer(
            "misto",
            2,
            visible=False,
            filled=False,
            marks=[
                Mark("adicionar", 0, np.array([5, 3, 7, 0, 3])),
                Mark("apagar", 1, np.array([0, 3])),
                Mark("inverter", 2, np.array([5, 0, 9, 9])),
                Mark("inverter de novo", 2, np.array([4, 5])),
            ],
        )
        expected = reference(layer, 12)
        np.testing.assert_array_equal(layer.mask(12), expected)
        with patch("core.np.zeros", side_effect=AssertionError("full mask")):
            self.assertEqual([layer.contains(i) for i in range(12)], expected.tolist())

    def test_many_single_marks_skip_masks(self):
        m = mesh(100_000)
        m.layers = [
            Layer(str(i), 2, marks=[Mark("paint", 0, [i])]) for i in range(1000)
        ]
        m.layers.append(
            Layer("more", 3, marks=[Mark("paint", 0, [1]), Mark("paint", 0, [2])])
        )
        with patch("core.np.zeros", side_effect=AssertionError("full mask")):
            slots = m.slots()
        self.assertEqual(np.count_nonzero(slots), 1000)
        self.assertEqual(slots[:4].tolist(), [2, 3, 3, 2])
        self.assertFalse(np.any(m.base))

    def test_random_reference_and_shared_scratch(self):
        rng = np.random.default_rng(507)
        for n in [128, 10000]:
            m = mesh(n)
            m.layers = []
            m.base[:] = rng.integers(6, size=n)
            expected = m.base.copy()
            for j in range(80):
                marks = [
                    Mark(
                        "random",
                        int(rng.integers(3)),
                        rng.integers(n, size=rng.integers(40)),
                    )
                    for _ in range(j % 7)
                ]
                layer = Layer(
                    "camada",
                    j % 6,
                    visible=bool(j % 8),
                    filled=bool(j % 5),
                    under=[Mark("under", 4, rng.integers(n, size=7))],
                    marks=marks,
                )
                m.layers.append(layer)
                mask = reference(layer, n)
                np.testing.assert_array_equal(layer.mask(n), mask)
                for face in rng.integers(n, size=20):
                    self.assertEqual(layer.contains(face), mask[face])
                if layer.visible and layer.filled:
                    expected[layer.under[0].ids] = 4
                    expected[mask] = layer.slot
            with patch("core.np.zeros", wraps=np.zeros) as alloc:
                actual = m.slots()
            self.assertEqual(alloc.call_count, 1)
            np.testing.assert_array_equal(actual, expected)

    def test_refinement_keeps_binary_search_valid(self):
        m = mesh(20)
        layer = m.layers[0]
        layer.marks = [Mark("flood order", 0, np.array([12, 1, 3, 7, 7]))]
        before = m.slots()
        m.refine()
        self.assertEqual(
            [layer.contains(i) for i in range(80)], before.repeat(4).tolist()
        )
