//! Fixed-camera DrawStone comparison with independently generated geometry.
//! SI-GRS-13: cell submissions are registered for the fixed-camera comparison.

use std::collections::HashMap;
use std::path::Path;

use asset_format::grass::DrawStoneProfiles;
use asset_format::terrain::hght::{raw_to_world, world_to_raw};
use asset_format::{paths, texture::Texture};
use bevy::asset::{RenderAssetUsages, load_internal_asset, uuid_handle};
use bevy::image::{ImageAddressMode, ImageFilterMode, ImageSampler, ImageSamplerDescriptor};
use bevy::light::NotShadowCaster;
use bevy::mesh::{Indices, PrimitiveTopology};
use bevy::pbr::{ExtendedMaterial, MaterialExtension};
use bevy::prelude::*;
use bevy::render::render_resource::{AsBindGroup, TextureViewDescriptor, TextureViewDimension};
use serde::Deserialize;

use super::buffer::{SeadRandom, cluster_centers, gaussian_pair};
use crate::heights::HeightSampler;

pub(crate) const SHADER: Handle<Shader> = uuid_handle!("07360a48-e30f-414e-8b45-e1f67a3ed3e7");
const CAPACITY: usize = 256;
const TEXEL_METRES: f32 = 0.375;
const TEMPLATE_SEED: u32 = 0x4123_4567;

#[derive(Component)]
pub(crate) struct StoneGeometry;

