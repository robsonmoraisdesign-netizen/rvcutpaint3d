"""Batch interface to the local RV PaintCut geometry library."""

import ctypes as ct
import os
from pathlib import Path
import sys

import numpy as np

_NAME = {
    "win32": "paintcut_geometry.dll",
    "linux": "libpaintcut_geometry.so",
    "darwin": "libpaintcut_geometry.dylib",
}.get(sys.platform)
_ROOT = Path(__file__).resolve().parent
_BATCH = 131072


def _load():
    if not _NAME or os.environ.get("RVPAINT_NUMPY") == "1":
        return None
    for path in (_ROOT / _NAME, _ROOT / "kernel" / "target" / "release" / _NAME):
        if not path.is_file():
            continue
        try:
            dll = ct.CDLL(str(path))
            dll.pc_abi.argtypes = []
            dll.pc_abi.restype = ct.c_uint32
            if dll.pc_abi() != 1:
                continue
            vec = np.ctypeslib.ndpointer(
                dtype=np.float64, ndim=2, flags=("C_CONTIGUOUS", "ALIGNED")
            )
            dst = np.ctypeslib.ndpointer(
                dtype=np.bool_, ndim=1, flags=("C_CONTIGUOUS", "WRITEABLE")
            )
            fn = dll.pc_masks
            fn.argtypes = [
                vec,
                ct.c_size_t,
                vec,
                ct.c_size_t,
                dst,
                ct.c_uint32,
                ct.c_double,
            ]
            fn.restype = ct.c_int32
            poly = np.array([[0.0, 0.0], [2.0, 0.0], [0.0, 2.0]])
            pts = np.array([[0.25, 0.25], [3.0, 3.0]])
            result = np.zeros(2, bool)
            if fn(pts, 2, poly, 3, result, 0, 0.0) == 1 and result.tolist() == [
                True,
                False,
            ]:
                fn.library = dll
                return fn
        except (AttributeError, OSError, ct.ArgumentError):
            continue


_engine = _load()


def backend():
    return "Rust" if _engine is not None else "NumPy"


def classify(points, poly, radius=None):
    if _engine is None:
        return None
    vertices = np.require(poly, dtype=np.float64, requirements=["C", "A"])
    points = np.asarray(points)
    if (
        points.ndim != 2
        or points.shape[1] != 2
        or vertices.ndim != 2
        or vertices.shape[1] != 2
    ):
        raise ValueError("São esperadas coordenadas XY.")
    if len(vertices) > 1_000_000:
        raise ValueError("Limite de um milhão de pontos por contorno.")
    result = np.zeros(len(points), bool)
    if not len(vertices) or (radius is None and len(vertices) < 3):
        return result
    for start in range(0, len(points), _BATCH):
        part = np.require(
            points[start : start + _BATCH], dtype=np.float64, requirements=["C", "A"]
        )
        if (
            _engine(
                part,
                len(part),
                vertices,
                len(vertices),
                result[start : start + len(part)],
                int(radius is not None),
                0.0 if radius is None else float(radius),
            )
            != 1
        ):
            return None
    return result


def _surface():
    if _engine is None:
        return None
    dll = _engine.library
    fn = getattr(dll, "pc_surface", None)
    if fn is None:
        return None

    def buf(dtype, rank, write=False):
        flags = ["C_CONTIGUOUS", "ALIGNED"]
        if write:
            flags.append("WRITEABLE")
        return np.ctypeslib.ndpointer(dtype=dtype, ndim=rank, flags=flags)

    n = ct.c_size_t
    fn.argtypes = [
        buf("d", 2),
        n,
        buf("i", 2),
        n,
        buf("d", 3),
        n,
        buf("d", 2, True),
        buf("I", 2, True),
        n,
        buf("I", 1, True),
    ]
    fn.restype = ct.c_int32
    return fn


surface = _surface()


def patch(uv, faces, lines):
    capacity = 220000
    if uv.shape[1:] != (2,) or faces.shape[1:] != (3,) or lines.shape[1:] != (2, 2):
        raise ValueError("Dimensões inválidas para a superfície.")
    weights = np.empty((capacity, 3), "d")
    tris = np.empty((capacity, 4), "I")
    counts = np.zeros(2, "I")
    if not surface(
        uv,
        len(uv),
        faces,
        len(faces),
        lines,
        len(lines),
        weights,
        tris,
        capacity,
        counts,
    ):
        raise ValueError(
            "Não foi possível dividir a superfície. Reduza a área ou simplifique o traço."
        )
    return weights[: counts[0]], tris[: counts[1]]
