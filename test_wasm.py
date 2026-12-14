"""Run after building the WebAssembly target. Requires wasmtime for this check only."""

from pathlib import Path
import numpy as np
from painting import polygon_test


def verify():
    import wasmtime as wasm

    store = wasm.Store()
    binary = (
        Path(__file__).parent
        / "kernel/target/wasm32-unknown-unknown/release/paintcut_geometry.wasm"
    )
    module = wasm.Module.from_file(store.engine, str(binary))
    api = wasm.Instance(store, module, []).exports(store)
    rng = np.random.default_rng(321)
    n = 0
    for count in [3, 4, 7, 15, 35, 70]:
        poly = rng.normal(size=(count, 2))
        pts = rng.normal(size=(512, 2))
        api["pc_begin"](store)
        for x, y in poly:
            assert api["pc_vertex"](store, float(x), float(y)) == 1
        actual = [api["pc_contains"](store, float(x), float(y)) for x, y in pts]
        np.testing.assert_array_equal(actual, polygon_test(pts, poly))
        n += len(pts)
    print(n, "pontos com resultados idênticos entre WebAssembly e desktop")


if __name__ == "__main__":
    verify()
