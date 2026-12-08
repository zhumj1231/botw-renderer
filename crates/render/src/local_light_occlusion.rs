//! Construct the variant-102 ray-check inputs from world-space ray hits.

use bevy::prelude::{Vec2, Vec3};

const FACE_SIZE: usize = 3;
const FACE_TEXELS: usize = FACE_SIZE * FACE_SIZE;
const RAY_COUNT: usize = 6 * FACE_TEXELS;

#[derive(Debug, PartialEq)]
pub(crate) struct LocalLightOcclusion {
    /// R8_UNORM cubemap bytes in +X, -X, +Y, -Y, +Z, -Z order.
    /// Each face stores its texels row-major.
    pub ray_check_r8: [u8; RAY_COUNT],
    pub min: Vec3,
    pub max: Vec3,
}

#[derive(Debug, PartialEq)]
pub(crate) enum OcclusionInputError {
    InvalidCenter,
    InvalidCap,
    InvalidHit { ray_index: usize, distance: f32 },
}

/// Trace the normalized directions through the 3×3 cubemap texel centers.
/// The caller returns its nearest hit distance in [0, cap], or None when clear.
/// Bounds use the full-precision capped endpoints. The cubemap truncates hit
/// distances into R8_UNORM, with 255 representing a ray clear up to the cap.
pub(crate) fn trace_local_light_occlusion(
    center: Vec3,
    cap: f32,
    mut trace: impl FnMut(Vec3, f32) -> Option<f32>,
) -> Result<LocalLightOcclusion, OcclusionInputError> {
    if !center.is_finite() {
        return Err(OcclusionInputError::InvalidCenter);
    }
    if !cap.is_finite()
        || cap <= 0.0
        || !(center + Vec3::splat(cap)).is_finite()
        || !(center - Vec3::splat(cap)).is_finite()
    {
        return Err(OcclusionInputError::InvalidCap);
    }
    let mut ray_check_r8 = [0; RAY_COUNT];
    let mut min = center;
    let mut max = center;
    for (ray_index, sample) in ray_check_r8.iter_mut().enumerate() {
        let direction = ray_direction(ray_index);
        let distance = trace(direction, cap).unwrap_or(cap);
        if !(0.0..=cap).contains(&distance) {
            return Err(OcclusionInputError::InvalidHit {
                ray_index,
                distance,
            });
        }
        *sample = ((distance / cap) * 255.0).floor() as u8;
        let endpoint = center + direction * distance;
        min = min.min(endpoint);
        max = max.max(endpoint);
    }
    Ok(LocalLightOcclusion {
        ray_check_r8,
        min,
        max,
    })
}

/// Find the first sampled crossing of a heightfield within a finite ray cap.
///
/// Heights use world XZ and come from continuous bilinear ground sampling.
/// Missing or nonfinite heights contribute no obstruction. Starting at or
/// below known ground returns zero. Invalid rays return no hit. Nonvertical
/// rays sample every 2.5 cm and bisect the first bracket, so a feature crossed
/// entirely between samples can be missed.
pub(crate) fn trace_heightfield(
    origin: Vec3,
    direction: Vec3,
    cap: f32,
    mut height_at: impl FnMut(Vec2) -> Option<f32>,
) -> Option<f32> {
    const STEP: f64 = 0.025;
    const BISECTIONS: usize = 12;

    let direction = direction.try_normalize()?;
    if !origin.is_finite()
        || !cap.is_finite()
        || cap <= 0.0
        || !(origin + direction * cap).is_finite()
    {
        return None;
    }
    if direction.x == 0.0 && direction.z == 0.0 {
        let height =
            height_at(Vec2::new(origin.x, origin.z)).filter(|height| height.is_finite())?;
        if origin.y <= height {
            return Some(0.0);
        }
        if direction.y > 0.0 {
            return None;
        }
        let distance = (height - origin.y) / direction.y;
        return (distance <= cap).then_some(distance);
    }

    let mut under_ground = |distance: f32| {
        let point = origin + direction * distance;
        height_at(Vec2::new(point.x, point.z))
            .is_some_and(|height| height.is_finite() && point.y <= height)
    };
    if under_ground(0.0) {
        return Some(0.0);
    }
    let mut clear = 0.0;
    let sample_count = (f64::from(cap) / STEP).ceil() as usize;
    for sample in 1..=sample_count {
        let distance = ((sample as f64 * STEP) as f32).min(cap);
        if !under_ground(distance) {
            if distance == cap {
                break;
            }
            clear = distance;
            continue;
        }
        let mut blocked = distance;
        for _ in 0..BISECTIONS {
            let middle = clear + 0.5 * (blocked - clear);
            if middle == clear || middle == blocked {
                break;
            }
            if under_ground(middle) {
                blocked = middle;
            } else {
                clear = middle;
            }
        }
        return Some(blocked);
    }
    None
}

