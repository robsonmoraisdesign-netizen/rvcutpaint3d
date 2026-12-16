//! Stateless batch operations, independent of the UI and file formats.
use super::{contains, Point};

fn touches([x, y]: Point, [ax, ay]: Point, [bx, by]: Point, r2: f64) -> bool {
    let (dx, dy) = (bx - ax, by - ay);
    let (u, v) = (x - ax, y - ay);
    let dot = u * dx + v * dy;
    let len = dx * dx + dy * dy;
    if dot <= 0. {
        return u * u + v * v <= r2;
    }
    if dot >= len {
        return (x - bx) * (x - bx) + (y - by) * (y - by) <= r2;
    }
    let cross = dx * v - dy * u;
    cross * cross <= r2 * len
}

pub fn classify(points: &[Point], path: &[Point], radius: Option<f64>, out: &mut [u8]) -> bool {
    out.fill(0);
    let r = radius.unwrap_or(0.);
    let r2 = r * r;
    if path.is_empty() || !r.is_finite() || r < 0. || path.iter().flatten().any(|x| !x.is_finite())
    {
        return false;
    }
    if path.len() <= 8 {
        for (v, &p) in out.iter_mut().zip(points) {
            *v = if radius.is_some() {
                if path.len() == 1 {
                    touches(p, path[0], path[0], r2)
                } else {
                    path.windows(2).any(|e| touches(p, e[0], e[1], r2))
                }
            } else {
                contains(path, p)
            } as u8;
        }
        return true;
    }
    let mut low = [f64::INFINITY; 2];
    let mut high = [f64::NEG_INFINITY; 2];
    for p in path {
        for k in 0..2 {
            low[k] = low[k].min(p[k] - r);
            high[k] = high[k].max(p[k] + r);
        }
    }
    // Bucket by ordinate. Each edge visits only buckets intersecting its span.
    let count = path.len().min(2048).min(1 + points.len() / 32);
    let scale = count as f64 / (high[1] - low[1]).max(f64::MIN_POSITIVE);
    let bucket = |y: f64| (((y - low[1]) * scale) as usize).min(count - 1);
    let mut bins = vec![Vec::<usize>::new(); count];
    for (i, &[x, y]) in points.iter().enumerate() {
        if x >= low[0] && x <= high[0] && y >= low[1] && y <= high[1] {
            bins[bucket(y)].push(i);
        }
    }
    let mut a = if radius.is_some() {
        path[0]
    } else {
        path[path.len() - 1]
    };
    for &b in path {
        let [ax, ay] = a;
        let [bx, by] = b;
        let rows = &bins[bucket(ay.min(by) - r)..=bucket(ay.max(by) + r)];
        if radius.is_some() {
            let (left, right) = (ax.min(bx) - r, ax.max(bx) + r);
            for &i in rows.iter().flatten() {
                let x = points[i][0];
                if out[i] == 0 && x >= left && x <= right && touches(points[i], a, b, r2) {
                    out[i] = 1;
                }
            }
        } else if ay != by {
            for &i in rows.iter().flatten() {
                let [x, y] = points[i];
                if (ay > y) != (by > y) && x < ax + (y - ay) * (bx - ax) / (by - ay) {
                    out[i] ^= 1;
                }
            }
        }
        a = b;
    }
    true
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn tangent_and_zero() {
        assert!(touches([67., 81.], [0., 0.], [69., 92.], 25.));
        assert!(touches([1., 1.], [0., 0.], [3., 3.], 0.));
        assert!(!touches([2., 1.], [0., 0.], [0., 0.], 4.));
    }
    #[test]
    fn bins_match_reference() {
        let path: Vec<_> = (0..197)
            .map(|i| [(i * 13 % 33) as f64, (i * 11 % 43) as f64])
            .collect();
        let points: Vec<_> = (0..5000)
            .map(|i| [(i % 50) as f64, (i / 50) as f64])
            .collect();
        for radius in [None, Some(1.5)] {
            let mut out = vec![0; points.len()];
            assert!(classify(&points, &path, radius, &mut out));
            for (&p, &v) in points.iter().zip(&out) {
                let expected = match radius {
                    None => contains(&path, p),
                    Some(r) => path.windows(2).any(|e| touches(p, e[0], e[1], r * r)),
                };
                assert_eq!(expected, v == 1);
            }
        }
    }
}
