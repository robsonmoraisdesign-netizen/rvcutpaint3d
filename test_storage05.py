"""Round trips for folders, stroke-only layers and surface Bézier documents."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import numpy as np
from core import Layer, Mark, Model
from tests import box


def surface():
    return {
        "kind": "surface",
        "paths": [
            np.arange(18).reshape(2, 3, 3) / 3,
            (np.arange(27).reshape(3, 3, 3) / 7).tolist(),
        ],
        "closed": [False, True],
    }


class Storage05(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / "curvas.rvp"
        self.m = box()
        self.m.native = True
        self.m.folders = ["Vazia", "Peça ①"]
        self.m.layers = [
            Layer(
                "Curvas",
                2,
                marks=[Mark("Pintura", 0, np.array([0, 1]))],
                vector=surface(),
                under=[Mark("Fundo", 3, np.array([2]))],
                folder="Peça ①",
                filled=False,
                origin=True,
            ),
            Layer("Sem contorno", 1, vector=dict(kind="surface", paths=[], closed=[])),
        ]

    def test_folders_and_open_and_closed_paths(self):
        self.m.save(self.path)
        loaded = Model.load(self.path)
        self.assertEqual(loaded.folders, self.m.folders)
        curves, empty = loaded.layers
        self.assertEqual(curves.folder, "Peça ①")
        self.assertEqual(empty.folder, "")
        self.assertEqual(empty.vector, self.m.layers[1].vector)
        self.assertFalse(curves.filled)
        self.assertTrue(empty.filled)
        self.assertTrue(loaded.native)
        self.assertTrue(curves.origin)
        self.assertFalse(empty.origin)
        self.assertEqual(curves.vector["closed"], [False, True])
        self.assertEqual(len(curves.vector["paths"]), 2)
        for original, saved in zip(
            self.m.layers[0].vector["paths"], curves.vector["paths"]
        ):
            np.testing.assert_array_equal(original, saved)
        np.testing.assert_array_equal(loaded.slots(), loaded.base)
        curves.filled = True
        np.testing.assert_array_equal(loaded.slots()[:3], [2, 2, 3])
        curves.visible = False
        np.testing.assert_array_equal(loaded.slots(), loaded.base)

    def test_old_project_without_folder_metadata(self):
        m = box()
        ring = np.arange(18).reshape(3, 3, 2).tolist()
        doc = dict(
            basis=np.eye(3).tolist(),
            pan=[0, 0],
            size=[50, 60],
            step=1,
            paths=[ring],
            source=[ring],
        )
        m.layers[0].vector = doc
        m.save(self.path)
        with np.load(self.path, allow_pickle=False) as z:
            data = {
                k: z[k]
                for k in z.files
                if k not in ("native", "folders", "layer_options")
            }
        with self.path.open("wb") as f:
            np.savez(f, **data)
        loaded = Model.load(self.path)
        self.assertEqual(loaded.layers[0].vector, doc)
        self.assertEqual(loaded.folders, [])
        self.assertFalse(loaded.native)
        self.assertFalse(loaded.layers[0].origin)
        self.assertEqual(loaded.layers[0].folder, "")
        self.assertTrue(loaded.layers[0].filled)

    def test_invalid_data_on_read(self):
        self.m.save(self.path)
        with np.load(self.path, allow_pickle=False) as z:
            data = {k: z[k] for k in z.files}
        for name, value in [
            ("folders", json.dumps(["A", "A"])),
            ("folders", json.dumps(["A", "B"])),
            ("layer_options", json.dumps([["", 0, True], ["", True, False]])),
            ("layer_options", json.dumps([["", False, 1], ["", True, False]])),
            ("native", "1"),
            ("nodes_0", np.full((5, 3, 3), np.inf)),
            ("nodes_0", np.zeros((5, 3, 2))),
            ("lengths_0", np.array([1, 4])),
            ("lengths_0", np.array([3, 3])),
            ("closed_0", np.array([1, 0])),
            ("closed_0", np.array([True])),
        ]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                with self.path.open("wb") as f:
                    np.savez(f, **{**data, name: value})
                Model.load(self.path)

    def test_invalid_data_cannot_replace_good_file(self):
        self.m.save(self.path)
        saved = self.path.read_bytes()
        for doc in [
            dict(surface(), paths=[np.zeros((1, 3, 3))], closed=[True]),
            dict(surface(), paths=[np.zeros((2, 3, 2))], closed=[False]),
            dict(surface(), closed=[True, 0]),
            dict(surface(), closed=[]),
            dict(surface(), paths=[np.full((2, 3, 3), np.nan)], closed=[True]),
        ]:
            self.m.layers[0].vector = doc
            with self.assertRaises(ValueError):
                self.m.save(self.path)
            self.assertEqual(self.path.read_bytes(), saved)

    def test_project_budget_across_layers(self):
        self.m.layers[1].vector = surface()
        self.m.save(self.path)
        with patch("core.MAX_SURFACE_NODES", 9):
            with self.assertRaises(ValueError):
                self.m.save(self.path)
            with self.assertRaises(ValueError):
                Model.load(self.path)


if __name__ == "__main__":
    unittest.main()
