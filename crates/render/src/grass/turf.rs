//! Procedural three-vertex turf for the fixed-camera field G-buffer check.

use std::collections::HashMap;
use std::path::Path;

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

#[derive(Component)]
pub(crate) struct TurfGeometry;

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Tile {
    origin: [f32; 2],
    triangles: usize,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct State {
    tiles: Vec<Tile>,
    /// Measured median horizontal-to-vertical lean of the reference blades.
    lean_xz: [f32; 2],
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
            })
        {
            return Err("invalid turf lean, tile origin or triangle count".into());
        }

        let mut cache = HashMap::new();
        state
            .tiles
            .iter()
            .enumerate()
            .map(|(index, tile)| {
                // SI-GRS-12: generate an independent distribution and blade dimensions.
                // The fixture supplies draw counts and locations, never blade geometry.
                let mut random = super::buffer::SeadRandom::new(0x21d5_84fb ^ index as u32);
                let mut positions = Vec::with_capacity(tile.triangles * 3);
                let mut normals = Vec::with_capacity(positions.capacity());
                let mut colors = Vec::with_capacity(positions.capacity());
                let mut offsets = Vec::with_capacity(positions.capacity());
                for _ in 0..tile.triangles {
                    let xz = Vec2::from_array(tile.origin)
                        + Vec2::new(random.unit(), random.unit()) * SIZE;
                    let (height, normal) = terrain_at(terrain, &mut cache, xz)
                        .ok_or_else(|| format!("missing terrain near {xz}"))?;
                    let (sin, cos) = (random.unit() * std::f32::consts::TAU).sin_cos();
                    let length = 0.10 + 0.34 * random.unit();
                    let phase = random.unit();
                    for (side, tip) in [(-1.0, 0.0), (1.0, 0.0), (0.0, 1.0)] {
                        positions.push([
                            xz.x + cos * side * 0.017,
                            height,
                            xz.y + sin * side * 0.017,
                        ]);
                        normals.push(normal.to_array());
                        colors.push(SNOW_ALBEDO);
                        offsets.push([tip * length, phase]);
                    }
                }
                Ok(Mesh::new(
                    PrimitiveTopology::TriangleList,
                    RenderAssetUsages::RENDER_WORLD,
                )
                .with_inserted_attribute(Mesh::ATTRIBUTE_POSITION, positions)
                .with_inserted_attribute(Mesh::ATTRIBUTE_NORMAL, normals)
                .with_inserted_attribute(Mesh::ATTRIBUTE_COLOR, colors)
                .with_inserted_attribute(Mesh::ATTRIBUTE_UV_0, offsets))
            })
            .collect::<Result<_, _>>()
            .map(|meshes| Self { meshes, lean })
    }

    pub(crate) fn install(self, app: &mut App) {
        load_internal_asset!(app, SHADER, "../grass_turf.wgsl", Shader::from_wgsl);
        app.add_plugins(MaterialPlugin::<TurfMaterial>::default())
            .add_systems(Update, update_wind.after(super::blow));
        let count = self.meshes.len();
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
        info!("Procedural Turf: {count} tiles in the field G-buffer");
    }
}

type TurfMaterial = ExtendedMaterial<StandardMaterial, TurfExtension>;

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
