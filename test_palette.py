"""Checks for palette resolution across 3MF model parts and Bambu filaments."""

import io
import json
import unittest
from zipfile import ZipFile

from formats import read3mf


def group(pid, *colors):
    items = "".join(f'<base displaycolor="{c}"/>' for c in colors)
    return f'<basematerials id="{pid}">{items}</basematerials>'


def model(resources, attributes, triangles):
    faces = "".join(f'<triangle v1="0" v2="1" v3="2" {attrs}/>' for attrs in triangles)
    return f"""<model xmlns:m="urn:test"><resources>{resources}
        <object id="1" {attributes}><mesh><vertices>
        <vertex x="0" y="0" z="0"/><vertex x="1" y="0" z="0"/>
        <vertex x="0" y="1" z="0"/></vertices><triangles>{faces}</triangles>
        </mesh></object></resources><build><item objectid="1"/></build></model>"""


def load(xml, palette=None, parts=None):
    buf = io.BytesIO()
    with ZipFile(buf, "w") as z:
        z.writestr("3D/3dmodel.model", xml)
        if palette is not None:
            z.writestr(
                "Metadata/project_settings.config",
                json.dumps({"filament_colour": palette}),
            )
        for filename, data in (parts or {}).items():
            z.writestr(filename, data)
    with ZipFile(buf) as z:
        return read3mf(z)


class TestPalette(unittest.TestCase):
    def test_pid_and_triangle_overrides(self):
        resources = group(2, "#FF0000") + group(3, "#0000FF", "#00FF00")
        m = load(
            model(resources, 'pid="3" pindex="0"', ["", 'p1="1"', 'pid="2" p1="0"'])
        )
        self.assertEqual(m.colors, ["#FF0000", "#0000FF", "#00FF00"])
        self.assertEqual(m.base.tolist(), [1, 2, 0])
        self.assertFalse(m.warning)

    def test_namespaced_color_group_and_gradient_notice(self):
        resources = group(2, "#FF0000") + (
            '<m:colorgroup id="3"><m:color color="#123456FF"/>'
            '<m:color color="#654321FF"/></m:colorgroup>'
        )
        m = load(model(resources, 'pid="3" pindex="0"', ['p1="1" p2="0" p3="1"']))
        self.assertEqual(m.colors[m.base[0]], "#654321")
        self.assertIn("gradientes", m.warning)

    def test_component_resources_have_local_ids(self):
        xml = """<model xmlns:p="urn:test"><resources><object id="4"><components>
            <component objectid="1" p:path="/3D/A.model"/>
            <component objectid="1" p:path="/3D/B.model"/>
            </components></object></resources><build><item objectid="4"/></build></model>"""
        parts = {
            f"3D/{name}.model": model(group(2, c), 'pid="2" pindex="0"', [""])
            for name, c in [("A", "#FF0000"), ("B", "#0000FF")]
        }
        m = load(xml, parts=parts)
        self.assertEqual([m.colors[i] for i in m.base], ["#FF0000", "#0000FF"])

    def test_bambu_order_and_paint_override(self):
        xml = model(group(2, "#0000FF"), 'pid="2" pindex="0"', ["", 'paint_color="4"'])
        m = load(xml, ["#FF0000", "#0000ff", "#0000ff"])
        self.assertEqual(m.base.tolist(), [1, 0])
        self.assertEqual(len(m.colors), 3)
        self.assertFalse(m.warning)

    def test_more_than_fifteen(self):
        palette = [f"#{i:06x}" for i in range(16)]
        xml = model(group(2, *palette), 'pid="2" pindex="14"', ["", 'p1="15"'])
        m = load(xml)
        self.assertEqual(len(m.colors), 15)
        self.assertEqual(m.base.tolist(), [14, 0])
        self.assertIn("15 filamentos", m.warning)

    def test_no_cross_resource_fallback_for_bad_reference(self):
        m = load(model(group(2, "#FF0000", "#0000FF"), 'pid="9" pindex="1"', [""]))
        self.assertEqual(m.base.tolist(), [0])
        self.assertIn("referências", m.warning)
