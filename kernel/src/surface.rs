//! Split only the triangles crossed by a projected stroke. Barycentric
//! coordinates keep the operation on the original surface. Adjacent faces
//! share vertex IDs even if the neighbouring face is edge-on.
use super::Point;
use spade::{ConstrainedDelaunayTriangulation as Cdt, Point2, Triangulation};
use std::collections::HashMap;
type Face = [u32; 3];
type Key = (u32, u32);
const GRID: i64 = 1 << 24;
const LIMIT: usize = 220000;

fn sub(a: Point, b: Point) -> Point {
    [a[0] - b[0], a[1] - b[1]]
}
fn cross(a: Point, b: Point) -> f64 {
    a[0] * b[1] - a[1] * b[0]
}
fn key(a: u32, b: u32) -> Key {
    (a.min(b), a.max(b))
}

#[derive(Default)]
struct Patch {
    // new vertex as source triangle and two weights
    pts: Vec<[f64; 3]>,
    faces: Vec<[u32; 4]>,
    edges: HashMap<Key, Vec<(i64, u32)>>,
    local: HashMap<usize, Vec<([i64; 3], u32)>>,
}

impl Patch {
    fn vertex(
        &mut self,
        fi: usize,
        f: Face,
        w: [f64; 3],
        start: u32,
        eps: [f64; 3],
    ) -> Result<u32, ()> {
        // Reuse existing corners/edges within float32 projection noise.
        let mut w = w;
        let k = (0..3).max_by(|&i, &j| w[i].total_cmp(&w[j])).unwrap();
        for i in 0..3 {
            if i != k && w[i] < eps[i] {
                w[k] += w[i];
                w[i] = 0.;
            }
        }
        let mut q = w.map(|s| (s.clamp(0., 1.) * GRID as f64).round() as i64);
        let k = (0..3).max_by_key(|&i| q[i]).unwrap();
        q[k] += GRID - q.iter().sum::<i64>();
        if q[k] >= GRID {
            return Ok(f[k]);
        }
        let id = start + self.pts.len() as u32;
        if let Some(i) = q.iter().position(|&x| x == 0) {
            let (a, b) = ((i + 1) % 3, (i + 2) % 3);
            let t = if f[a] < f[b] { q[b] } else { q[a] };
            let list = self.edges.entry(key(f[a], f[b])).or_default();
            if let Some((_, old)) = list.iter().find(|(s, _)| (s - t).abs() <= 1) {
                return Ok(*old);
            }
            if list.len() >= 8192 {
                return Err(());
            }
            list.push((t, id));
        } else {
            let list = self.local.entry(fi).or_default();
            if let Some((_, old)) = list.iter().find(|(s, _)| *s == q) {
                return Ok(*old);
            }
            if list.len() >= 8192 {
                return Err(());
            }
            list.push((q, id));
        }
        if self.pts.len() >= LIMIT {
            return Err(());
        }
        self.pts.push([
            fi as f64,
            q[1] as f64 / GRID as f64,
            q[2] as f64 / GRID as f64,
        ]);
        Ok(id)
    }
}

