//! Projected masks and native brush. Coordinate units are chosen by the caller.
#![deny(unsafe_op_in_unsafe_fn)]
use std::cell::RefCell;
type Point = [f64; 2];
mod masks;
mod native;
mod surface;

/// Use half-open Y intervals so a ray through a vertex counts it only once.
/// The filled side must match painting.polygon_test even at an exact boundary.
pub fn contains(vertices: &[Point], [x, y]: Point) -> bool {
    if vertices.len() < 3 || !x.is_finite() || !y.is_finite() {
        return false;
    }
    let mut inside = false;
    let mut previous = vertices[vertices.len() - 1];
    for &current in vertices {
        let [ax, ay] = previous;
        let [bx, by] = current;
        if (ay > y) != (by > y) && x < ax + (y - ay) * (bx - ax) / (by - ay) {
            inside = !inside;
        }
        previous = current;
    }
    inside
}

// Small, pointer-free API for both CDylib and WebAssembly. One path per thread.
thread_local! {
    static PATH: RefCell<Vec<Point>> = const {RefCell::new(Vec::new())};
}

#[no_mangle]
pub extern "C" fn pc_begin() {
    PATH.with(|path| path.borrow_mut().clear());
}

#[no_mangle]
pub extern "C" fn pc_vertex(x: f64, y: f64) -> i32 {
    PATH.with(|path| {
        let mut vertices = path.borrow_mut();
        if !x.is_finite() || !y.is_finite() || vertices.len() >= 1_000_000 {
            return 0;
        }
        vertices.push([x, y]);
        1
    })
}

#[no_mangle]
pub extern "C" fn pc_contains(x: f64, y: f64) -> i32 {
    PATH.with(|path| i32::from(contains(&path.borrow(), [x, y])))
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn boundaries() {
        let p = [[0., 0.], [3., 0.], [3., 3.], [0., 3.]];
        assert!(contains(&p, [1., 1.]));
        assert!(contains(&p, [0., 0.]));
        assert!(!contains(&p, [3., 2.]));
        assert!(!contains(&p, [2., 3.]));
    }
    #[test]
    fn crossed_lasso() {
        pc_begin();
        for [x, y] in [[-3., -3.], [3., 3.], [-3., 3.], [3., -3.]] {
            assert_eq!(pc_vertex(x, y), 1);
        }
        assert_eq!(pc_contains(0., 2.), 1);
        assert_eq!(pc_contains(2., 0.), 0);
        pc_begin();
        assert_eq!(pc_vertex(f64::NAN, 0.), 0);
        assert_eq!(pc_contains(0., 2.), 0);
    }
}