#[derive(Clone, Copy, Default, Deserialize)]
#[serde(rename_all = "snake_case")]
enum StoneTemplate {
    #[default]
    Default,
    Clustered,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Cell {
    origin: [f32; 2],
    blocks: usize,
    #[serde(default)]
    template: StoneTemplate,
    shape: [f32; 3],
    size: [f32; 3],
    sink: f32,
    color_scale: [f32; 3],
    color_bias: [f32; 3],
    atlas_layer: u32,
    rt0_green: f32,
    gloss_scale: f32,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
#[serde(untagged)]
enum State {
    Authored { authored_cells: Vec<Submission> },
    Registered { cells: Vec<Cell> },
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Submission {
    origin: [f32; 2],
    blocks: usize,
    #[serde(default)]
    template: StoneTemplate,
    sink: f32,
    rt0_green: f32,
}

fn authored_cells(
    cells: Vec<Submission>,
    assets: &Path,
    heights: &HeightSampler,
) -> Result<Vec<Cell>, String> {
    let path = assets.join(paths::GRASS_STONE_PROFILES);
    let content = std::fs::read_to_string(&path).map_err(|e| format!("{}: {e}", path.display()))?;
    let data: DrawStoneProfiles = ron::from_str(&content).map_err(|e| e.to_string())?;
    let lookup = |material: u8| {
        let index = u8::try_from(*data.material_profiles.get(usize::from(material))?).ok()?;
        data.profiles.get(&index)
    };
    cells
        .into_iter()
        .map(|cell| {
            let [x, z] = cell.origin;
            let source = heights
                .material_at(x + 1.5, z + 1.5)
                .ok_or_else(|| format!("missing baked material near DrawStone at {x},{z}"))?;
            let primary = lookup(source.material0);
            let secondary = lookup(source.material1);
            let profile = if source.blend >= 128 {
                secondary.or(primary)
            } else {
                primary.or(secondary)
            }
            .ok_or_else(|| format!("no DrawStone profile at {x},{z}"))?;
            Ok(Cell {
                origin: cell.origin,
                blocks: cell.blocks,
                template: cell.template,
                shape: profile.shape,
                size: profile.size,
                sink: cell.sink,
                color_scale: profile.color_scale,
                color_bias: profile.color_bias,
                atlas_layer: profile.atlas_layer,
                rt0_green: cell.rt0_green,
                gloss_scale: profile.gloss_scale,
            })
        })
        .collect()
}

pub(crate) struct StoneFixture {
    mesh: Mesh,
    atlas: Image,
}

type StoneMaterial = ExtendedMaterial<StandardMaterial, StoneExtension>;

#[derive(Asset, AsBindGroup, TypePath, Clone, Debug)]
struct StoneExtension {
    #[texture(100, dimension = "2d_array")]
    #[sampler(101)]
    atlas: Handle<Image>,
}

impl MaterialExtension for StoneExtension {
    fn enable_prepass() -> bool {
        false
    }
    fn enable_shadows() -> bool {
        false
    }
}

impl StoneFixture {
    pub(crate) fn read(
        path: &Path,
        assets: &Path,
        heights: &HeightSampler,
    ) -> Result<Self, String> {
        let state: State = serde_json::from_slice(&std::fs::read(path).map_err(|e| e.to_string())?)
            .map_err(|e| e.to_string())?;
        let cells = match state {
            State::Authored {
                authored_cells: submissions,
            } => authored_cells(submissions, assets, heights)?,
            State::Registered { cells } => cells,
        };
        let texture = Texture::read(&assets.join(paths::GRASS_STONE)).map_err(|e| e.to_string())?;
        if cells.is_empty()
            || cells.len() > 256
            || cells.iter().any(|cell| {
                !(1..=CAPACITY).contains(&cell.blocks)
                    || cell.atlas_layer >= texture.layers
                    || cell
                        .origin
                        .iter()
                        .chain(&cell.shape)
                        .chain(&cell.size)
                        .chain(&cell.color_scale)
                        .chain(&cell.color_bias)
                        .chain([&cell.sink, &cell.rt0_green, &cell.gloss_scale])
                        .any(|x| !x.is_finite())
            })
        {
            return Err("invalid DrawStone cell parameters".into());
        }
        let mut atlas =
            crate::texture::gpu_image(&texture, true).ok_or("unsupported stone atlas")?;
        atlas.sampler = ImageSampler::Descriptor(ImageSamplerDescriptor {
            address_mode_u: ImageAddressMode::Repeat,
            address_mode_v: ImageAddressMode::Repeat,
            mag_filter: ImageFilterMode::Linear,
            min_filter: ImageFilterMode::Linear,
            mipmap_filter: ImageFilterMode::Nearest,
            ..default()
        });
        atlas.texture_view_descriptor = Some(TextureViewDescriptor {
            dimension: Some(TextureViewDimension::D2Array),
            ..default()
        });
        Ok(Self {
            mesh: make_mesh(&cells, heights)?,
            atlas,
        })
    }

    pub(crate) fn install(self, app: &mut App) {
        load_internal_asset!(app, SHADER, "../grass_stone.wgsl", Shader::from_wgsl);
        app.add_plugins(MaterialPlugin::<StoneMaterial>::default());
        let world = app.world_mut();
        let atlas = world.resource_mut::<Assets<Image>>().add(self.atlas);
        let mesh = world.resource_mut::<Assets<Mesh>>().add(self.mesh);
        let material = world
            .resource_mut::<Assets<StoneMaterial>>()
            .add(StoneMaterial {
                base: StandardMaterial {
                    cull_mode: None,
                    ..default()
                },
                extension: StoneExtension { atlas },
            });
        world.spawn((
            Name::new("DrawStone fixture"),
            Mesh3d(mesh),
            MeshMaterial3d(material),
            Transform::default(),
            NotShadowCaster,
            StoneGeometry,
        ));
    }
}

struct Stone {
    root: Vec2,
    radius: f32,
    uv_scale: f32,
    random_size: [f32; 12],
    tint: f32,
    uv_center: Vec2,
}

fn generate_template(random: &mut SeadRandom, template: StoneTemplate) -> Vec<Stone> {
    let centers = matches!(template, StoneTemplate::Clustered).then(cluster_centers);
    let mut seen = [false; 128 * 128];
    let mut stones = Vec::with_capacity(CAPACITY);
    let sample = |rng: &mut SeadRandom| {
        let nonzero = |x: f64| if x == 0.0 { 0.5 } else { x };
        let u = nonzero(f64::from(rng.unit()));
        let v = nonzero(f64::from(rng.unit()));
        let n = (-2.0 * u.ln()).sqrt() * (std::f64::consts::TAU * v).sin();
        ((0.5 + n / 6.0).clamp(0.0, 1.0) * 255.0) as u8
    };
    while stones.len() < CAPACITY {
        let [x, z] = if let Some(centers) = &centers {
            let center = centers[random.below(centers.len() as u32) as usize];
            let local = 0.5 * gaussian_pair(random) + center;
            ((local * (1.0 / 6.0) + 0.5).clamp(Vec2::ZERO, Vec2::ONE) * 255.0)
                .to_array()
                .map(|value| value as u8)
        } else {
            random.below(1);
            [sample(random), sample(random)]
        };
        random.unit();
        random.unit();
        let radius = (63 + random.below(192)) as f32 / 255.0;
        let byte = |rng: &mut SeadRandom| rng.below(255) as f32 / 255.0;
        let uv_scale = byte(random);
        let tint = byte(random);
        let uv_center = Vec2::new(byte(random), byte(random));
        random.below(1);
        let random_size = std::array::from_fn(|_| byte(random));
        let key = usize::from(x & 127) + usize::from(z & 127) * 128;
        if !std::mem::replace(&mut seen[key], true) {
            stones.push(Stone {
                root: Vec2::new(f32::from(x), f32::from(z)) * (2.0 / 255.0) - 0.5,
                radius,
                uv_scale,
                random_size,
                tint,
                uv_center,
            });
        }
    }
    stones
}

const AXES: [[i8; 3]; 12] = [
    [41, 66, 0],
    [-41, 66, 0],
    [0, 41, 66],
    [66, 0, 41],
    [66, 0, -41],
    [0, 41, -66],
    [-66, 0, 41],
    [0, -41, 66],
    [41, -66, 0],
    [0, -41, -66],
    [-66, 0, -41],
    [-41, -66, 0],
];

fn stone_indices(base: u32) -> impl Iterator<Item = u32> {
    (0..4).flat_map(move |ring| {
        (0..5).flat_map(move |i| {
            let next = (i + 1) % 5;
            let face = match ring {
                0 => [0, 1 + i, 1 + next],
                1 => [1 + next, 1 + i, 6 + i],
                2 => [6 + i, 6 + next, 1 + next],
                _ => [6 + next, 6 + i, 11],
            };
            face.map(|v| base + v)
        })
    })
}

fn make_mesh(cells: &[Cell], heights: &HeightSampler) -> Result<Mesh, String> {
    // Each template starts with an empty occupancy grid and continues the same RNG stream.
    let mut random = SeadRandom::new(TEMPLATE_SEED);
    let default = generate_template(&mut random, StoneTemplate::Default);
    let clustered = generate_template(&mut random, StoneTemplate::Clustered);
    let mut positions = Vec::new();
    let mut normals = Vec::new();
    let mut colors = Vec::new();
    let mut uvs = Vec::new();
    let mut material = Vec::new();
    let mut indices = Vec::new();
    let mut lattice = HashMap::new();
    let clipmap_height =
        std::env::var_os("BOTW_STONE_CLIPMAP_HEIGHT").as_deref() == Some("1".as_ref());
    let mut height = |texel: IVec2| {
        *lattice.entry(texel).or_insert_with(|| {
            let world = (texel.as_vec2() + 0.5) * TEXEL_METRES;
            let height = if clipmap_height {
                heights.visual_height_at(world, true)
            } else {
                heights.height_at_with_phase(world.x, world.y, true)
            };
            height.map(|h| raw_to_world(world_to_raw(h)))
        })
    };
    let mut ground = |world: Vec2| -> Option<(f32, Vec3)> {
        let p = world / TEXEL_METRES - 0.5;
        let base = p.floor().as_ivec2();
        let frac = p - base.as_vec2();
        let mut sample = |texel| -> Option<Vec3> {
            let dx = height(texel - IVec2::X)? - height(texel + IVec2::X)?;
            let dz = height(texel - IVec2::Y)? - height(texel + IVec2::Y)?;
            let normal = Vec3::new(dx, 2.0 * TEXEL_METRES, dz).normalize();
            Some(Vec3::new(normal.x, normal.z, height(texel)?))
        };
        let top = sample(base)?.lerp(sample(base + IVec2::X)?, frac.x);
        let bottom = sample(base + IVec2::Y)?.lerp(sample(base + IVec2::ONE)?, frac.x);
        let s = top.lerp(bottom, frac.y);
        let ny = (1.0 - s.xy().length_squared()).max(0.0).sqrt();
        Some((raw_to_world(world_to_raw(s.z)), Vec3::new(s.x, ny, s.y)))
    };
    for cell in cells {
        let template = match cell.template {
            StoneTemplate::Default => &default,
            StoneTemplate::Clustered => &clustered,
        };
        for stone in &template[..cell.blocks] {
            let base = positions.len() as u32;
            let tint =
                Vec3::from_array(cell.color_bias) + stone.tint * Vec3::from_array(cell.color_scale);
            for (axis, variation) in AXES.into_iter().zip(stone.random_size) {
                let n = Vec3::from_array(axis.map(|c| f32::from(c) / 127.0));
                let size = stone.radius * (1.0 + variation * cell.shape[2]);
                let world = Vec2::from_array(cell.origin)
                    + 3.0 * stone.root
                    + n.xz() * (size * cell.size[1]);
                let (height, surface) = ground(world)
                    .ok_or_else(|| format!("missing baked height near DrawStone at {world:?}"))?;
                let sink = 10.0 * (1.0 - (5.0 * surface.y - 3.0).clamp(0.0, 1.0));
                let y =
                    height + (n.y + cell.size[2]) * size * cell.size[0] - sink - 0.15 * cell.sink;
                let normal = if n.y > 0.0 {
                    n.lerp(surface, n.y * cell.shape[1])
                } else {
                    n + Vec3::Y * cell.shape[0]
                };
                positions.push([world.x, y, world.y]);
                normals.push(normal.to_array());
                colors.push(tint.extend(1.0).to_array());
                uvs.push((stone.uv_center + n.xz() * (0.5 * stone.uv_scale)).to_array());
                material.push([
                    cell.atlas_layer as f32,
                    cell.rt0_green,
                    cell.gloss_scale,
                    0.0,
                ]);
            }
            indices.extend(stone_indices(base));
        }
    }
    Ok(Mesh::new(
        PrimitiveTopology::TriangleList,
        RenderAssetUsages::RENDER_WORLD,
    )
    .with_inserted_attribute(Mesh::ATTRIBUTE_POSITION, positions)
    .with_inserted_attribute(Mesh::ATTRIBUTE_NORMAL, normals)
    .with_inserted_attribute(Mesh::ATTRIBUTE_COLOR, colors)
    .with_inserted_attribute(Mesh::ATTRIBUTE_UV_0, uvs)
    .with_inserted_attribute(Mesh::ATTRIBUTE_TANGENT, material)
    .with_inserted_indices(Indices::U32(indices)))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn generated_templates_match_native_readbacks() {
        let hash = |bytes: Vec<u8>| {
            bytes.into_iter().fold(0xcbf2_9ce4_8422_2325_u64, |h, v| {
                (h ^ u64::from(v)).wrapping_mul(0x100000001b3)
            })
        };
        let pack = |v: f32| (255.0 * v).round() as u8;
        let mut bytes = Vec::new();
        let mut random = SeadRandom::new(TEMPLATE_SEED);
        for stone in generate_template(&mut random, StoneTemplate::Default) {
            let [x, z] = ((stone.root + 0.5) * 0.5).to_array().map(pack);
            for (n, variation) in AXES.into_iter().zip(stone.random_size) {
                bytes.extend([
                    x,
                    z,
                    pack(stone.radius),
                    pack(stone.uv_scale),
                    pack(variation),
                    pack(stone.tint),
                    pack(stone.uv_center.x),
                    pack(stone.uv_center.y),
                    n[0] as u8,
                    n[1] as u8,
                    n[2] as u8,
                    0,
                ]);
            }
        }
        let indices = (0..CAPACITY as u32)
            .flat_map(|i| stone_indices(i * 12))
            .flat_map(|index| (index as u16).to_le_bytes())
            .collect();
        // JP v208, Tarrey 4188 E5195, 256 blocks.
        assert_eq!(hash(bytes), 0x4267_5648_e470_26b9);
        assert_eq!(hash(indices), 0x1ce9_c44f_6fc2_11d5);

        let clustered = generate_template(&mut random, StoneTemplate::Clustered)
            .into_iter()
            .take(64)
            .flat_map(|stone| {
                let [x, z] = ((stone.root + 0.5) * 0.5).to_array().map(pack);
                [
                    x,
                    z,
                    pack(stone.uv_scale),
                    pack(stone.tint),
                    pack(stone.uv_center.x),
                    pack(stone.uv_center.y),
                ]
            })
            .collect();
        // Hillside 85916 E3985, 64 blocks, roots and UV/tint fingerprints.
        assert_eq!(hash(clustered), 0x7846_c85d_6ba3_00e9);
    }
}