fn build(uv: &[Point], faces: &[Face], lines: &[[Point; 2]]) -> Result<Patch, ()> {
    let mut patch = Patch::default();
    let start = uv.len() as u32;
    let mut cuts: HashMap<usize, Vec<(u32, u32)>> = HashMap::new();
    let mut total = 0usize;
    let mut candidates = 0usize;
    let tolerance = uv.iter().flatten().fold(0.0_f64, |a, &x| a.max(x.abs())) * 1e-6;
    // Uniform bins on the longest stroke axis. A segment may occupy several bins.
    let mut low = [f64::INFINITY; 2];
    let mut high = [f64::NEG_INFINITY; 2];
    for p in lines.iter().flatten() {
        for i in 0..2 {
            low[i] = low[i].min(p[i]);
            high[i] = high[i].max(p[i]);
        }
    }
    let axis = usize::from(high[1] - low[1] > high[0] - low[0]);
    let n = (lines.len() as f64).sqrt().ceil().clamp(1., 512.) as usize;
    let bin = |x: f64| {
        (((x - low[axis]) / (high[axis] - low[axis]).max(1e-20) * n as f64) as usize).min(n - 1)
    };
    let mut bins = vec![Vec::new(); n];
    let mut entries = 0;
    for (j, [a, b]) in lines.iter().enumerate() {
        let l = bin(a[axis].min(b[axis]));
        for bucket in &mut bins[l..=bin(a[axis].max(b[axis]))] {
            entries += 1;
            if entries > 4000000 {
                return Err(());
            }
            bucket.push((l, j));
        }
    }
    for (fi, &f) in faces.iter().enumerate() {
        if f.iter().any(|&i| i >= start) {
            return Err(());
        }
        let [a, b, c] = f.map(|i| uv[i as usize]);
        let u = sub(b, a);
        let v = sub(c, a);
        let det = cross(u, v);
        if det.abs() < 1e-20 {
            continue;
        }
        let eps = [sub(c, b), v, u].map(|e| (tolerance * e[0].hypot(e[1]) / det.abs()).min(0.01));
        let min = [0, 1].map(|i| a[i].min(b[i]).min(c[i]));
        let max = [0, 1].map(|i| a[i].max(b[i]).max(c[i]));
        let weights = |p| {
            let r = sub(p, a);
            let x = cross(r, v) / det;
            let y = cross(u, r) / det;
            [1. - x - y, x, y]
        };
        let first = bin(min[axis]);
        for (offset, bucket) in bins[first..=bin(max[axis])].iter().enumerate() {
            candidates += bucket.len();
            if candidates > 100_000_000 {
                return Err(());
            }
            for &(l, j) in bucket {
                if offset > 0 && l != first + offset {
                    continue;
                }
                let [s, t] = lines[j];
                if (0..2).any(|i| s[i].max(t[i]) < min[i] || s[i].min(t[i]) > max[i]) {
                    continue;
                }
                let (p, q) = (weights(s), weights(t));
                let (mut lo, mut hi) = (0.0_f64, 1.0_f64);
                for i in 0..3 {
                    if p[i] < 0. && q[i] < 0. {
                        hi = -1.;
                        break;
                    }
                    if p[i] < 0. {
                        lo = lo.max(p[i] / (p[i] - q[i]))
                    }
                    if q[i] < 0. {
                        hi = hi.min(p[i] / (p[i] - q[i]))
                    }
                }
                if hi <= lo {
                    continue;
                }
                let at = |r| [0, 1, 2].map(|i| p[i] + r * (q[i] - p[i]));
                let x = patch.vertex(fi, f, at(lo), start, eps)?;
                let y = patch.vertex(fi, f, at(hi), start, eps)?;
                if x != y {
                    total += 1;
                    if total > LIMIT * 2 {
                        return Err(());
                    }
                    cuts.entry(fi).or_default().push((x, y));
                }
            }
        }
    }
    for (fi, &f) in faces.iter().enumerate() {
        let edges = [0, 1, 2].map(|i| patch.edges.get(&key(f[i], f[(i + 1) % 3])));
        if !cuts.contains_key(&fi)
            && edges.iter().all(|e| e.is_none())
            && !patch.local.contains_key(&fi)
        {
            continue;
        }
        let mut cd = Cdt::<Point2<f64>>::new();
        let mut ids = Vec::new();
        let mut handles = HashMap::new();
        let mut insert = |id, x, y| {
            let h = cd.insert(Point2::new(x, y)).map_err(|_| ())?;
            if h.index() != ids.len() {
                return Err(());
            }
            ids.push(id);
            handles.insert(id, h);
            Ok(())
        };
        insert(f[0], 0., 0.)?;
        insert(f[1], 1., 0.)?;
        insert(f[2], 0., 1.)?;
        for (i, list) in edges.iter().enumerate() {
            if let Some(list) = list {
                for &(t, id) in *list {
                    let s = if f[i] < f[(i + 1) % 3] { t } else { GRID - t };
                    let mut w = [0.; 3];
                    w[(i + 1) % 3] = s as f64 / GRID as f64;
                    w[i] = 1. - w[(i + 1) % 3];
                    insert(id, w[1], w[2])?;
                }
            }
        }
        if let Some(local) = patch.local.get(&fi) {
            for &(q, id) in local {
                insert(id, q[1] as f64 / GRID as f64, q[2] as f64 / GRID as f64)?;
            }
        }
        if let Some(lines) = cuts.get(&fi) {
            for &(x, y) in lines {
                cd.add_constraint_and_split(handles[&x], handles[&y], |p| p);
                if cd.num_vertices() > LIMIT {
                    return Err(());
                }
            }
        }
        for i in ids.len()..cd.num_vertices() {
            let p = cd
                .vertex(spade::handles::FixedVertexHandle::from_index(i))
                .position();
            ids.push(start + patch.pts.len() as u32);
            patch.pts.push([fi as f64, p.x, p.y]);
        }
        if ids.len() == 3 {
            continue;
        }
        for tri in cd.inner_faces() {
            let [x, y, z] = tri.vertices().map(|h| ids[h.index()]);
            if patch.faces.len() >= LIMIT {
                return Err(());
            }
            patch.faces.push([fi as u32, x, y, z]);
        }
    }
    Ok(patch)
}

