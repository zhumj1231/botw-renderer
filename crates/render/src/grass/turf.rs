//! Procedural three-vertex turf for field G-buffer experiments.

mod native;

use std::collections::HashMap;
use std::path::Path;

use asset_format::{paths, terrain::MaterialTable};

use bevy::asset::{RenderAssetUsages, load_internal_asset, uuid_handle};
use bevy::light::NotShadowCaster;
use bevy::mesh::PrimitiveTopology;
use bevy::pbr::{ExtendedMaterial, MaterialExtension};
use bevy::prelude::*;
use bevy::render::render_resource::AsBindGroup;
use serde::Deserialize;

use super::{GrassWind, scatter_fixture::terrain_at};
use crate::heights::HeightSampler;

pub(crate) const SHADER: Handle<Shader> = uuid_handle!("f263e16d-0500-435d-8bad-617aba7146ad");
const SIZE: f32 = 3.0;
const MAX_PER_TILE: usize = 6400;
const MAX_TILES: usize = 256;
// SI-GRS-12: median native RT1 snow code (180 sRGB8), decoded to linear.
const SNOW_ALBEDO: [f32; 4] = [0.456_411, 0.456_411, 0.456_411, 1.0];

#[derive(Clone, Copy)]
enum BladeProfile<'a> {
    Random,
    NativeLengths(&'a [[u8; 6]]),
    NativePacked(&'a [[u8; 6]]),
}

#[derive(Component)]
pub(crate) struct TurfGeometry;

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Tile {
    origin: [f32; 2],
    triangles: usize,
    /// Submitted triangle count from each Morton bin. Legacy fixtures sample
    /// the same total over the whole tile.
    bins: Option<[u16; 16]>,
    native_draw: Option<native::DrawRange>,
}

impl Tile {
    fn regions(&self) -> Vec<(Vec2, Vec2, usize)> {
        let Some(bins) = self.bins else {
            return vec![(Vec2::ZERO, Vec2::ONE, self.triangles)];
        };
        bins.into_iter()
            .enumerate()
            .filter(|&(_, count)| count != 0)
            .map(|(code, count)| {
                let x = (code & 1) | ((code >> 1) & 2);
                let z = ((code >> 1) & 1) | ((code >> 2) & 2);
                // Interior steps are 32 packed codes. The original bins
                // clamp roots outside the nominal tile to the edge bins.
                let edges =
                    [0.0f32, 96.0, 128.0, 160.0, 255.0].map(|byte| 2.0 * byte / 255.0 - 0.5);
                let start = Vec2::new(edges[x], edges[z]);
                let end = Vec2::new(edges[x + 1], edges[z + 1]);
                (start, end, usize::from(count))
            })
            .collect()
    }
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct State {
    tiles: Vec<Tile>,
    /// Measured median horizontal-to-vertical lean of the reference blades.
    lean_xz: [f32; 2],
    native: Option<native::Native>,
}

pub(crate) struct TurfFixture {
    meshes: Vec<Mesh>,
    lean: Vec2,
}

impl TurfFixture {
    pub(crate) fn read(path: &Path, terrain: &HeightSampler) -> Result<Self, String> {
        let state: State =
            serde_json::from_slice(&std::fs::read(path).map_err(|error| error.to_string())?)
                .map_err(|error| error.to_string())?;
        let lean = Vec2::from_array(state.lean_xz);
        if !lean.is_finite()
            || lean.length_squared() > 16.0
            || !(1..=MAX_TILES).contains(&state.tiles.len())
            || state.tiles.iter().any(|tile| {
                !(1..=MAX_PER_TILE).contains(&tile.triangles)
                    || !tile.origin.iter().all(|axis| axis.is_finite())
                    || (tile.native_draw.is_some() && state.native.is_none())
                    || tile.bins.is_some_and(|bins| {
                        bins.into_iter().map(usize::from).sum::<usize>() != tile.triangles
                    })
            })
        {
            return Err("invalid turf lean, tile origin or triangle count".into());
        }
        if let Some(native) = state.native {
            return native.build(terrain, &state.tiles).map(|meshes| Self {
                meshes,
                lean: Vec2::ZERO,
            });
        }

        let mut cache = HashMap::new();
        state
            .tiles
            .iter()
            .enumerate()
            .map(|(index, tile)| {
                build_tile(
                    terrain,
                    &mut cache,
                    tile,
                    0x21d5_84fb ^ index as u32,
                    false,
                    None,
                    BladeProfile::Random,
                    |_, _| Some(SNOW_ALBEDO),
                )
                .and_then(|mesh| mesh.ok_or_else(|| "empty turf fixture tile".into()))
            })
            .collect::<Result<_, _>>()
            .map(|meshes| Self { meshes, lean })
    }

    /// A bounded start-camera probe using baked snow coverage rather than measured draw counts.
    pub(crate) fn from_baked_snow(
        assets: &Path,
        terrain: &HeightSampler,
        eye: Vec3,
    ) -> Result<Self, String> {
        let table: MaterialTable = asset_format::read_ron(&assets.join(paths::TERRAIN_MATERIALS))
            .map_err(|error| error.to_string())?;
        let snow = table
            .materials
            .iter()
            .map(|material| {
                material
                    .name
                    .starts_with("Snow_")
                    .then_some(material.mean_albedo)
            })
            .collect::<Vec<_>>();
        let facing_eye = std::env::var_os("BOTW_SNOW_TURF_FACING")
            .is_some_and(|value| value == "1")
            .then_some(eye.xz());
        let templates = (std::env::var_os("BOTW_SNOW_TURF_LENGTH_PROFILE").as_deref()
            == Some("1".as_ref()))
        .then(native::templates);
        let profile = templates.as_ref().map_or(BladeProfile::Random, |sets| {
            BladeProfile::NativeLengths(&sets[0])
        });
        Self::around(terrain, eye, facing_eye, profile, |root, sample| {
            let material = terrain.material_at(root.x, root.y)?;
            let blend = f32::from(material.blend) / 255.0;
            let first = snow.get(usize::from(material.material0)).copied().flatten();
            let second = snow.get(usize::from(material.material1)).copied().flatten();
            let [r, g, b] = if sample < 1.0 - blend {
                first?
            } else {
                second?
            };
            Some([r, g, b, 1.0])
        })
    }

    /// Use the baked grass coverage and terrain material blend at each root.
    pub(crate) fn from_baked_grass(
        assets: &Path,
        terrain: &HeightSampler,
        eye: Vec3,
    ) -> Result<Self, String> {
        let table: MaterialTable = asset_format::read_ron(&assets.join(paths::TERRAIN_MATERIALS))
            .map_err(|error| error.to_string())?;
        let templates = (std::env::var_os("BOTW_GRASS_TURF_PACKED").as_deref()
            == Some("1".as_ref()))
        .then(native::templates);
        let profile = templates.as_ref().map_or(BladeProfile::Random, |sets| {
            BladeProfile::NativePacked(&sets[1])
        });
        Self::around(terrain, eye, None, profile, |root, _| {
            if terrain.grass_at(root.x, root.y)?.height < super::LEAST_GRASS {
                return None;
            }
            let m = terrain.material_at(root.x, root.y)?;
            let color = |index| {
                table
                    .materials
                    .get(usize::from(index))
                    .map(|m| Vec3::from(m.mean_albedo))
            };
            let first = color(m.material0)?;
            let second = color(m.material1).unwrap_or(first);
            Some(
                first
                    .lerp(second, f32::from(m.blend) / 255.0)
                    .extend(1.0)
                    .to_array(),
            )
        })
    }

    fn around(
        terrain: &HeightSampler,
        eye: Vec3,
        facing_eye: Option<Vec2>,
        profile: BladeProfile<'_>,
        mut albedo: impl FnMut(Vec2, f32) -> Option<[f32; 4]>,
    ) -> Result<Self, String> {
        // Fixed diagnostic budget. Native density and LOD are separate.
        const RADIUS_CELLS: i32 = 8;
        const CANDIDATES_PER_CELL: usize = 64;
        let center = (Vec2::new(eye.x, eye.z) / SIZE).floor().as_ivec2();
        let mut cache = HashMap::new();
        let mut meshes = Vec::new();
        for z in -RADIUS_CELLS..=RADIUS_CELLS {
            for x in -RADIUS_CELLS..=RADIUS_CELLS {
                if x * x + z * z > RADIUS_CELLS * RADIUS_CELLS {
                    continue;
                }
                let cell = center + IVec2::new(x, z);
                let tile = Tile {
                    origin: (cell.as_vec2() * SIZE).to_array(),
                    triangles: CANDIDATES_PER_CELL,
                    bins: None,
                    native_draw: None,
                };
                let seed = (cell.x as u32).wrapping_mul(0x9e37_79b9)
                    ^ (cell.y as u32).wrapping_mul(0x85eb_ca6b);
                let mesh = build_tile(
                    terrain,
                    &mut cache,
                    &tile,
                    seed,
                    true,
                    facing_eye,
                    profile,
                    &mut albedo,
                )?;
                if let Some(mesh) = mesh {
                    meshes.push(mesh);
                }
            }
        }
        Ok(Self {
            meshes,
            lean: Vec2::ZERO,
        })
    }

    pub(crate) fn install(self, app: &mut App) {
        load_internal_asset!(app, SHADER, "../grass_turf.wgsl", Shader::from_wgsl);
        app.add_plugins(MaterialPlugin::<TurfMaterial>::default())
            .add_systems(Update, update_wind.after(super::blow));
        let count = self.meshes.len();
        let blades = self
            .meshes
            .iter()
            .map(|mesh| mesh.count_vertices() / 3)
            .sum::<usize>();
        let material = app
            .world_mut()
            .resource_mut::<Assets<TurfMaterial>>()
            .add(TurfMaterial {
                base: StandardMaterial {
                    cull_mode: None,
                    ..default()
                },
                extension: TurfExtension {
                    wind: Vec4::new(0.0, self.lean.x, self.lean.y, 0.0),
                },
            });
        app.insert_resource(TurfState {
            material: material.clone(),
            lean: self.lean,
        });
        for mesh in self.meshes {
            let mesh = app.world_mut().resource_mut::<Assets<Mesh>>().add(mesh);
            app.world_mut().spawn((
                Name::new("Procedural Turf"),
                Mesh3d(mesh),
                MeshMaterial3d(material.clone()),
                Transform::default(),
                // Roots lie on the ground. The vertex shader extends mesh bounds.
                bevy::camera::visibility::NoFrustumCulling,
                NotShadowCaster,
                TurfGeometry,
            ));
        }
        info!("Procedural Turf: {blades} blades across {count} tiles in the field G-buffer");
    }
}

type TurfMaterial = ExtendedMaterial<StandardMaterial, TurfExtension>;

// SI-GRS-12: independent blade distribution and dimensions shared by both probes.
fn build_tile(
    terrain: &HeightSampler,
    cache: &mut HashMap<IVec2, Option<f32>>,
    tile: &Tile,
    seed: u32,
    skip_missing_height: bool,
    facing_eye: Option<Vec2>,
    profile: BladeProfile<'_>,
    mut albedo: impl FnMut(Vec2, f32) -> Option<[f32; 4]>,
) -> Result<Option<Mesh>, String> {
    let mut random = super::buffer::SeadRandom::new(seed);
    let mut positions = Vec::with_capacity(tile.triangles * 3);
    let mut normals = Vec::with_capacity(positions.capacity());
    let mut colors = Vec::with_capacity(positions.capacity());
    let mut offsets = Vec::with_capacity(positions.capacity());
    let roots = tile
        .regions()
        .into_iter()
        .flat_map(|(start, end, count)| std::iter::repeat_n((start, end), count));
    for (candidate, (start, end)) in roots.enumerate() {
        let random_local = start + (end - start) * Vec2::new(random.unit(), random.unit());
        let (sin, cos) = (random.unit() * std::f32::consts::TAU).sin_cos();
        let original_length = 0.10 + 0.34 * random.unit();
        let random_phase = random.unit();
        let (local, phase, packed_length) = match profile {
            BladeProfile::Random => (random_local, random_phase, None),
            BladeProfile::NativeLengths(records) => (
                random_local,
                random_phase,
                Some(records[candidate % records.len()][3]),
            ),
            BladeProfile::NativePacked(records) => {
                // Sample the full template at the existing diagnostic
                // candidate budget. Native submission counts are unknown.
                let [x, z, phase, length, ..] = records[candidate * records.len() / tile.triangles];
                let local = 2.0 * native::unpack_uv(x, z) - 0.5;
                (local, f32::from(phase) / 255.0, Some(length))
            }
        };
        let xz = Vec2::from_array(tile.origin) + local * SIZE;
        // The focus writer is unknown. Tile-local centre approximates the
        // profile; native maps this 3m cell to UV [0.25, 0.75].
        let length = packed_length.map_or(original_length, |packed| {
            let relative = (local - Vec2::splat(0.5)) * 0.5;
            f32::from(packed) / 255.0 * 0.2 * (3.0 - 2.5 * relative.length_squared()).max(1.0)
        });
        let Some(color) = albedo(xz, phase) else {
            continue;
        };
        let Some((height, normal)) = terrain_at(terrain, cache, xz) else {
            if skip_missing_height {
                continue;
            }
            return Err(format!("missing terrain near {xz}"));
        };
        let (axis, length) = if let Some(eye) = facing_eye {
            let to_root = xz - eye;
            let fade = (10.0 * normal.y - 6.0).clamp(0.0, 1.0);
            let axis = Vec2::new(-to_root.y, to_root.x).normalize_or_zero() * (0.017 * fade);
            (axis, length * fade)
        } else {
            (Vec2::new(cos, sin) * 0.017, length)
        };
        for (side, tip) in [(-1.0, 0.0), (1.0, 0.0), (0.0, 1.0)] {
            let point = xz + side * axis;
            positions.push([point.x, height, point.y]);
            normals.push(normal.to_array());
            colors.push(color);
            offsets.push([tip * length, phase]);
        }
    }
    if positions.is_empty() {
        return Ok(None);
    }
    Ok(Some(
        Mesh::new(
            PrimitiveTopology::TriangleList,
            RenderAssetUsages::RENDER_WORLD,
        )
        .with_inserted_attribute(Mesh::ATTRIBUTE_POSITION, positions)
        .with_inserted_attribute(Mesh::ATTRIBUTE_NORMAL, normals)
        .with_inserted_attribute(Mesh::ATTRIBUTE_COLOR, colors)
        .with_inserted_attribute(Mesh::ATTRIBUTE_UV_0, offsets),
    ))
}

#[derive(Resource)]
struct TurfState {
    material: Handle<TurfMaterial>,
    lean: Vec2,
}

#[derive(Asset, AsBindGroup, TypePath, Clone)]
struct TurfExtension {
    #[uniform(100)]
    wind: Vec4,
}

impl MaterialExtension for TurfExtension {
    fn enable_prepass() -> bool {
        false
    }
    fn enable_shadows() -> bool {
        false
    }
}

fn update_wind(
    wind: Option<Res<GrassWind>>,
    state: Res<TurfState>,
    mut materials: ResMut<Assets<TurfMaterial>>,
) {
    if let Some(wind) = wind {
        let environment = wind.environment()[0];
        let value = Vec4::new(environment.x, state.lean.x, state.lean.y, environment.w);
        if let Some(material) = materials.get(&state.material)
            && material.extension.wind != value
            && let Some(mut material) = materials.get_mut(&state.material)
        {
            material.extension.wind = value;
        }
    }
}