/// Intersect a ray with an AABB, returning `true` if any hit exists in `[min_t, max_t]`.
pub(crate) fn ray_hits_aabb(
    origin: Vec3,
    inv_dir: Vec3,
    min: Vec3,
    max: Vec3,
    min_t: f32,
    max_t: f32,
) -> bool {
    let t0 = (min - origin) * inv_dir;
    let t1 = (max - origin) * inv_dir;
    let tmin = t0.min(t1).max_element().max(min_t);
    let tmax = t0.max(t1).min_element().min(max_t);
    tmax >= tmin
}

/// Find the nearest ray-triangle hit in `[min_t, cap]`.
/// Matches `bake_locational_light_occlusion.py`: CCW front faces have `e1 · (dir × e2) > 0`.
pub(crate) fn trace_triangles(
    origin: Vec3,
    direction: Vec3,
    min_t: f32,
    cap: f32,
    front_only: bool,
    triangles: &[[Vec3; 3]],
) -> Option<f32> {
    let mut best = cap;
    let mut hit = false;
    for &[a, b, c] in triangles {
        let edge1 = b - a;
        let edge2 = c - a;
        let across = direction.cross(edge2);
        let det = edge1.dot(across);
        if front_only {
            if det <= 1e-9 {
                continue;
            }
        } else if det.abs() < 1e-9 {
            continue;
        }
        let inv_det = 1.0 / det;
        let shift = origin - a;
        let u = shift.dot(across) * inv_det;
        if !(0.0..=1.0).contains(&u) {
            continue;
        }
        let along = shift.cross(edge1);
        let v = direction.dot(along) * inv_det;
        if v < 0.0 || u + v > 1.0 {
            continue;
        }
        let t = edge2.dot(along) * inv_det;
        if t >= min_t && t <= best {
            best = t;
            hit = true;
        }
    }
    hit.then_some(best)
}