/// # Safety
/// Aligned, non-overlapping buffers of indicated lengths, writable output
/// arrays of cap rows and two writable counters, valid until return.
#[no_mangle]
pub unsafe extern "C" fn pc_surface(
    uv: *const Point,
    n: usize,
    f: *const Face,
    m: usize,
    lines: *const [Point; 2],
    k: usize,
    pts: *mut [f64; 3],
    out: *mut [u32; 4],
    cap: usize,
    counts: *mut u32,
) -> i32 {
    if uv.is_null()
        || f.is_null()
        || lines.is_null()
        || pts.is_null()
        || out.is_null()
        || counts.is_null()
        || !uv.is_aligned()
        || !f.is_aligned()
        || !lines.is_aligned()
        || !pts.is_aligned()
        || !out.is_aligned()
        || !counts.is_aligned()
        || n > 20000000
        || m > 10000000
        || k > 150000
        || k == 0
    {
        return 0;
    }
    std::panic::catch_unwind(|| unsafe {
        let a = std::slice::from_raw_parts(uv, n);
        let b = std::slice::from_raw_parts(f, m);
        let c = std::slice::from_raw_parts(lines, k);
        if !c.iter().flatten().flatten().all(|x| x.is_finite())
            || !a.iter().flatten().all(|x| x.is_finite())
        {
            return 0;
        }
        let Ok(p) = build(a, b, c) else { return 0 };
        if p.pts.len() > cap || p.faces.len() > cap {
            return 0;
        }
        std::ptr::copy_nonoverlapping(p.pts.as_ptr(), pts, p.pts.len());
        std::ptr::copy_nonoverlapping(p.faces.as_ptr(), out, p.faces.len());
        counts.write(p.pts.len() as u32);
        counts.add(1).write(p.faces.len() as u32);
        1
    })
    .unwrap_or(0)
}

#[test]
fn crossing() {
    let p = build(
        &[[0., 0.], [1., 0.], [0., 1.]],
        &[[0, 1, 2]],
        &[[[0., 0.25], [1., 0.25]], [[0.25, 0.], [0.25, 1.]]],
    )
    .unwrap();
    assert_eq!(p.pts.len(), 5);
    assert_eq!(p.faces.len(), 7);
}
