//! Fixed-camera asset-only control for the near Wii U height clipmap.

use std::collections::HashMap;

use asset_format::terrain::{TileId, hght};
use bevy::math::{DVec2, Vec2};

use super::HeightSampler;

const SIDE: usize = 1024;
// Near terrain and the cached snow grass summary bind layer 7, mip 1.
const MIP_SIDE: usize = SIDE / 2;
const NEAR_SPAN: f64 = 125.0;
const PARENT_SPAN: f64 = 250.0;
const FIELD_ORIGIN: f64 = -8000.0;
const SOURCE_LOD: u8 = 7;
// Blend to the streamed mesh near the non-periodic world boundary of the snapshot.
const EDGE_BLEND_METRES: f32 = 4.0;

#[derive(Debug)]
struct Window {
    origin: DVec2,
    tile_min: DVec2,
    uv: DVec2,
    seam: [usize; 2],
    parent_quadrant: [usize; 2],
}

impl Window {
    fn new(eye: DVec2, span: f64) -> Self {
        let step = span / 63.0;
        let base = FIELD_ORIGIN - NEAR_SPAN / (4.0 * 63.0);
        let relative = (eye - span / 2.0 - base) / step;
        let index = DVec2::new(relative.x.round_ties_even(), relative.y.round_ties_even());
        let origin = index * step + base;
        let tile = ((origin - FIELD_ORIGIN) / span).floor();
        let tile_min = tile * span + FIELD_ORIGIN;
        let uv = (origin - FIELD_ORIGIN) / span + 0.5 / SIDE as f64;
        let seam = uv
            .to_array()
            .map(|v| ((v * SIDE as f64).floor() as i64).rem_euclid(SIDE as i64) as usize);
        let parent_quadrant = tile
            .to_array()
            .map(|v| ((v as i64 + 1).rem_euclid(2) as usize) * (SIDE / 2));
        Self {
            origin,
            tile_min,
            uv,
            seam,
            parent_quadrant,
        }
    }

    fn seed_axis(&self, index: usize, axis: usize) -> f64 {
        let unwrapped = index + usize::from(index < self.seam[axis]) * SIDE;
        self.tile_min[axis] + unwrapped as f64 * (PARENT_SPAN / (SIDE - 1) as f64)
    }
}

#[derive(Debug)]
pub(crate) struct HeightClipmap {
    window: Window,
    codes: Box<[u16]>,
}

impl HeightClipmap {
    pub(crate) fn from_assets(sampler: &HeightSampler, eye: Vec2) -> Option<Self> {
        let eye = eye.as_dvec2();
        let window = Window::new(eye, NEAR_SPAN);
        let parent = Window::new(eye, PARENT_SPAN);
        let xs: Vec<_> = (0..SIDE).map(|i| parent.seed_axis(i, 0) as f32).collect();
        let zs: Vec<_> = (0..SIDE).map(|i| parent.seed_axis(i, 1) as f32).collect();
        let mut tiles = HashMap::new();
        let mut seed = Vec::with_capacity(SIDE * SIDE);
        for z in zs {
            for &x in &xs {
                let tile = TileId::containing(SOURCE_LOD, x, z)?;
                let (source, heights) = tiles
                    .entry(tile)
                    .or_insert_with(|| sampler.finest_covering(tile))
                    .as_ref()?;
                let (min_x, min_z) = source.world_min();
                let step = (asset_format::terrain::TILE_SAMPLES - 1) as f32 / source.world_size();
                seed.push(hght::world_to_raw(
                    heights.sample((x - min_x) * step, (z - min_z) * step),
                ));
            }
        }
        let x = parent_taps(window.parent_quadrant[0], window.seam[0]);
        let z = parent_taps(window.parent_quadrant[1], window.seam[1]);
        let mut codes = Vec::with_capacity(seed.len());
        for (z0, z1, wz) in z {
            for &(x0, x1, wx) in &x {
                let sample = |x, z: usize| u32::from(seed[z * SIDE + x]);
                let top = sample(x0, z0) * (4 - wx) + sample(x1, z0) * wx;
                let bottom = sample(x0, z1) * (4 - wx) + sample(x1, z1) * wx;
                codes.push(((top * (4 - wz) + bottom * wz + 8) / 16) as u16);
            }
        }
        let mut mip = Vec::with_capacity(MIP_SIDE * MIP_SIDE);
        for z in (0..SIDE).step_by(2) {
            for x in (0..SIDE).step_by(2) {
                let first = z * SIDE + x;
                let sum = u32::from(codes[first])
                    + u32::from(codes[first + 1])
                    + u32::from(codes[first + SIDE])
                    + u32::from(codes[first + SIDE + 1]);
                mip.push(((sum + 2) / 4) as u16);
            }
        }
        Some(Self {
            window,
            codes: mip.into_boxed_slice(),
        })
    }

    pub(crate) fn blend(&self, world: Vec2, base: f32) -> f32 {
        let local = world.as_dvec2() - self.window.origin;
        let edge = local.min(DVec2::splat(NEAR_SPAN) - local).min_element() as f32;
        if edge <= 0.0 {
            return base;
        }
        let uv = local * (((SIDE - 1) as f64 / SIDE as f64) / NEAR_SPAN) + self.window.uv;
        let texel = uv * MIP_SIDE as f64 - 0.5;
        let floor = texel.floor();
        let f = (texel - floor).as_vec2();
        let [x, z] = floor
            .to_array()
            .map(|v| (v as i64).rem_euclid(MIP_SIDE as i64) as usize);
        let next = |axis| (axis + 1) % MIP_SIDE;
        let at = |x, z: usize| f32::from(self.codes[z * MIP_SIDE + x]);
        let top = (at(next(x), z) - at(x, z)) * f.x + at(x, z);
        let bottom = (at(next(x), next(z)) - at(x, next(z))) * f.x + at(x, next(z));
        let clip = hght::raw_to_world(((bottom - top) * f.y + top).round() as u16);
        let weight = (edge / EDGE_BLEND_METRES).min(1.0);
        base + (clip - base) * weight
    }
}

fn parent_taps(offset: usize, seam: usize) -> Vec<(usize, usize, u32)> {
    (0..SIDE)
        .map(|index| {
            let source = (index as isize - 1).div_euclid(2)
                + offset as isize
                + if index >= seam {
                    (SIDE / 2) as isize
                } else {
                    0
                };
            let first = source.rem_euclid(SIDE as isize) as usize;
            (first, (first + 1) % SIDE, 3 - 2 * (index % 2) as u32)
        })
        .collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn near_window_and_parent_taps_match_the_registered_snow_lattice() {
        let window = Window::new(DVec2::new(-3672.244873, -2806.903564), NEAR_SPAN);
        assert_eq!(window.seam, [126, 45]);
        assert_eq!(window.parent_quadrant, [512, 0]);
        let taps = parent_taps(0, 126);
        assert_eq!(taps[0], (1023, 0, 3));
        assert_eq!(taps[125], (62, 63, 1));
        assert_eq!(taps[126], (574, 575, 3));
    }
}
