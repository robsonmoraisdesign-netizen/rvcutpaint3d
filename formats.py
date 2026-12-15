from array import array
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import json, re, posixpath
import xml.etree.ElementTree as ET
import numpy as np
from vtkmodules.util.numpy_support import vtk_to_numpy, numpy_to_vtk
from vtkmodules.vtkCommonCore import vtkPoints
from vtkmodules.vtkCommonDataModel import vtkPolyData, vtkCellArray
from vtkmodules.vtkIOGeometry import vtkSTLReader, vtkOBJReader
from vtkmodules.vtkFiltersCore import vtkTriangleFilter, vtkCleanPolyData
from core import Model
from safeio import atomic_file

CODES = ["4", "8"] + [f"{i:X}C" for i in range(13)]


def polydata(m):
    points = vtkPoints()
    points.SetData(numpy_to_vtk(m.p))
    cells = vtkCellArray()
    cells.SetData(3, numpy_to_vtk(m.f.ravel()))
    poly = vtkPolyData()
    poly.SetPoints(points)
    poly.SetPolys(cells)
    return poly


def read(path, choose=None):
    ext = Path(path).suffix.lower()
    if ext == ".rvp":
        return Model.load(path)
    if ext == ".3mf":
        with ZipFile(path) as z:
            m = read3mf(z, choose)
            if m is None:
                return None
    else:
        reader = vtkOBJReader() if ext == ".obj" else vtkSTLReader()
        reader.SetFileName(str(path))
        clean = vtkCleanPolyData()
        clean.SetInputConnection(reader.GetOutputPort())
        tri = vtkTriangleFilter()
        tri.SetInputConnection(clean.GetOutputPort())
        tri.Update()
        g = tri.GetOutput()
        if not g.GetNumberOfPolys():
            raise ValueError("Nenhum triângulo encontrado")
        m = Model(
            vtk_to_numpy(g.GetPoints().GetData()),
            vtk_to_numpy(g.GetPolys().GetConnectivityArray()),
        )
    while len(m.f) < 24000:
        m.refine()
    return m


