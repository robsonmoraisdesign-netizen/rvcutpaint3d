//! The only raw pointer boundary. No buffers or state survive the call.
use super::{masks, Point};

#[no_mangle]
pub extern "C" fn pc_abi() -> u32 {
    1
}

/// # Safety
/// Input buffers must contain n and m initialized Points. The output must
/// provide n exclusive writable bytes. No concurrent mutation is permitted.
#[no_mangle]
pub unsafe extern "C" fn pc_masks(
    p: *const Point,
    n: usize,
    v: *const Point,
    m: usize,
    o: *mut u8,
    mode: u32,
    r: f64,
) -> i32 {
    if p.is_null()
        || v.is_null()
        || o.is_null()
        || !p.is_aligned()
        || !v.is_aligned()
        || n > 2_000_000
        || m == 0
        || m > 1_000_000
        || mode > 1
    {
        return 0;
    }
    let (points, path, out) = unsafe {
        (
            std::slice::from_raw_parts(p, n),
            std::slice::from_raw_parts(v, m),
            std::slice::from_raw_parts_mut(o, n),
        )
    };
    i32::from(masks::classify(points, path, (mode == 1).then_some(r), out))
}
