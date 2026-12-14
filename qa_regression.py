"""Independent offline checks for RV PaintCut 3D. Run python -m unittest qa_regression."""

import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

import numpy as np

from core import Layer, Mark, Model
from formats import read3mf, write3mf, write_parts
from painting import Picker, polygon_test
from tests import box


class ProjectChecks(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)

    def test_marks_are_checked_even_in_hidden_layers(self):
        path = self.home / "plano.rvp"
        for name, ids, op, shown in [
            ("negative", [-1], 0, True),
            ("outside", [12], 0, False),
            ("fraction", [0.5], 0, False),
            ("operation", [2], 4, True),
        ]:
            with self.subTest(name=name):
                model = box()
                model.layers = [
                    Layer("teste", 1, shown, [Mark(name, op, np.array(ids))])
                ]
                with self.assertRaises(ValueError):
                    model.save(path)
                    Model.load(path)

    def test_preserve_last_project_on_write_failure(self):
        model = box()
        path = self.home / "modelo.rvp"
        model.save(path)
        previous = path.read_bytes()
        with patch.object(
            np, "savez_compressed", side_effect=OSError("Falha simulada")
        ):
            with self.assertRaises(OSError):
                model.save(path)
        self.assertTrue(
            previous == path.read_bytes(),
            "A gravação interrompida perdeu o RVP anterior.",
        )
        self.assertEqual(list(self.home.iterdir()), [path])

    def test_preserve_previous_3mf_on_error(self):
        path = self.home / "modelo.3mf"
        model = box()
        write3mf(model, path)
        previous = path.read_bytes()
        with patch.object(ZipFile, "writestr", side_effect=OSError("Falha simulada")):
            with self.assertRaises(OSError):
                write3mf(model, path)
        self.assertTrue(
            previous == path.read_bytes(),
            "A gravação interrompida perdeu o 3MF anterior.",
        )
        self.assertEqual(list(self.home.iterdir()), [path])

    def test_preserve_previous_zip_on_error(self):
        class Part:
            def to_mesh(self):
                raise ValueError("Não foi possível converter a peça")

        path = self.home / "pecas.zip"
        with ZipFile(path, "w") as z:
            z.writestr("antiga.stl", b"indicador")
        previous = path.read_bytes()
        with self.assertRaises(ValueError):
            write_parts({"peca": Part()}, path)
        self.assertTrue(
            previous == path.read_bytes(),
            "A conversão interrompida perdeu o ZIP anterior.",
        )
        self.assertEqual(list(self.home.iterdir()), [path])

    def test_ordered_layers_and_reusable_groups(self):
        m = box()
        m.layers = [
            Layer(
                "azul",
                1,
                True,
                [
                    Mark("A", 0, np.array([0, 1, 2, 3])),
                    Mark("B", 1, np.array([0, 1])),
                    Mark("C", 2, np.array([1, 2])),
                ],
            ),
            Layer("verde", 2, True, [Mark("D", 0, np.array([3]))]),
            Layer("invisível", 3, False, [Mark("E", 0, np.array([1, 3]))]),
        ]
        m.groups["Área do braço"] = np.flatnonzero(m.layers[0].mask(len(m.f)))
        path = self.home / "ação com espaços.rvp"
        m.save(path)
        loaded = Model.load(path)
        np.testing.assert_array_equal(loaded.slots()[:4], [0, 1, 0, 2])
        np.testing.assert_array_equal(loaded.groups["Área do braço"], [1, 3])
        loaded.layers[1].visible = False
        np.testing.assert_array_equal(loaded.slots()[:4], [0, 1, 0, 1])


def assembly(last=2):
    def obj(i, c):
        return f'<object id="{i}"><mesh><vertices><vertex x="0" y="0" z="0"/><vertex x="1" y="0" z="0"/><vertex x="0" y="1" z="0"/></vertices><triangles><triangle v1="0" v2="1" v3="{c}"/></triangles></mesh></object>'

    xml = f'<model unit="inch"><resources>{obj(1, last)}{obj(2, 2)}</resources><build><item objectid="1"/><item objectid="2" transform="-1 0 0 0 1 0 0 0 1 3 0 0"/></build></model>'
    buf = io.BytesIO()
    with ZipFile(buf, "w") as z:
        z.writestr("3D/3dmodel.model", xml)
    with ZipFile(buf) as z:
        return read3mf(z)


class GeometryChecks(unittest.TestCase):
    def test_object_indices_are_local(self):
        with self.assertRaises(ValueError):
            assembly(3)

    def test_mirrored_inch_assembly(self):
        m = assembly()
        np.testing.assert_allclose(m.p[[1, 3, 4], 0], [25.4, 76.2, 50.8], rtol=1e-6)
        tri = m.p[m.f]
        self.assertTrue(
            (np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])[:, 2] > 0).all()
        )

    def test_mask_invariant_to_winding_and_translation(self):
        rng = np.random.default_rng(9146)
        points = rng.uniform(-2, 2, (300, 2))
        shape = np.array([[-1, 0], [0, 1], [1, 0], [0, -1]])
        inside = np.abs(points).sum(axis=1) < 1
        for delta in [0, 456.3, -731.1]:
            for poly in (shape, shape[::-1]):
                np.testing.assert_array_equal(
                    polygon_test(points + delta, poly + delta), inside
                )

    def test_front_selection_for_six_views_far_from_origin(self):
        m = box()
        m = Model(m.p + [1000, -350, 545], m.f)
        for _ in range(3):
            m.refine()
        picker = Picker(m)
        centroids = m.p[m.f].mean(axis=1) - m.center
        for i in range(3):
            for sign in [-1, 1]:
                frame = np.roll(np.eye(3), i + 1, axis=0)
                frame[:, 2] *= sign
                frame[:, 0] *= sign
                ids = picker.project(frame, lambda uv: np.ones(len(uv), bool))
                expected = np.flatnonzero(np.isclose(centroids[:, i], sign * 5))
                np.testing.assert_array_equal(ids, expected)


if __name__ == "__main__":
    unittest.main()
