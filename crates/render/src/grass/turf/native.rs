//! Native packed DrawTurf template and fixed-camera terrain-summary control.
use std::collections::HashMap;

use asset_format::terrain;
use bevy::asset::RenderAssetUsages;
use bevy::mesh::{PrimitiveTopology, VertexAttributeValues};
use bevy::prelude::*;
use serde::Deserialize;

use super::Tile;
use crate::grass::{buffer::SeadRandom, wind::SwellTexture};
use crate::heights::{BakedSummaryLayout, HeightSampler};

const TEMPLATE_SIZE: usize = super::MAX_PER_TILE;
const SUMMARY_PITCH: f32 = 0.375;

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub(super) struct DrawRange {
    first_triangle: usize,
    morton_order: bool,
    length_focus_uv: [f32; 2],
    blade_dimensions: Option<[f32; 2]>,
    blade_colors: Option<[[f32; 3]; 2]>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub(super) struct Native {
    template: usize,
    eye: [f32; 3],
    summary_origin: [f32; 2],
    summary_baked_layout: Option<BakedSummaryLayout>,
    #[serde(default)]
    summary_sample_shift_m: [f32; 2],
    length_focus_uv: [f32; 2],
    wind_strength: f32,
    wind_phase: f32,
    sample_directions_xz: [[f32; 2]; 2],
    wind_basis: [[f32; 2]; 2],
    base_color: [f32; 3],
    tip_color: [f32; 3],
}

impl Native {
    pub(super) fn build(
        &self,
        terrain: &HeightSampler,
        tiles: &[Tile],
    ) -> Result<Vec<Mesh>, String> {
        let finite = self
            .eye
            .iter()
            .chain(&self.summary_origin)
            .chain(&self.summary_sample_shift_m)
            .chain(&self.length_focus_uv)
            .chain(self.sample_directions_xz.iter().flatten())
            .chain(self.wind_basis.iter().flatten())
            .chain(&self.base_color)
            .chain(&self.tip_color)
            .all(|v| v.is_finite());
        if self.template > 1
            || !finite
            || !self.wind_phase.is_finite()
            || !(0.0..=1.0).contains(&self.wind_strength)
            || self
                .summary_baked_layout
                .is_some_and(|layout| layout.max_lod > terrain::MAX_LOD || layout.mip > 3)
            || tiles.iter().any(|tile| tile.bins.is_some())
        {
            return Err("invalid DrawTurf control parameters or binned tile".into());
        }
        let templates = templates();
        let template = &templates[self.template];
        let mut sorted = template.clone();
        sorted.sort_by_key(morton_bin);
        let swell = SwellTexture::new();
        let mut summary = Summary {
            terrain,
            origin: Vec2::from_array(self.summary_origin),
            baked_layout: self.summary_baked_layout,
            sample_shift: Vec2::from_array(self.summary_sample_shift_m),
            samples: HashMap::new(),
        };
        let meshes: Vec<Mesh> = tiles
            .iter()
            .map(|tile| self.mesh(&mut summary, &swell, tile, template, &sorted))
            .collect::<Result<_, _>>()?;
        if let Some(path) = std::env::var_os("BOTW_TURF_SUMMARY_TRACE") {
            // Export exactly the independent grid texels consumed by this
            // fixture. The renderer never imports the native height readback.
            let mut cells: Vec<_> = summary
                .samples
                .iter()
                .map(|(cell, (value, height))| {
                    (
                        cell.to_array(),
                        terrain::hght::world_to_raw(value.z),
                        *height,
                    )
                })
                .collect();
            cells.sort_unstable_by_key(|(cell, _, _)| *cell);
            let height_codes: Vec<_> = cells.iter().map(|(cell, code, _)| (*cell, *code)).collect();
            let height_source_m: Vec<_> = cells
                .iter()
                .map(|(cell, _, height)| (*cell, *height))
                .collect();
            let record = serde_json::json!({
                "origin": self.summary_origin,
                "pitch_m": SUMMARY_PITCH,
                "height_codes": height_codes,
                "height_source_m": height_source_m,
            });
            let data = serde_json::to_vec(&record).map_err(|error| error.to_string())?;
            std::fs::write(path, data).map_err(|error| error.to_string())?;
        }
        if let Some(path) = std::env::var_os("BOTW_TURF_GEOMETRY_TRACE") {
            let draws = tiles
                .iter()
                .zip(&meshes)
                .map(|(tile, mesh)| {
                    let Some(VertexAttributeValues::Float32x3(positions)) =
                        mesh.attribute(Mesh::ATTRIBUTE_POSITION)
                    else {
                        return Err("missing Float32x3 DrawTurf positions".to_string());
                    };
                    Ok(serde_json::json!({
                        "origin": tile.origin,
                        "first_triangle": tile.native_draw.as_ref().map_or(0, |draw| draw.first_triangle),
                        "morton_order": tile.native_draw.as_ref().is_some_and(|draw| draw.morton_order),
                        "positions": positions,
                    }))
                })
                .collect::<Result<Vec<_>, String>>()?;
            let data = serde_json::to_vec(&draws).map_err(|error| error.to_string())?;
            std::fs::write(path, data).map_err(|error| error.to_string())?;
        }
        Ok(meshes)
    }

    fn mesh(
        &self,
        summary: &mut Summary,
        swell: &SwellTexture,
        tile: &Tile,
        template: &[[u8; 6]],
        sorted: &[[u8; 6]],
    ) -> Result<Mesh, String> {
        let (sequence, first, focus) = match tile.native_draw.as_ref() {
            Some(draw) => (
                if draw.morton_order { sorted } else { template },
                draw.first_triangle,
                Vec2::from_array(draw.length_focus_uv),
            ),
            None => (template, 0, Vec2::from_array(self.length_focus_uv)),
        };
        if !focus.is_finite() || first > sequence.len().saturating_sub(tile.triangles) {
            return Err("invalid DrawTurf template range or length focus".into());
        }
        let [half_width, length_scale] = tile
            .native_draw
            .as_ref()
            .and_then(|draw| draw.blade_dimensions)
            .unwrap_or([0.012, 0.1]);
        let [base_color, tip_color] = tile
            .native_draw
            .as_ref()
            .and_then(|draw| draw.blade_colors)
            .unwrap_or([self.base_color, self.tip_color]);
        if ![half_width, length_scale]
            .into_iter()
            .all(|value| value.is_finite() && value > 0.0)
            || !base_color.into_iter().chain(tip_color).all(f32::is_finite)
        {
            return Err("invalid DrawTurf blade dimensions or colors".into());
        }
        let records = &sequence[first..first + tile.triangles];
        let count = tile.triangles * 3;
        let mut positions = Vec::with_capacity(count);
        let mut normals = Vec::with_capacity(count);
        let mut colors = Vec::with_capacity(count);
        let eye = Vec3::from_array(self.eye);
        let origin = Vec2::from_array(tile.origin);
        for &[x, z, phase, length, lean_x, lean_z] in records {
            let uv = unpack_uv(x, z);
            let xz = origin + (2.0 * uv - 0.5) * super::SIZE;
            let (height, normal) = summary
                .surface(xz)
                .ok_or_else(|| format!("missing DrawTurf terrain near {xz}"))?;
            let root = Vec3::new(xz.x, height, xz.y);
            let to_root = root - eye;
            let fade = (10.0 * normal.y - 6.0).clamp(0.0, 1.0);
            let side = Vec2::new(-to_root.z, to_root.x).normalize_or_zero() * (half_width * fade);
            let relative = uv - focus;
            let length = f32::from(length) / 255.0
                * length_scale
                * (3.0 - 2.5 * relative.length_squared()).max(1.0);
            let phase = f32::from(phase) / 255.0;
            let scroll = phase * 0.224_265_53 + self.wind_phase * 403.677_95;
            let pulse = (phase + self.wind_phase) * 314.159_27;
            let strength = self.wind_strength;
            let oscillation = 0.01 * (2.0 * strength.min(1.0 - strength)) * pulse.sin()
                + 0.028_572 * (strength - 0.3).max(0.0) * (4.0 * pulse).sin();
            let mut bend = Vec2::ZERO;
            for (direction, basis) in self.sample_directions_xz.iter().zip(self.wind_basis) {
                let u = (scroll - xz.dot(Vec2::from_array(*direction))) * 0.022_295;
                let wave = swell.sample_mirrored(Vec2::new(u, strength));
                bend += (oscillation + length * 5.0 * wave) * Vec2::from_array(basis);
            }

            // SI-GRS-12 control uses the undisturbed small mow texel 127/127
            // and white wide mow. Terrain comes from the viewer's baked tiles.
            let mow = Vec2::new(-1.0, 1.0) / 255.0;
            let lean = Vec2::new(f32::from(lean_x as i8), f32::from(lean_z as i8)) / 127.0;
            let tip_xz = bend + 0.5 * length * (mow + 2.0 * lean);
            let tip = Vec3::new(tip_xz.x, length * (1.0 - mow.length_squared()), tip_xz.y)
                .normalize_or_zero()
                * (length * fade * (to_root.length_squared() + 0.1).clamp(0.0, 1.1));
            let side = Vec3::new(side.x, 0.0, side.y);
            for (position, rgb) in [
                (root - side, base_color),
                (root + side, base_color),
                (root + tip, tip_color),
            ] {
                positions.push(position.to_array());
                normals.push(normal.to_array());
                colors.push([rgb[0], rgb[1], rgb[2], 1.0]);
            }
        }
        Ok(Mesh::new(
            PrimitiveTopology::TriangleList,
            RenderAssetUsages::RENDER_WORLD,
        )
        .with_inserted_attribute(Mesh::ATTRIBUTE_POSITION, positions)
        .with_inserted_attribute(Mesh::ATTRIBUTE_NORMAL, normals)
        .with_inserted_attribute(Mesh::ATTRIBUTE_COLOR, colors)
        // World-space deformation has already been applied to these vertices.
        .with_inserted_attribute(Mesh::ATTRIBUTE_UV_0, vec![[0.0; 2]; count]))
    }
}

struct Summary<'a> {
    terrain: &'a HeightSampler,
    origin: Vec2,
    baked_layout: Option<BakedSummaryLayout>,
    sample_shift: Vec2,
    samples: HashMap<IVec2, (Vec3, f32)>,
}

