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
use crate::heights::HeightSampler;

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
    ) -> Result<Self, String> {
        let state: State = serde_json::from_slice(&std::fs::read(path).map_err(|e| e.to_string())?)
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
        let (mesh, cards) = make_mesh(&state, sampler, eye)?;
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

fn make_mesh(state: &State, sampler: &HeightSampler, eye: Vec3) -> Result<(Mesh, usize), String> {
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
                let (terrain_y, normal) = terrain_at(sampler, &mut ground, xz + summary_shift)
                    .ok_or_else(|| format!("missing terrain near {xz}"))?;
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
    let sample = world - 0.5;
    let cell = sample.floor().as_ivec2();
    let uv = sample - cell.as_vec2();
    let mut height = |point: IVec2| {
        *cache.entry(point).or_insert_with(|| {
            let [x, z] = (point.as_vec2() + 0.5).to_array();
            sampler
                .height_at(x, z)
                .map(|h| terrain::hght::raw_to_world(terrain::hght::world_to_raw(h)))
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
    let sample = bilerp(samples, uv);
    let ny = (1.0 - sample.xy().length_squared()).max(0.0).sqrt();
    Some((sample.z, Vec3::new(sample.x, ny, sample.y)))
}

fn bilerp<T: bevy::math::VectorSpace<Scalar = f32> + Copy>(values: [T; 4], uv: Vec2) -> T {
    values[0]
        .lerp(values[1], uv.x)
        .lerp(values[2].lerp(values[3], uv.x), uv.y)
}