def read3mf(z, choose=None):
    files = {k.lower(): k for k in z.namelist()}
    colors = []
    warnings = set()

    def rgb(value):
        if isinstance(value, str) and re.fullmatch(
            r"#[0-9a-fA-F]{6}(?:[0-9a-fA-F]{2})?", value
        ):
            return value[:7]
        warnings.add("Cores inválidas foram substituídas por cinza.")
        return "#cccccc"

    limit_warning = (
        "Limite de 15 filamentos. Faces de cores excedentes usam o filamento padrão."
    )
    if "metadata/project_settings.config" in files:
        try:
            settings = json.loads(z.read(files["metadata/project_settings.config"]))
            palette = (
                settings.get("filament_colour", [])
                if isinstance(settings, dict)
                else None
            )
            if not isinstance(palette, list):
                raise ValueError
            if len(palette) > 15:
                warnings.add(limit_warning)
            # Filament numbers are positional, even if two spools have the same RGB.
            colors = [rgb(c) for c in palette[:15]]
        except ValueError:
            warnings.add("Não foi possível ler a paleta de filamentos.")

    slots_by_rgb = {}
    for i, color in enumerate(colors):
        slots_by_rgb.setdefault(color.lower(), i)

    def register(value, index):
        color = rgb(value)
        key = color.lower()
        if index < len(colors) and colors[index].lower() == key:
            return index
        if key in slots_by_rgb:
            return slots_by_rgb[key]
        if len(colors) >= 15:
            warnings.add(limit_warning)
            return 255
        slots_by_rgb[key] = len(colors)
        colors.append(color)
        return len(colors) - 1

    names, defaults = {}, {}
    if "metadata/model_settings.config" in files:
        config = ET.fromstring(z.read(files["metadata/model_settings.config"]))
        for obj in config.findall("object"):
            key = obj.get("id")
            meta = {e.get("key"): e.get("value") for e in obj.findall("metadata")}
            names[key] = meta.get("name", key)
            if str(meta.get("extruder", "")).isdigit():
                defaults[key] = max(0, int(meta["extruder"]) - 1)
    cache = {}
    ignored = 0

    def parse(path):
        nonlocal ignored
        if path in cache:
            return cache[path]
        objs, items = {}, []
        # 3MF resource IDs are scoped to one model part. The same pid in
        # another component file may refer to a completely different palette.
        groups = {}
        group = None
        unit = 1
        container = None
        with z.open(files[path]) as stream:
            for event, el in ET.iterparse(stream, events=("start", "end")):
                tag = el.tag.split("}")[-1]
                if event == "end":
                    if tag in ("basematerials", "colorgroup"):
                        group = None
                    el.clear()
                    if tag in ("vertex", "triangle") and container is not None:
                        container.clear()
                    continue
                a = el.attrib
                if tag in ("vertices", "triangles"):
                    container = el
                if tag == "model":
                    unit = {
                        "inch": 25.4,
                        "foot": 304.8,
                        "meter": 1000,
                        "centimeter": 10,
                        "micron": 0.001,
                    }.get(a.get("unit"), 1)
                elif tag in ("basematerials", "colorgroup"):
                    group = groups[a["id"]] = bytearray()
                elif tag in ("base", "color") and group is not None:
                    attr = "displaycolor" if tag == "base" else "color"
                    group.append(register(a.get(attr), len(group)))
                elif tag == "object":
                    p, f, s, children = array("f"), array("i"), bytearray(), []
                    objs[a["id"]] = (p, f, s, children)
                    default_pid = a.get("pid")
                    default = int(a.get("pindex", 0 if default_pid else -1))
                elif tag == "vertex":
                    p.extend([float(a[k]) * unit for k in "xyz"])
                elif tag == "triangle":
                    f.extend([int(a[k]) for k in ("v1", "v2", "v3")])
                    code = a.get("paint_color", "").upper()
                    if code in CODES:
                        slot = CODES.index(code)
                    else:
                        if code:
                            ignored += 1
                        pid = a.get("pid", default_pid)
                        idx = int(a.get("p1", default))
                        if ("p2" in a and int(a["p2"]) != idx) or (
                            "p3" in a and int(a["p3"]) != idx
                        ):
                            warnings.add(
                                "Em faces com gradientes foi usada a primeira cor."
                            )
                        if pid is None:
                            # Legacy files may contain a bare filament index.
                            if idx >= 15:
                                warnings.add(limit_warning)
                            slot = idx if 0 <= idx < 15 else 255
                        else:
                            table = groups.get(pid, ())
                            if 0 <= idx < len(table):
                                slot = table[idx]
                            else:
                                warnings.add(
                                    "Algumas referências de material não foram reconhecidas e usam o filamento padrão."
                                )
                                slot = 255
                    s.append(slot)
                elif tag in ("item", "component"):
                    sub = next(
                        (v for k, v in a.items() if k.split("}")[-1] == "path"), None
                    )
                    target = (
                        posixpath.normpath(posixpath.join(posixpath.dirname(path), sub))
                        .lower()
                        .lstrip("/")
                        if sub
                        else path
                    )
                    mat = np.eye(4)
                    if "transform" in a:
                        mat[:3] = np.fromstring(a["transform"], sep=" ").reshape(4, 3).T
                        mat[:3, 3] *= unit
                    (items if tag == "item" else children).append(
                        (target, a["objectid"], mat)
                    )
        cache[path] = objs, items
        return objs, items

    pts, faces, base = [], [], []
    offset = 0

    def visit(link, parent, depth, fallback):
        nonlocal offset
        if depth > 32:
            raise ValueError("Referência circular em 3MF")
        path, key, tr = link
        mat = parent @ tr
        p, f, s, children = parse(path)[0][key]
        if f:
            pts.append(
                np.asarray(p).reshape(-1, 3) @ mat[:3, :3].T.astype("f")
                + mat[:3, 3].astype("f")
            )
            local = np.asarray(f).reshape(-1, 3)
            if local.min() < 0 or local.max() >= len(p) // 3:
                raise ValueError("Índice de face fora do objeto 3MF.")
            ids = local + offset
            faces.append(ids[:, ::-1] if np.linalg.det(mat[:3, :3]) < 0 else ids)
            buf = np.frombuffer(s, np.uint8).copy()
            if fallback >= 15 and np.any(buf == 255):
                warnings.add(limit_warning)
            buf[buf == 255] = fallback if fallback < 15 else 0
            base.append(buf)
            offset += len(p) // 3
        for c in children:
            visit(c, mat, depth + 1, fallback)

    items = parse("3d/3dmodel.model")[1]
    if choose and len(items) > 1:
        index = choose(
            [
                f"{i + 1}  ·  {names.get(k, 'Objeto ' + k)}"
                for i, (_, k, _) in enumerate(items)
            ]
        )
        if index is None:
            return None
        if index >= 0:
            items = [items[index]]
    for item in items:
        visit(item, np.eye(4), 0, defaults.get(item[1], 0))
    m = Model(np.vstack(pts), np.vstack(faces), np.concatenate(base), colors)
    if ignored:
        warnings.add(
            f"{ignored} faces com codificação de pintura não reconhecida receberam a cor base."
        )
    m.warning = " ".join(sorted(warnings))
    return m


