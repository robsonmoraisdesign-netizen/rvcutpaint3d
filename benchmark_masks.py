"""Compare native batch masks with a reference checkout on the same projected mesh."""

import sys
from pathlib import Path
from time import perf_counter
from importlib.util import spec_from_file_location, module_from_spec
import numpy as np
from formats import read
from painting import Picker, polygon_test, stroke_test
from native_masks import backend
from direct import sample
from shapes import shape_nodes


def bench(filename, root):
    if backend() != "Rust":
        raise RuntimeError("Compile o motor Rust primeiro.")
    spec = spec_from_file_location("base", Path(root) / "painting.py")
    ref = module_from_spec(spec)
    spec.loader.exec_module(ref)
    m = read(filename)
    p = Picker(m)
    basis = np.array([[1.0, 0, 0], [0, 0, -1], [0, 1, 0]])
    p.project(basis, lambda x: np.zeros(len(x), bool))
    uv = p.centers @ basis[:, :2].astype("f") / p.scale
    center = np.median(uv, axis=0).astype(float)
    r = float(np.quantile(np.linalg.norm(uv - center, axis=1), 0.35))
    t = np.arange(512) * 2 * np.pi / 512
    curve = center + (r * (0.75 + 0.2 * np.cos(7 * t) + 0.05 * np.cos(15 * t)))[
        :, None
    ] * np.stack([np.cos(t), np.sin(t)], 1)
    circle = sample(shape_nodes(4, "circle_radius", center, center + [r, 0]), True, 48)
    print(len(uv), "faces")
    for label, line, radius in [
        ("Círculo", circle, 0),
        ("Laço", curve, 0),
        ("Pincel", curve, r * 0.025),
    ]:
        bounds = (line.min(0) - radius, line.max(0) + radius)
        for mode in ["máscara", "projeção visível"]:

            def run(old):
                poly = ref.polygon_test if old else polygon_test
                stroke = ref.stroke_test if old else stroke_test

                def classify(x):
                    return stroke(x, line, radius) if radius else poly(x, line)

                return (
                    classify(uv)
                    if mode == "máscara"
                    else p.project(basis, classify, bounds=bounds)
                )

            expected = run(True)
            np.testing.assert_array_equal(run(False), expected)
            results = [[], []]
            for i in range(6):
                for j in [i % 2, 1 - i % 2]:
                    start = perf_counter()
                    value = run(j == 0)
                    results[j].append((perf_counter() - start) * 1000)
                    np.testing.assert_array_equal(value, expected)
            a, b = np.median(results, axis=1)
            print(
                label,
                mode,
                "0.6 / Rust (ms)",
                round(a, 2),
                round(b, 2),
                "ganho",
                round(a / b, 2),
                "x",
                flush=True,
            )


if __name__ == "__main__":
    bench(*sys.argv[1:])