impl Summary<'_> {
    fn surface(&mut self, world: Vec2) -> Option<(f32, Vec3)> {
        let point = (world - self.origin) / SUMMARY_PITCH - 0.5;
        let cell = point.floor().as_ivec2();
        let f = point - cell.as_vec2();
        let samples = [
            self.texel(cell)?,
            self.texel(cell + IVec2::X)?,
            self.texel(cell + IVec2::Y)?,
            self.texel(cell + IVec2::ONE)?,
        ];
        let s = samples[0]
            .lerp(samples[1], f.x)
            .lerp(samples[2].lerp(samples[3], f.x), f.y);
        let n = s.xy() * 2.0 - 1.0;
        let normal = Vec3::new(n.x, (1.0 - n.length_squared()).max(0.0).sqrt(), n.y);
        let height = terrain::hght::raw_to_world(terrain::hght::world_to_raw(s.z));
        Some((height, normal))
    }

    fn texel(&mut self, cell: IVec2) -> Option<Vec3> {
        if let Some((value, _)) = self.samples.get(&cell) {
            return Some(*value);
        }
        let world = self.origin + (cell.as_vec2() + 0.5) * SUMMARY_PITCH;
        let height = |offset: Vec2| {
            let p = world + offset * SUMMARY_PITCH;
            self.terrain.visual_height_at(p, true)
        };
        let slope_x = height(-Vec2::X)? - height(Vec2::X)?;
        let slope_z = height(-Vec2::Y)? - height(Vec2::Y)?;
        let n = Vec3::new(slope_x, 2.0 * SUMMARY_PITCH, slope_z).normalize();
        let unorm = |x: f32| ((x * 0.5 + 0.5) * 65535.0).round() / 65535.0;
        // Change only summary B for the local height-source A/B. Keep the
        // previous normal reconstruction to isolate root displacement.
        let point = world + self.sample_shift;
        let height = match self.baked_layout {
            Some(layout) => self.terrain.baked_summary_height(point, layout)?,
            None => self.terrain.visual_height_at(point, true)?,
        };
        let h = terrain::hght::raw_to_world(terrain::hght::world_to_raw(height));
        let result = Vec3::new(unorm(n.x), unorm(n.z), h);
        self.samples.insert(cell, (result, height));
        Some(result)
    }
}

