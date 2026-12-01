//! Fixed-camera field geometry experiment for TeraFlower DrawCross. The fixture
//! supplies per-tile draw state. Meshes are generated against baked terrain.

use std::collections::HashMap;
use std::path::Path;

use asset_format::{paths, terrain, texture::Texture};
use bevy::asset::{RenderAssetUsages, load_internal_asset, uuid_handle};
use bevy::image::{ImageAddressMode, ImageFilterMode, ImageSampler, ImageSamplerDescriptor};
use bevy::light::NotShadowCaster;
use bevy::mesh::{Indices, PrimitiveTopology};
use bevy::pbr::{ExtendedMaterial, MaterialExtension};
use bevy::prelude::*;
use bevy::render::render_resource::AsBindGroup;
use bevy::shader::ShaderRef;
use serde::Deserialize;

use super::{scatter, wind::SwellTexture};
use crate::heights::{BakedSummaryLayout, HeightSampler};

pub(crate) const CROSS_CARD_SHADER: Handle<Shader> =
    uuid_handle!("7c04fae4-300b-4675-b620-3cdeae21c014");

#[derive(Component)]
pub(crate) struct CrossCardGeometry;

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct State {
    wind: Wind,
    /// Distance multiplier and subtractand of the near fade.
    near_fade: [f32; 2],
    /// SI-GRS-11: an opt-in displacement of the synthesized terrain
    /// summary lookup for fixed-camera A/B. Blade anchors stay in place.
    #[serde(default)]
    summary_sample_shift_m: [f32; 2],
    /// SI-GRS-11: local replay control for a world-aligned RGBA16 summary.
    #[serde(default)]
    summary_rgba16: Option<std::path::PathBuf>,
    /// SI-GRS-11: hold recorded height fixed while testing baked normals.
    #[serde(default)]
    summary_use_baked_normals: bool,
    /// SI-GRS-11: hold recorded normals fixed while testing baked heights.
    #[serde(default)]
    summary_use_baked_heights: bool,
    /// Opt-in B-channel phase for the recorded-summary comparison.
    #[serde(default)]
    summary_baked_height_texel_centers: bool,
    /// Optional source resolution for the independently generated B channel.
    #[serde(default)]
    summary_baked_layout: Option<BakedSummaryLayout>,
    /// Recompute density for clipped tiles using the camera and baked heights.
    #[serde(default)]
    density_from_terrain: bool,
    tiles: Vec<Tile>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Wind {
    power: f32,
    phase: f32,
    directions: [[f32; 2]; 2],
    weighted_directions: [[f32; 2]; 2],
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Tile {
    origin: [f32; 2],
    clustered: bool,
    /// Morton bins issued for a clipped tile. Null selects the full template.
    bin_mask: Option<u16>,
    density: f32,
    /// Metres at full size, atlas height at full size.
    size: [f32; 2],
    center_height: f32,
    corner_heights: [f32; 4],
    top_colors: [[f32; 3]; 4],
    bottom_colors: [[f32; 3]; 4],
}

pub struct CrossCardFixture {
    texture: Image,
    mesh: Mesh,
    cards: usize,
}

impl CrossCardFixture {
    pub fn read(
        path: &Path,
        assets: &Path,
        sampler: &HeightSampler,
        camera: [f32; 5],
        vertical_fov: f32,
    ) -> Result<Self, String> {
        let mut state: State = serde_json::from_slice(&std::fs::read(path).map_err(|e| e.to_string())?)
            .map_err(|e| e.to_string())?;
        if state.tiles.is_empty()
            || !camera[..3].iter().all(|v| v.is_finite())
            || !state.summary_sample_shift_m.iter().all(|v| v.is_finite())
            || state.tiles.iter().any(|tile| {
                !(0.0..=1.0).contains(&tile.density)
                    || (tile.bin_mask.is_none() && tile.density != 1.0)
                    || tile.size.iter().any(|&size| size <= 0.0)
            })
        {
            return Err("invalid cross-card tile density, size, camera or summary shift".into());
        }
        if (state.summary_use_baked_normals || state.summary_use_baked_heights)
            && state.summary_rgba16.is_none()
        {
            return Err("a mixed summary requires summary_rgba16".into());
        }
        if state.summary_baked_height_texel_centers && !state.summary_use_baked_heights {
            return Err(
                "summary_baked_height_texel_centers requires summary_use_baked_heights".into(),
            );
        }
        if let Some(layout) = state.summary_baked_layout
            && (layout.max_lod > terrain::MAX_LOD
                || layout.mip > 3
                || state.summary_baked_height_texel_centers
                || (state.summary_rgba16.is_some() && !state.summary_use_baked_heights))
        {
            return Err("invalid baked summary layout or conflicting summary height inputs".into());
        }
        let native_atlas = assets.join(paths::GRASS_CROSS);
        let atlas = if native_atlas.exists() {
            Texture::read(&native_atlas)
        } else {
            // SI-GRS-11: compatible with older bakes. Their mip 0 matches
            // the original atlas, while lower levels were rebuilt.
            Texture::read(&assets.join(paths::GRASS_TUFT))
        }
        .map_err(|e| e.to_string())?;
        let mut texture =
            crate::texture::gpu_image(&atlas, true).ok_or("unsupported cross-card texture")?;
        texture.sampler = ImageSampler::Descriptor(ImageSamplerDescriptor {
            address_mode_u: ImageAddressMode::Repeat,
            address_mode_v: ImageAddressMode::Repeat,
            mag_filter: ImageFilterMode::Linear,
            min_filter: ImageFilterMode::Linear,
            mipmap_filter: ImageFilterMode::Nearest,
            ..default()
        });
        let eye = Vec3::new(camera[0], camera[1], camera[2]);
        if state.density_from_terrain {
            let projection_y = (vertical_fov * 0.5).tan().recip();
            for tile in &mut state.tiles {
                if tile.bin_mask.is_some() {
                    tile.density =
                        baked_density(sampler, Vec2::from_array(tile.origin), eye, projection_y)?;
                }
            }
        }
        let summary = state
            .summary_rgba16
            .as_ref()
            .map(|source| {
                if state.summary_sample_shift_m != [0.0; 2] {
                    return Err("a recorded summary cannot use the baked sample shift".into());
                }
                let folder = path.parent().unwrap_or_else(|| Path::new("."));
                HeightSummary::read(&folder.join(source))
            })
            .transpose()?;
        let (mesh, cards) = make_mesh(&state, sampler, summary.as_ref(), eye)?;
        Ok(Self {
            texture,
            mesh,
            cards,
        })
    }

    pub fn install(self, app: &mut App) {
        load_internal_asset!(
            app,
            CROSS_CARD_SHADER,
            "../grass_scatter.wgsl",
            Shader::from_wgsl
        );
        app.add_plugins(MaterialPlugin::<CrossMaterial>::default());
        let texture = app
            .world_mut()
            .resource_mut::<Assets<Image>>()
            .add(self.texture);
        let mesh = app
            .world_mut()
            .resource_mut::<Assets<Mesh>>()
            .add(self.mesh);
        let material = app
            .world_mut()
            .resource_mut::<Assets<CrossMaterial>>()
            .add(CrossMaterial {
                base: StandardMaterial {
                    alpha_mode: AlphaMode::Mask(0.5),
                    cull_mode: None,
                    ..default()
                },
                extension: CrossExtension { texture },
            });
        app.world_mut().spawn((
            Name::new("DrawCross fixture"),
            Mesh3d(mesh),
            MeshMaterial3d(material),
            Transform::default(),
            NotShadowCaster,
            CrossCardGeometry,
        ));
        info!(
            "DrawCross fixture: {} procedural cards terrain-aligned",
            self.cards
        );
    }
}

type CrossMaterial = ExtendedMaterial<StandardMaterial, CrossExtension>;

#[derive(Asset, AsBindGroup, TypePath, Clone, Debug)]
struct CrossExtension {
    #[texture(100)]
    #[sampler(101)]
    texture: Handle<Image>,
}

impl MaterialExtension for CrossExtension {
    fn vertex_shader() -> ShaderRef {
        CROSS_CARD_SHADER.into()
    }
    fn fragment_shader() -> ShaderRef {
        CROSS_CARD_SHADER.into()
    }
    fn enable_prepass() -> bool {
        false
    }
    fn enable_shadows() -> bool {
        false
    }
}

fn baked_density(
    sampler: &HeightSampler,
    origin: Vec2,
    eye: Vec3,
    projection_y: f32,
) -> Result<f32, String> {
    let size = super::buffer::TUFT_TILE;
    let mut min_height = f32::INFINITY;
    let mut max_height = f32::NEG_INFINITY;
    for corner in [Vec2::ZERO, Vec2::X, Vec2::Y, Vec2::ONE] {
        let xz = origin + corner * size;
        let height = sampler
            .height_at_with_phase(xz.x, xz.y, true)
            .ok_or_else(|| format!("missing terrain near DrawCross corner {xz}"))?;
        min_height = min_height.min(height);
        max_height = max_height.max(height);
    }
    let center = origin + size * 0.5;
    let elevation = (min_height + max_height) * 0.5;
    let distance = eye.distance(Vec3::new(center.x, elevation, center.y));
    let code = (distance * (65535.0 / 1000.0)).clamp(0.0, 65535.0).trunc();
    let distance = code * (1000.0 / 65535.0);
    let reference_distance = distance / (0.46631 * projection_y);
    Ok(((46.0 - reference_distance) / 35.0).clamp(0.0, 1.0))
}

fn make_mesh(
    state: &State,
    sampler: &HeightSampler,
    summary: Option<&HeightSummary>,
    eye: Vec3,
) -> Result<(Mesh, usize), String> {
    let templates = scatter::templates();
    let bins = templates.each_ref().map(|cards| scatter::binned(cards));
    let swell = SwellTexture::new();
    let (mut positions, mut normals, mut colors, mut uvs, mut indices) =
        (Vec::new(), Vec::new(), Vec::new(), Vec::new(), Vec::new());
    let mut ground = HashMap::new();
    let summary_shift = Vec2::from_array(state.summary_sample_shift_m);
    for tile in &state.tiles {
        let kind = usize::from(tile.clustered);
        let ranges: Vec<&[scatter::Card]> = match tile.bin_mask {
            None => vec![&templates[kind]],
            Some(mask) => bins[kind]
                .iter()
                .enumerate()
                .filter(|(index, _)| mask & (1 << index) != 0)
                .map(|(_, bin)| scatter::visible_prefix(bin, tile.density))
                .collect(),
        };
        for card in ranges.into_iter().flatten() {
            let first = positions.len() as u32;
            for &vertex in card {
                let local = Vec2::from_array(scatter::position(vertex));
                let xz = Vec2::from_array(tile.origin) + local * super::buffer::TUFT_TILE;
                let surface = match summary {
                    Some(summary)
                        if state.summary_use_baked_normals || state.summary_use_baked_heights =>
                    {
                        let (height, normal) = summary.sample(xz);
                        terrain_at_with_phase(
                            sampler,
                            &mut ground,
                            xz,
                            state.summary_baked_height_texel_centers,
                            state.summary_baked_layout,
                        )
                        .map(|(baked_height, baked_normal)| {
                            let height = if state.summary_use_baked_heights {
                                baked_height
                            } else {
                                height
                            };
                            let normal = if state.summary_use_baked_normals {
                                baked_normal
                            } else {
                                normal
                            };
                            (height, normal)
                        })
                    }
                    Some(summary) => Some(summary.sample(xz)),
                    None => terrain_at_with_phase(
                        sampler,
                        &mut ground,
                        xz + summary_shift,
                        false,
                        state.summary_baked_layout,
                    ),
                };
                let (terrain_y, normal) =
                    surface.ok_or_else(|| format!("missing terrain near {xz}"))?;
                let root = Vec3::new(xz.x, terrain_y, xz.y);
                let offset = root - eye;
                let distance = offset.length();
                let st = local.clamp(Vec2::ZERO, Vec2::ONE);
                let edge = (st - 0.5).abs().max_element();
                let center_to_edge = tile
                    .center_height
                    .lerp(bilerp(tile.corner_heights, st), edge);
                let near = (distance * state.near_fade[0] - state.near_fade[1]).clamp(0.0, 1.0);
                let factor = center_to_edge.clamp(0.0, 1.0).min(tile.density * near);
                let [u, v] = [vertex[2], vertex[3]].map(|value| f32::from(value) / 255.0);
                let height = tile.size[0] * factor * (1.0 - v);
                let bend = state.wind.bend(&swell, xz);
                let sink = 1.0 - (10.0 * normal.y - 7.0).clamp(0.0, 1.0);
                let position = root - Vec3::Y * sink
                    + height * (normal + Vec3::new(bend.x, 0.0, bend.y)).normalize_or_zero();
                positions.push(position.to_array());
                normals.push(normal.to_array());
                let top = bilerp(tile.top_colors.map(Vec3::from_array), st);
                let bottom = bilerp(tile.bottom_colors.map(Vec3::from_array), st);
                let slope = (1000.0 * normal.y - 600.0).min(1.0);
                colors.push(top.lerp(bottom, v).extend(slope).to_array());
                let view = (1.0 + normal.dot(offset.normalize_or_zero())).clamp(0.0, 1.0);
                let atlas_v =
                    tile.size[1] * v * factor + (1.0 - tile.density) * 0.163 + 0.12 * view;
                uvs.push([u, atlas_v]);
            }
            indices.extend(scatter::TRIANGLES.map(|i| first + i));
        }
    }
    let cards = indices.len() / 6;
    if cards == 0 {
        return Err("cross-card fixture selects no cards".into());
    }
    let mesh = Mesh::new(
        PrimitiveTopology::TriangleList,
        RenderAssetUsages::RENDER_WORLD,
    )
    .with_inserted_attribute(Mesh::ATTRIBUTE_POSITION, positions)
    .with_inserted_attribute(Mesh::ATTRIBUTE_NORMAL, normals)
    .with_inserted_attribute(Mesh::ATTRIBUTE_COLOR, colors)
    .with_inserted_attribute(Mesh::ATTRIBUTE_UV_0, uvs)
    .with_inserted_indices(Indices::U32(indices));
    Ok((mesh, cards))
}

/// One 160 m repeat period with the captured world-to-UV phase of 0.5.
struct HeightSummary(Vec<Vec3>);

impl HeightSummary {
    const SIDE: i32 = 160;

    fn read(path: &Path) -> Result<Self, String> {
        let raw = std::fs::read(path).map_err(|e| format!("{}: {e}", path.display()))?;
        if raw.len() != (Self::SIDE * Self::SIDE * 8) as usize {
            return Err("recorded terrain summary must be 160×160 RGBA16".into());
        }
        let texels = raw
            .chunks_exact(8)
            .map(|texel| {
                let code = |i| u16::from_le_bytes([texel[i], texel[i + 1]]);
                let normal_axis = |i| f32::from(code(i)) * (2.0 / 65535.0) - 1.0;
                Vec3::new(
                    normal_axis(0),
                    normal_axis(2),
                    terrain::hght::raw_to_world(code(4)),
                )
            })
            .collect();
        Ok(Self(texels))
    }

    fn sample(&self, world: Vec2) -> (f32, Vec3) {
        let sample = world - 0.5;
        let cell = sample.floor().as_ivec2();
        let uv = sample - cell.as_vec2();
        let texel = |point: IVec2| {
            let x = (point.x + Self::SIDE / 2).rem_euclid(Self::SIDE);
            let y = (point.y + Self::SIDE / 2).rem_euclid(Self::SIDE);
            self.0[(y * Self::SIDE + x) as usize]
        };
        let points = [cell, cell + IVec2::X, cell + IVec2::Y, cell + IVec2::ONE];
        unpack_surface(bilerp(points.map(texel), uv))
    }
}

impl Wind {
    fn bend(&self, swell: &SwellTexture, xz: Vec2) -> Vec2 {
        self.directions
            .into_iter()
            .zip(self.weighted_directions)
            .map(|(direction, weighted)| {
                let u = self.phase * 9.0 - 0.022295 * Vec2::from_array(direction).dot(xz);
                2.0 * swell.sample_mirrored(Vec2::new(u, self.power)) * Vec2::from_array(weighted)
            })
            .sum()
    }
}

/// A sampled 1 m terrain summary substitute (SI-GRS-11). Each texel is
/// centered half a metre from the lattice. Heights are stored as UNORM16.
pub(super) fn terrain_at(
    sampler: &HeightSampler,
    cache: &mut HashMap<IVec2, Option<f32>>,
    world: Vec2,
) -> Option<(f32, Vec3)> {
    terrain_at_with_phase(sampler, cache, world, false, None)
}

fn terrain_at_with_phase(
    sampler: &HeightSampler,
    cache: &mut HashMap<IVec2, Option<f32>>,
    world: Vec2,
    texel_centers: bool,
    layout: Option<BakedSummaryLayout>,
) -> Option<(f32, Vec3)> {
    let sample = world - 0.5;
    let cell = sample.floor().as_ivec2();
    let uv = sample - cell.as_vec2();
    let mut height = |point: IVec2| {
        *cache.entry(point).or_insert_with(|| {
            let center = point.as_vec2() + 0.5;
            let height = match layout {
                Some(layout) => sampler.baked_summary_height(center, layout),
                None => sampler.visual_height_at(center, texel_centers),
            };
            height.map(|h| terrain::hght::raw_to_world(terrain::hght::world_to_raw(h)))
        })
    };
    let centers = [cell, cell + IVec2::X, cell + IVec2::Y, cell + IVec2::ONE];
    let mut samples = [Vec3::ZERO; 4];
    for (sample, center) in samples.iter_mut().zip(centers) {
        let slope_x = height(center - IVec2::X)? - height(center + IVec2::X)?;
        let slope_z = height(center - IVec2::Y)? - height(center + IVec2::Y)?;
        let n = Vec3::new(slope_x, 2.0, slope_z).normalize();
        *sample = Vec3::new(n.x, n.z, height(center)?);
    }
    Some(unpack_surface(bilerp(samples, uv)))
}

fn unpack_surface(sample: Vec3) -> (f32, Vec3) {
    let ny = (1.0 - sample.xy().length_squared()).max(0.0).sqrt();
    (sample.z, Vec3::new(sample.x, ny, sample.y))
}

fn bilerp<T: bevy::math::VectorSpace<Scalar = f32> + Copy>(values: [T; 4], uv: Vec2) -> T {
    values[0]
        .lerp(values[1], uv.x)
        .lerp(values[2].lerp(values[3], uv.x), uv.y)
}