def write3mf(m, path):
    slots = m.slots()
    with (
        atomic_file(path) as dest,
        ZipFile(dest, "w", ZIP_DEFLATED, compresslevel=3) as z,
    ):
        z.writestr(
            "[Content_Types].xml",
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/><Default Extension="config" ContentType="application/octet-stream"/></Types>',
        )
        z.writestr(
            "_rels/.rels",
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>',
        )
        z.writestr(
            "Metadata/project_settings.config",
            json.dumps(dict(filament_colour=m.colors)),
        )
        with z.open("3D/3dmodel.model", "w", force_zip64=True) as out:

            def put(s):
                out.write(s.encode())

            put(
                '<model unit="millimeter" xml:lang="pt-BR" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02" xmlns:BambuStudio="http://schemas.bambulab.com/package/2021"><metadata name="Application">RV CutPaint 3D</metadata><metadata name="BambuStudio:3mfVersion">1</metadata><resources><basematerials id="2">'
            )
            for i, c in enumerate(m.colors):
                if not re.fullmatch(r"#[a-fA-F0-9]{6}", c):
                    raise ValueError("Cor inválida")
                put(f'<base name="Filamento {i + 1}" displaycolor="{c}"/>')
            put(
                '</basematerials><object id="1" type="model" pid="2" pindex="0"><mesh><vertices>'
            )
            for i in range(0, len(m.p), 8192):
                put(
                    "".join(
                        '<vertex x="%.9g" y="%.9g" z="%.9g"/>' % tuple(v)
                        for v in m.p[i : i + 8192].tolist()
                    )
                )
            put("</vertices><triangles>")
            for i in range(0, len(m.f), 8192):
                put(
                    "".join(
                        f'<triangle v1="{a}" v2="{b}" v3="{c}" pid="2" p1="{s}" paint_color="{CODES[s]}"/>'
                        for (a, b, c), s in zip(
                            m.f[i : i + 8192].tolist(), slots[i : i + 8192].tolist()
                        )
                    )
                )
            put(
                '</triangles></mesh></object></resources><build><item objectid="1"/></build></model>'
            )


def write_parts(parts, path):
    with atomic_file(path) as dest, ZipFile(dest, "w", ZIP_DEFLATED) as z:
        for name, solid in parts.items():
            mesh = solid.to_mesh()
            p, f = mesh.vert_properties[:, :3], mesh.tri_verts
            with z.open(name + ".stl", "w") as out:
                out.write(bytes(80) + len(f).to_bytes(4, "little"))
                for i in range(0, len(f), 65536):
                    v = p[f[i : i + 65536]]
                    a = np.zeros(
                        len(v),
                        dtype=[("n", "<f4", 3), ("v", "<f4", (3, 3)), ("attr", "<u2")],
                    )
                    a["v"] = v
                    n = np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0])
                    a["n"] = n / np.maximum(
                        np.linalg.norm(n, axis=1, keepdims=True), 1e-20
                    )
                    out.write(a.tobytes())