fn morton_bin(record: &[u8; 6]) -> u8 {
    let [x, z] = [record[0], record[1]].map(|code| (code.saturating_sub(64) / 32).min(3));
    (x & 1) | ((z & 1) << 1) | ((x & 2) << 1) | ((z & 2) << 2)
}

pub(super) fn unpack_uv(x: u8, z: u8) -> Vec2 {
    Vec2::new(f32::from(x), f32::from(z)) / 255.0
}

pub(super) fn templates() -> [Vec<[u8; 6]>; 2] {
    use crate::grass::buffer::{cluster_centers, gaussian_pair};

    let mut rng = SeadRandom::new(0x0123_4567);
    let centers = cluster_centers();
    [false, true].map(|clustered| {
        let mut accepted = Vec::with_capacity(TEMPLATE_SIZE);
        let mut occupied = [false; 128 * 128];
        while accepted.len() < TEMPLATE_SIZE {
            let index = rng.below(if clustered { 5 } else { 1 }) as usize;
            let spread = gaussian_pair(&mut rng);
            let local = if clustered {
                0.5 * spread + centers[index]
            } else {
                spread
            };
            let root =
                ((local * (1.0 / 6.0) + 0.5).clamp(Vec2::ZERO, Vec2::ONE) * 255.0).as_uvec2();
            let lean = Vec2::new(rng.unit(), rng.unit()) - 0.5;
            let lean = lean * (127.0 / (1.0 + lean.length_squared()).sqrt());
            let phase = rng.below(256) as u8;
            let attenuation = if clustered {
                (1.0 - 0.5 * spread.length()).clamp(0.2, 1.0)
            } else {
                1.0
            };
            let length = ((0.8 * attenuation + 0.2 * rng.unit()) * 255.0) as u8;
            let key = ((root.y & 127) * 128 + (root.x & 127)) as usize;
            if !occupied[key] {
                occupied[key] = true;
                accepted.push([
                    root.x as u8,
                    root.y as u8,
                    phase,
                    length,
                    lean.x as i8 as u8,
                    lean.y as i8 as u8,
                ]);
            }
        }
        accepted
    })
}

#[cfg(test)]
mod tests {
    #[test]
    fn both_drawturf_templates_match_the_verified_payloads() {
        let digests = super::templates().map(|mut records| {
            let digest = |records: &[[u8; 6]]| {
                records
                    .iter()
                    .flatten()
                    .fold(0xcbf2_9ce4_8422_2325u64, |hash, byte| {
                        (hash ^ u64::from(*byte)).wrapping_mul(0x100_0000_01b3)
                    })
            };
            let unsorted = digest(&records);
            records.sort_by_key(super::morton_bin);
            [unsorted, digest(&records)]
        });
        assert_eq!(
            digests,
            [
                [0xe849_434d_0db3_15ee, 0xbda6_f2ef_2a93_cbe2],
                [0x3e77_e529_d875_65bb, 0x5e97_bd92_82c2_e9b7],
            ],
        );
    }
}
