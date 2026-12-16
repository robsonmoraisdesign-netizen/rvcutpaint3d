"""Run python benchmark_edit.py . with matplotlib to check a visible seam."""

import os, sys, json, time, argparse
from pathlib import Path

p = argparse.ArgumentParser()
p.add_argument("root", type=Path)
p.add_argument("--sizes", nargs="+", type=int, default=[0, 2])
a = p.parse_args()
sys.path.insert(0, str(a.root.resolve()))
for k in (
    "OPENBLAS_NUM_THREADS",
    "OMP_NUM_THREADS",
    "MKL_NUM_THREADS",
    "NUMEXPR_NUM_THREADS",
):
    os.environ[k] = "1"
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_SCALE_FACTOR"] = "1"
import numpy as np
from PySide6.QtCore import Qt, QPoint
from PySide6.QtTest import QTest
from main import Window, QApplication, STYLE, demo

app = QApplication([])
app.setStyleSheet(STYLE)
w = Window()
w.resize(1366, 768)
w.show()
v = w.v


def tick():
    app.processEvents()
    app.processEvents()


def run(f, *args, **kwargs):
    t = time.perf_counter()
    f(*args, **kwargs)
    tick()
    return round((time.perf_counter() - t) * 1000, 2)


def stats(ms):
    return dict(
        n=len(ms),
        median=round(float(np.median(ms)), 2),
        p95=round(float(np.percentile(ms, 95)), 2),
        all=ms,
    )


def bench(ref):
    m = demo()
    for _ in range(ref):
        m.refine()
    d = {"root": a.root.name, "before": len(m.f)}
    d["load_ms"] = run(w.load, m, "QA")
    v.camera(0, 0)
    tick()
    d["viewport"] = [v.width(), v.height()]
    indices = {l.slot: i for i, l in enumerate(w.m.layers) if l.origin}
    run(w.select, indices[5])
    d["select_ms"] = stats([run(w.select, indices[s]) for s in [4, 5] * 3])
    center = v.rect().center()
    QTest.mousePress(v, Qt.RightButton, pos=center)
    tick()
    d["rotate_ms"] = stats(
        [
            run(QTest.mouseMove, v, center + QPoint(i, 0))
            for i in (4, 8, 12, 16, 12, 8, 4, 0)
        ]
    )
    QTest.mouseRelease(v, Qt.RightButton, pos=center)
    tick()
    assert abs(v.yaw) < 1e-5
    target = v.project(np.array([0.0, -26.0, 30.0]))
    k, j = min(v.handles, key=lambda x: np.linalg.norm(v.handles[x] - target))
    start = QPoint(*np.round(v.handles[k, j]).astype(int))
    before = v.curves[k][j, 0].copy()
    prev = v.curves[k].copy()
    d["anchor"] = before.round(3).tolist()
    d["nodes"] = sum(map(len, v.curves))
    QTest.mousePress(v, Qt.LeftButton, pos=start)
    tick()
    assert v.drag is not None and v.drag[0] == "control", v.drag
    coords = [start + QPoint(i // 2, i) for i in range(1, 25)]
    d["drag_ms"] = stats([run(QTest.mouseMove, v, pos) for pos in coords])
    d["shift_mm"] = round(float(np.linalg.norm(v.curves[k][j, 0] - before)), 3)
    assert d["shift_mm"] > 0
    changed = v.curves[k].copy()
    d["release_ms"] = run(QTest.mouseRelease, v, Qt.LeftButton, pos=coords[-1])
    d["undo_depth"] = len(w.undo)
    d["after"] = len(w.m.f)
    d["growth"] = d["after"] - d["before"]
    d["recolored"] = int(np.count_nonzero(w.m.slots() != w.m.base))
    print(json.dumps(d), flush=True)
    assert d["undo_depth"] == 1 and d["recolored"] > 0
    from direct import sample
    from matplotlib.path import Path as Poly

    nodeidx = np.array([j - 1, j, (j + 1) % len(prev)])
    old = sample(prev[nodeidx], False, 144)[:, [0, 2]]
    new = sample(changed[nodeidx], False, 144)[:, [0, 2]]
    boundary = Poly(np.vstack((old, new[::-1])))
    mm = w.m
    pts = mm.p[mm.f]
    c = pts.mean(axis=1)
    uv = c[:, [0, 2]]
    inside = (
        (np.abs(c[:, 0]) < 10)
        & (np.abs(c[:, 2] - 30) < 10)
        & (c[:, 1] < 0)
        & (np.cross(pts[:, 1] - pts[:, 0], pts[:, 2] - pts[:, 0])[:, 1] < 0)
    )
    actual = mm.slots() != mm.base
    ideal = np.zeros(len(c), bool)
    ideal[inside] = boundary.contains_points(uv[inside])
    owners = sum(l.mask(len(c)).astype(int) for l in mm.layers if l.origin)
    area = np.abs(np.cross(pts[:, 1] - pts[:, 0], pts[:, 2] - pts[:, 0])[:, 1]) / 2
    print(
        "coverage",
        ref,
        "faces",
        actual.sum(),
        "back",
        sum(actual & (c[:, 1] > 0)),
        "misowned",
        sum(owners != 1),
        "area(actual,expected,missing,extra)",
        [
            round(float(area[idx].sum()), 4)
            for idx in (actual, ideal, ideal & ~actual, actual & ~ideal)
        ],
        "minmax",
        c[actual].min(0),
        c[actual].max(0),
    )
    w.back()
    tick()
    np.testing.assert_array_equal(w.m.slots(), w.m.base)


tick()
for ref in a.sizes:
    bench(ref)
w.dirty = False
w.close()