fn ray_direction(index: usize) -> Vec3 {
    let face = index / FACE_TEXELS;
    let texel = index % FACE_TEXELS;
    let u = (texel % FACE_SIZE) as f32;
    let v = (texel / FACE_SIZE) as f32;
    let u = (u - 1.0) * (2.0 / 3.0);
    let v = (v - 1.0) * (2.0 / 3.0);
    let direction = match face {
        0 => Vec3::new(1.0, -v, -u),
        1 => Vec3::new(-1.0, -v, u),
        2 => Vec3::new(u, 1.0, v),
        3 => Vec3::new(u, -1.0, -v),
        4 => Vec3::new(u, -v, 1.0),
        5 => Vec3::new(-u, -v, -1.0),
        _ => unreachable!("cubemap ray index out of bounds"),
    };
    direction.normalize()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn ray_order_uses_cube_face_axes_and_row_major_texel_centers() {
        let face_centers = [
            Vec3::X,
            Vec3::NEG_X,
            Vec3::Y,
            Vec3::NEG_Y,
            Vec3::Z,
            Vec3::NEG_Z,
        ];
        let top_left = [
            Vec3::new(3.0, 2.0, 2.0),
            Vec3::new(-3.0, 2.0, -2.0),
            Vec3::new(-2.0, 3.0, -2.0),
            Vec3::new(-2.0, -3.0, 2.0),
            Vec3::new(-2.0, 2.0, 3.0),
            Vec3::new(2.0, 2.0, -3.0),
        ];
        for face in 0..face_centers.len() {
            assert_eq!(ray_direction(face * FACE_TEXELS + 4), face_centers[face]);
            assert!(
                ray_direction(face * FACE_TEXELS).abs_diff_eq(top_left[face].normalize(), 1e-6)
            );
        }
        let mut directions = Vec::new();
        trace_local_light_occlusion(Vec3::ZERO, 2.0, |direction, cap| {
            assert_eq!(cap, 2.0);
            assert!((direction.length_squared() - 1.0).abs() < 1e-6);
            assert!(!directions.contains(&direction));
            directions.push(direction);
            None
        })
        .unwrap();
        assert_eq!(directions.len(), 54);
    }

    #[test]
    fn bounds_keep_full_hit_distances_and_clear_rays_reach_the_cap() {
        let center = Vec3::new(4.0, -3.0, 2.0);
        let clear = trace_local_light_occlusion(center, 8.0, |_, _| None).unwrap();
        assert_eq!(clear.ray_check_r8, [255; 54]);
        assert_eq!(clear.min, center - Vec3::splat(8.0));
        assert_eq!(clear.max, center + Vec3::splat(8.0));

        let blocked = trace_local_light_occlusion(center, 8.0, |_, _| Some(4.0)).unwrap();
        assert_eq!(blocked.ray_check_r8, [127; 54]);
        assert_eq!(blocked.min, center - Vec3::splat(4.0));
        assert_eq!(blocked.max, center + Vec3::splat(4.0));

        let one_corner_clear = trace_local_light_occlusion(Vec3::ZERO, 20.0, |direction, _| {
            if direction == ray_direction(2 * FACE_TEXELS + 2) {
                None
            } else {
                Some(0.0)
            }
        })
        .unwrap();
        assert_eq!(one_corner_clear.ray_check_r8[2 * FACE_TEXELS + 2], 255);
        assert!((one_corner_clear.max.y - 20.0 * 3.0 / 17.0_f32.sqrt()).abs() < 2e-6);
    }

    #[test]
    fn heightfield_brackets_the_first_crossing_and_cuts_queries_at_hit() {
        // A rising planar ground meets the horizontal ray before its cap.
        let mut samples = 0;
        let hit = trace_heightfield(Vec3::Y, Vec3::X, 20.0, |xz| {
            samples += 1;
            Some(3.0 * xz.x)
        })
        .unwrap();
        assert!((hit - 1.0 / 3.0).abs() < 0.000007);
        assert!(samples <= 1 + 14 + 12);
    }

    #[test]
    fn heightfield_handles_vertical_rays_contact_and_missing_ground() {
        let mut samples = 0;
        assert_eq!(
            trace_heightfield(Vec3::Y, Vec3::NEG_Y, 1.0, |_| {
                samples += 1;
                Some(0.0)
            }),
            Some(1.0),
        );
        assert_eq!(samples, 1);
        assert_eq!(
            trace_heightfield(Vec3::Y, Vec3::NEG_Y, 0.9, |_| Some(0.0)),
            None
        );
        assert_eq!(
            trace_heightfield(Vec3::Y, Vec3::Y, 2.0, |_| Some(0.0)),
            None
        );
        assert_eq!(
            trace_heightfield(Vec3::ZERO, Vec3::X, 1.0, |_| Some(0.0)),
            Some(0.0)
        );
        assert_eq!(trace_heightfield(Vec3::Y, Vec3::NEG_Y, 2.0, |_| None), None);
        assert_eq!(
            trace_heightfield(Vec3::Y, Vec3::X, 0.1, |_| Some(f32::INFINITY)),
            None
        );
        assert_eq!(
            trace_heightfield(Vec3::Y, Vec3::ZERO, 2.0, |_| Some(0.0)),
            None
        );
    }

    #[test]
    fn rejects_invalid_inputs_and_hits() {
        assert_eq!(
            trace_local_light_occlusion(Vec3::splat(f32::NAN), 1.0, |_, _| None),
            Err(OcclusionInputError::InvalidCenter),
        );
        assert_eq!(
            trace_local_light_occlusion(Vec3::ZERO, 0.0, |_, _| None),
            Err(OcclusionInputError::InvalidCap),
        );
        for distance in [-1.0, 2.0, f32::INFINITY, f32::NAN] {
            assert!(matches!(
                trace_local_light_occlusion(Vec3::ZERO, 1.0, |_, _| Some(distance)),
                Err(OcclusionInputError::InvalidHit { ray_index: 0, .. }),
            ));
        }
    }

    #[test]
    fn triangle_tracer_respects_front_face_min_t_and_nearest_hit() {
        // CCW triangle at z = -2 facing +Z (toward origin along -Z ray).
        let near = [
            Vec3::new(-1.0, -1.0, -2.0),
            Vec3::new(1.0, -1.0, -2.0),
            Vec3::new(0.0, 1.0, -2.0),
        ];
        // Back-facing triangle at z = -1 facing -Z (away from origin).
        let back = [
            Vec3::new(-1.0, -1.0, -1.0),
            Vec3::new(0.0, 1.0, -1.0),
            Vec3::new(1.0, -1.0, -1.0),
        ];
        let hit = trace_triangles(Vec3::ZERO, Vec3::NEG_Z, 0.02, 20.0, true, &[back, near]);
        assert!((hit.unwrap() - 2.0).abs() < 1e-6);
        let both = trace_triangles(Vec3::ZERO, Vec3::NEG_Z, 0.02, 20.0, false, &[back, near]);
        assert!((both.unwrap() - 1.0).abs() < 1e-6);
        assert_eq!(trace_triangles(Vec3::ZERO, Vec3::NEG_Z, 2.5, 20.0, true, &[near]), None);
    }
}
