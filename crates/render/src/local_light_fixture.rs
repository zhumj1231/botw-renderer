//! Local-only capture fixture for the reduced local-light pass.
use std::{collections::{BTreeMap, HashMap}, fs, path::Path};

use bevy::asset::RenderAssetUsages;
use bevy::camera::visibility::{RenderLayers, VisibilityRange};
use bevy::image::ImageSampler;
use bevy::light::NotShadowCaster;
use bevy::mesh::{Indices, PrimitiveTopology, VertexAttributeValues};
use bevy::prelude::*;
use bevy::render::{extract_resource::ExtractResource, render_resource::*};
use serde::Deserialize;

use crate::camera::MainCamera;
use crate::daynight::{Environment, LoadingEnvironment};
use crate::heights::HeightSampler;
use crate::local_light_occlusion::{
    ray_hits_aabb, trace_heightfield, trace_local_light_occlusion, trace_triangles,
};
use crate::locational_light_audit::{ProfileMatch, match_profile, matches_prefix};
use crate::models::ModelLibrary;
use crate::object_material::ObjectMaterial;
use crate::objects::{Objects, PlacedObject};

#[derive(Deserialize)]
struct Capture {
    native_frame: u32,
    native_draw: u32,
    point_light: BTreeMap<u32, [f32; 4]>,
    context: BTreeMap<u32, [f32; 4]>,
    textures: BTreeMap<String, CapturedTexture>,
}

#[derive(Deserialize)]
struct CapturedTexture {
    file: String,
    extent: [u32; 3],
    format: String,
}

#[derive(Clone, Default, ShaderType)]
pub(crate) struct LocalLightParams {
    light_world: Vec4,
    gate_params: Vec4,
    lower: Vec4,
    upper: Vec4,
    color_radius: Vec4,
    lookup_transform: Vec4,
    lookup_tail: Vec4,
    screen_attenuation: Vec4,
}

#[derive(Clone)]
pub(crate) struct LocalLightFixture {
    pub params: LocalLightParams,
    pub ready: bool,
    pub ray_cube: Handle<Image>,
    pub sphere_lut: Handle<Image>,
    /// Normalized screen bounds of a live sphere, in top-left screen coordinates.
    pub scissor: Option<Rect>,
}

#[derive(Resource, Clone, ExtractResource)]
pub(crate) struct LocalLightFixtures(pub Vec<LocalLightFixture>);

/// Synthetic debug/repro point lights (e.g. from `--fire-probe`) rendered through
/// the same authored sphere-light pass.
#[derive(Clone, Copy, Debug)]
pub(crate) struct ExtraPointLight {
    pub position: Vec3,
    pub color: Vec3,
    pub intensity: f32,
}

#[derive(Resource, Clone, Default)]
pub(crate) struct ExtraPointLights(pub Vec<ExtraPointLight>);

pub(crate) struct LocalLightCapture {
    params: LocalLightParams,
    ray_cube: Image,
    sphere_lut: Option<Image>,
}

impl LocalLightCapture {
    pub fn read(path: &Path, generated_lut: bool) -> Result<Self, String> {
        let json = fs::read(path).map_err(|error| error.to_string())?;
        let capture: Capture = serde_json::from_slice(&json).map_err(|error| error.to_string())?;
        if !matches!((capture.native_frame, capture.native_draw), (4188, 12706) | (12902, 11040 | 11050)) {
            return Err("expected a registered Tarrey sphere-light fixture".into());
        }
        let point = |slot| required_vector(&capture.point_light, "point_light", slot);
        let context = |slot| required_vector(&capture.context, "context", slot);
        let light_view = point(5)?.truncate().extend(1.0);
        let params = LocalLightParams {
            light_world: Vec4::new(
                context(7)?.dot(light_view),
                context(8)?.dot(light_view),
                context(9)?.dot(light_view),
                1.0,
            ),
            gate_params: point(0)?,
            lower: point(1)?,
            upper: point(2)?,
            color_radius: point(3)?,
            lookup_transform: context(10)?,
            lookup_tail: context(11)?,
            screen_attenuation: point(6)?,
        };
        if params.color_radius.w <= 0.0 || params.gate_params.y <= 0.0 {
            return Err("expected a positive sphere radius and radial falloff".into());
        }
        if generated_lut
            && (params.color_radius.w > 0.01
                || params.lookup_transform != Vec4::new(0.15625, -0.1640625, 0.4921875, 0.5))
        {
            return Err("generated sphere LUT requires the validated lookup and radius <= 0.01 m".into());
        }
        let root = path.parent().unwrap_or_else(|| Path::new("."));
        Ok(Self {
            params,
            ray_cube: read_texture(
                &capture,
                root,
                "textureUnitPS2",
                [3, 3, 6],
                "R8_UNORM",
                TextureFormat::R8Unorm,
                1,
            )?,
            sphere_lut: if generated_lut {
                None
            } else {
                Some(read_texture(
                    &capture,
                    root,
                    "textureUnitPS3",
                    [64, 64, 1],
                    "R16_FLOAT",
                    TextureFormat::R16Float,
                    2,
                )?)
            },
        })
    }

    pub fn install(
        captures: Vec<Self>,
        app: &mut App,
        locators: Vec<LocatorSelector>,
        radiance: FixtureRadiance,
        sampler: HeightSampler,
    ) {
        let terrain_rays =
            std::env::var("BOTW_LOCAL_LIGHT_TERRAIN_RAYS").is_ok_and(|value| value == "1");
        let mut images = app.world_mut().resource_mut::<Assets<Image>>();
        let generated = captures.iter().any(|capture| capture.sphere_lut.is_none())
            .then(|| images.add(generated_sphere_lut()));
        let fixtures = captures.into_iter().enumerate().map(|(index, capture)| LocalLightFixture {
            params: capture.params,
            ready: index >= locators.len(),
            ray_cube: images.add(capture.ray_cube),
            sphere_lut: match capture.sphere_lut {
                Some(texture) => images.add(texture),
                None => generated.as_ref().expect("shared sphere LUT").clone(),
            },
            scissor: None,
        }).collect();
        app.insert_resource(LocalLightFixtures(fixtures));
        if !locators.is_empty() {
            app.insert_resource(LiveFixture {
                locators,
                radiance,
                terrain: terrain_rays.then_some(sampler),
            })
            .add_systems(Last, resolve_locator);
        } else if terrain_rays {
            warn!("local-light terrain rays require a live fixture locator; retaining the capture inputs");
        }
    }
}

const POINT_CAP: f32 = 20.0;
const SPHERE_LOOKUP: Vec4 = Vec4::new(0.15625, -0.1640625, 0.4921875, 0.5);
const SPHERE_LOOKUP_TAIL: Vec4 = Vec4::new(0.9921875, 54.0225, 0.0, 0.0);

#[derive(Resource)]
struct AuthoredLights {
    terrain: HeightSampler,
    sphere_lut: Handle<Image>,
    full_screen_control: bool,
    baked_occlusion: HashMap<u32, Vec<BakedOcclusion>>,
}

#[derive(Deserialize)]
struct OcclusionBake {
    version: u32,
    cap: f32,
    lights: Vec<BakedOcclusion>,
}

#[derive(Deserialize)]
struct BakedOcclusion {
    actor_hash: u32,
    model_folder: String,
    model: String,
    locator: String,
    center: Vec3,
    bounds_min: Vec3,
    bounds_max: Vec3,
    codes: Vec<u8>,
}

pub(crate) fn install_authored(
    app: &mut App,
    terrain: HeightSampler,
    bake: Option<&Path>,
) -> Result<(), String> {
    let mut baked_occlusion: HashMap<u32, Vec<BakedOcclusion>> = HashMap::new();
    if let Some(path) = bake {
        let data = fs::read(path).map_err(|error| format!("{}: {error}", path.display()))?;
        let data: OcclusionBake = serde_json::from_slice(&data).map_err(|error| error.to_string())?;
        if data.version != 1 || data.cap != POINT_CAP {
            return Err("local-light occlusion bake has an unsupported version or ray cap".into());
        }
        for light in data.lights {
            if light.codes.len() != 54
                || !light.center.is_finite()
                || !light.bounds_min.is_finite()
                || !light.bounds_max.is_finite()
                || !light.bounds_min.cmple(light.center).all()
                || !light.center.cmple(light.bounds_max).all()
            {
                return Err(format!("invalid baked local-light occlusion for {}", light.actor_hash));
            }
            let entries = baked_occlusion.entry(light.actor_hash).or_default();
            if entries.iter().any(|entry| entry.model_folder == light.model_folder
                && entry.model == light.model && entry.locator == light.locator)
            {
                return Err(format!("duplicate baked local-light occlusion for {}", light.actor_hash));
            }
            entries.push(light);
        }
    }
    let sphere_lut = app.world_mut().resource_mut::<Assets<Image>>().add(generated_sphere_lut());
    let full_screen_control =
        std::env::var("BOTW_AUTHORED_LIGHT_FULL_SCREEN").is_ok_and(|value| value == "1");
    app.insert_resource(AuthoredLights {
        terrain, sphere_lut, full_screen_control, baked_occlusion,
    })
        .insert_resource(LocalLightFixtures(Vec::new()))
        .add_systems(Last, update_authored_lights.before(crate::ready::ReadySystems));
    Ok(())
}

struct AuthoredOcclusion {
    min: Vec3,
    max: Vec3,
    ray_cube: Handle<Image>,
    baked: bool,
}

pub(crate) fn object_occlusion_enabled() -> bool {
    std::env::var_os("BOTW_LOCAL_LIGHT_OBJECT_OCCLUSION").as_deref() == Some("1".as_ref())
}

struct BlockerMesh {
    min: Vec3,
    max: Vec3,
    triangles: Vec<[Vec3; 3]>,
}

fn build_blocker_meshes(
    meshes: &Assets<Mesh>,
    materials: &Assets<ObjectMaterial>,
    blockers: &Query<
        (
            &Mesh3d,
            &MeshMaterial3d<ObjectMaterial>,
            &GlobalTransform,
            Option<&VisibilityRange>,
            Option<&RenderLayers>,
        ),
        Without<NotShadowCaster>,
    >,
    region_min: Vec3,
    region_max: Vec3,
) -> Vec<BlockerMesh> {
    // Reject meshes whose transform origin is far outside the active lights' union AABB.
    let pad = Vec3::splat(60.0);
    let broad_min = region_min - pad;
    let broad_max = region_max + pad;
    let mut out = Vec::new();
    for (mesh_handle, mat_handle, transform, range, layers) in blockers {
        if layers.is_some_and(|l| !l.intersects(&RenderLayers::layer(0))) {
            continue;
        }
        let origin = transform.translation();
        if !(origin.cmpge(broad_min).all() && origin.cmple(broad_max).all()) {
            continue;
        }
        if range.is_some_and(|r| r.start_margin.start > 0.0) {
            continue;
        }
        let Some(material) = materials.get(&mat_handle.0) else {
            continue;
        };
        if material.base.alpha_mode != AlphaMode::Opaque || material.extension.leaf.x > 0.5 {
            continue;
        }
        let Some(mesh) = meshes.get(&mesh_handle.0) else {
            continue;
        };
        if !mesh.asset_usage.contains(RenderAssetUsages::MAIN_WORLD)
            || mesh.primitive_topology() != PrimitiveTopology::TriangleList
        {
            continue;
        }
        let Some(VertexAttributeValues::Float32x3(positions)) =
            mesh.attribute(Mesh::ATTRIBUTE_POSITION)
        else {
            continue;
        };
        let matrix = transform.to_matrix();
        let mut min = Vec3::splat(f32::INFINITY);
        let mut max = Vec3::splat(f32::NEG_INFINITY);
        let world: Vec<Vec3> = positions
            .iter()
            .map(|p| {
                let wp = matrix.transform_point3(Vec3::from_array(*p));
                min = min.min(wp);
                max = max.max(wp);
                wp
            })
            .collect();
        if world.is_empty() || !(max.cmpge(region_min).all() && min.cmple(region_max).all()) {
            continue;
        }
        let mut triangles = Vec::new();
        match mesh.indices() {
            Some(Indices::U16(idx)) => {
                for tri in idx.chunks_exact(3) {
                    let (a, b, c) = (tri[0] as usize, tri[1] as usize, tri[2] as usize);
                    if a < world.len() && b < world.len() && c < world.len() {
                        triangles.push([world[a], world[b], world[c]]);
                    }
                }
            }
            Some(Indices::U32(idx)) => {
                for tri in idx.chunks_exact(3) {
                    let (a, b, c) = (tri[0] as usize, tri[1] as usize, tri[2] as usize);
                    if a < world.len() && b < world.len() && c < world.len() {
                        triangles.push([world[a], world[b], world[c]]);
                    }
                }
            }
            None => {
                for tri in world.chunks_exact(3) {
                    triangles.push([tri[0], tri[1], tri[2]]);
                }
            }
        }
        if !triangles.is_empty() {
            out.push(BlockerMesh { min, max, triangles });
        }
    }
    out
}

fn update_authored_lights(
    settings: Res<AuthoredLights>,
    mut fixtures: ResMut<LocalLightFixtures>,
    extra_lights: Option<Res<ExtraPointLights>>,
    objects: Res<Objects>,
    models: Res<ModelLibrary>,
    environment: Res<Environment>,
    loading: Res<LoadingEnvironment>,
    placed: Query<(&PlacedObject, &GlobalTransform)>,
    cameras: Query<(&GlobalTransform, &Projection), MainCamera>,
    meshes: Res<Assets<Mesh>>,
    materials: Res<Assets<ObjectMaterial>>,
    blockers: Query<
        (
            &Mesh3d,
            &MeshMaterial3d<ObjectMaterial>,
            &GlobalTransform,
            Option<&VisibilityRange>,
            Option<&RenderLayers>,
        ),
        Without<NotShadowCaster>,
    >,
    mut images: ResMut<Assets<Image>>,
    mut cached: Local<HashMap<([u32; 3], bool), AuthoredOcclusion>>,
    mut visible_count: Local<Option<(usize, usize)>>,
) {
    if !objects.is_settled() || loading.is_loading() {
        return;
    }
    let Ok((camera, projection)) = cameras.single() else { return };
    let view_from_world = camera.to_matrix().inverse();
    let clip_from_view = projection.get_clip_from_view();
    let use_object_occlusion = object_occlusion_enabled();
    let mut blocker_cache: Option<Vec<BlockerMesh>> = None;
    let mut active = HashMap::new();
    let mut records = Vec::new();
    let mut baked_count = 0;
    for (actor, transform) in &placed {
        for (folder, model, locator) in models.point_light_locators(&actor.0) {
            let ProfileMatch::Matched { profile } =
                match_profile(&environment.renderer.locational_lights, model, &locator.name)
            else { continue };
            let rig = profile.authored;
            if rig.light_type != 0 || rig.inner_radius > 0.01 {
                continue;
            }
            let Some(color_radius) = authored_sphere_luminance(rig, rig.intensity) else { continue };
            let center = (transform.to_matrix() * Mat4::from_cols_array(&locator.model_from_locator))
                .w_axis.truncate();
            let view_center = view_from_world.transform_point3(center);
            let (range, reciprocal) = point_range(color_radius, POINT_CAP);
            if !view_center.is_finite() || view_center.z.abs() < 1e-4 || !reciprocal.is_finite() {
                continue;
            }
            let Some(rect) = projected_sphere_bounds(
                clip_from_view, view_center, reciprocal.sqrt().recip(),
            ) else { continue };
            let baked = settings.baked_occlusion.get(&actor.1).and_then(|entries| {
                entries.iter().find(|entry| entry.model_folder == folder
                    && entry.model == model
                    && entry.locator == locator.name
                    && entry.center.distance(center) <= 0.01)
            });
            let key = (center.to_array().map(f32::to_bits), baked.is_some());
            if !active.contains_key(&key) {
                let occlusion = cached.remove(&key).or_else(|| {
                    let (min, max, codes) = if let Some(entry) = baked {
                        (entry.bounds_min, entry.bounds_max, entry.codes.clone())
                    } else {
                        let nearby: Vec<&BlockerMesh> = if use_object_occlusion {
                            let all = blocker_cache.get_or_insert_with(|| {
                                let t0 = std::time::Instant::now();
                                let cam = camera.translation();
                                let span = Vec3::splat(160.0);
                                let built = build_blocker_meshes(&meshes, &materials, &blockers, cam - span, cam + span);
                                let tris: usize = built.iter().map(|m| m.triangles.len()).sum();
                                info!("local-light object occlusion: built {} meshes ({tris} tris) in {:.3}s", built.len(), t0.elapsed().as_secs_f32());
                                built
                            });
                            let cmin = center - Vec3::splat(POINT_CAP);
                            let cmax = center + Vec3::splat(POINT_CAP);
                            all.iter()
                                .filter(|b| b.max.cmpge(cmin).all() && b.min.cmple(cmax).all())
                                .collect()
                        } else {
                            Vec::new()
                        };
                        let result = match trace_local_light_occlusion(center, POINT_CAP, |direction, cap| {
                            let mut best = trace_heightfield(center, direction, cap, |xz| {
                                settings.terrain.height_at(xz.x, xz.y)
                            });
                            if !nearby.is_empty() {
                                let limit = best.unwrap_or(cap);
                                let inv_dir = Vec3::new(
                                    if direction.x.abs() > 1e-9 { 1.0 / direction.x } else { f32::INFINITY },
                                    if direction.y.abs() > 1e-9 { 1.0 / direction.y } else { f32::INFINITY },
                                    if direction.z.abs() > 1e-9 { 1.0 / direction.z } else { f32::INFINITY },
                                );
                                let mut cur = limit;
                                for mesh in &nearby {
                                    if !ray_hits_aabb(center, inv_dir, mesh.min, mesh.max, 0.02, cur) {
                                        continue;
                                    }
                                    if let Some(hit) = trace_triangles(center, direction, 0.02, cur, true, &mesh.triangles) {
                                        cur = hit;
                                        best = Some(hit);
                                    }
                                }
                            }
                            best
                        }) {
                            Ok(r) => r,
                            Err(err) => {
                                warn!("local-light object occlusion failed at {center}: {err:?}");
                                return None;
                            }
                        };
                        (result.min, result.max, result.ray_check_r8.to_vec())
                    };
                    Some(AuthoredOcclusion {
                        min, max,
                        ray_cube: images.add(fixture_texture(
                            [3, 3, 6], codes, TextureFormat::R8Unorm,
                        )),
                        baked: baked.is_some(),
                    })
                });
                let Some(occlusion) = occlusion else { continue };
                active.insert(key, occlusion);
            }
            let occlusion = &active[&key];
            baked_count += usize::from(occlusion.baked);
            records.push(LocalLightFixture {
                params: LocalLightParams {
                    light_world: center.extend(1.0),
                    gate_params: Vec4::new(range, reciprocal, POINT_CAP, 1.0),
                    lower: occlusion.min.extend(0.0),
                    upper: occlusion.max.extend(0.0),
                    color_radius,
                    lookup_transform: SPHERE_LOOKUP,
                    lookup_tail: SPHERE_LOOKUP_TAIL,
                    screen_attenuation: Vec4::new(
                        view_center.x / view_center.z,
                        view_center.y / view_center.z,
                        (view_center.z / range).powi(2),
                        0.0,
                    ),
                },
                ready: true,
                ray_cube: occlusion.ray_cube.clone(),
                sphere_lut: settings.sphere_lut.clone(),
                scissor: Some(if settings.full_screen_control {
                    Rect::from_corners(Vec2::ZERO, Vec2::ONE)
                } else {
                    rect
                }),
            });
        }
    }
    if let Some(extra) = extra_lights {
        for light in &extra.0 {
            let luma = light.color.dot(LUMA);
            if !(luma > 0.0 && light.intensity > 0.0 && light.position.is_finite()) {
                continue;
            }
            let inner = 0.01_f32;
            let color_radius = (light.color / luma * (light.intensity / inner.powi(2))).extend(inner);
            let center = light.position;
            let view_center = view_from_world.transform_point3(center);
            let (range, reciprocal) = point_range(color_radius, POINT_CAP);
            if !view_center.is_finite() || view_center.z.abs() < 1e-4 || !reciprocal.is_finite() {
                continue;
            }
            let Some(rect) = projected_sphere_bounds(
                clip_from_view, view_center, reciprocal.sqrt().recip(),
            ) else { continue };
            let key = (center.to_array().map(f32::to_bits), false);
            if !active.contains_key(&key) {
                let occlusion = cached.remove(&key).or_else(|| {
                    let result = trace_local_light_occlusion(center, POINT_CAP, |direction, cap| {
                        trace_heightfield(center, direction, cap, |xz| {
                            settings.terrain.height_at(xz.x, xz.y)
                        })
                    }).ok()?;
                    Some(AuthoredOcclusion {
                        min: result.min,
                        max: result.max,
                        ray_cube: images.add(fixture_texture(
                            [3, 3, 6], result.ray_check_r8.to_vec(), TextureFormat::R8Unorm,
                        )),
                        baked: false,
                    })
                });
                let Some(occlusion) = occlusion else { continue };
                active.insert(key, occlusion);
            }
            let occlusion = &active[&key];
            records.push(LocalLightFixture {
                params: LocalLightParams {
                    light_world: center.extend(1.0),
                    gate_params: Vec4::new(range, reciprocal, POINT_CAP, 1.0),
                    lower: occlusion.min.extend(0.0),
                    upper: occlusion.max.extend(0.0),
                    color_radius,
                    lookup_transform: SPHERE_LOOKUP,
                    lookup_tail: SPHERE_LOOKUP_TAIL,
                    screen_attenuation: Vec4::new(
                        view_center.x / view_center.z,
                        view_center.y / view_center.z,
                        (view_center.z / range).powi(2),
                        0.0,
                    ),
                },
                ready: true,
                ray_cube: occlusion.ray_cube.clone(),
                sphere_lut: settings.sphere_lut.clone(),
                scissor: Some(if settings.full_screen_control {
                    Rect::from_corners(Vec2::ZERO, Vec2::ONE)
                } else {
                    rect
                }),
            });
        }
    }
    records.sort_by_key(|fixture| fixture.params.light_world.to_array().map(f32::to_bits));
    *cached = active;
    let count = (records.len(), baked_count);
    if *visible_count != Some(count) {
        info!("authored local lights: {} visible locators, {baked_count} baked occlusion matches", count.0);
        *visible_count = Some(count);
    }
    fixtures.0 = records;
}

/// The view-space cube enclosing the sphere bounds its screen projection.
fn projected_sphere_bounds(clip: Mat4, center: Vec3, radius: f32) -> Option<Rect> {
    if center.z - radius >= 0.0 {
        return None;
    }
    if center.z + radius >= 0.0 {
        return Some(Rect::from_corners(Vec2::ZERO, Vec2::ONE));
    }
    let mut min = Vec2::splat(f32::INFINITY);
    let mut max = Vec2::splat(f32::NEG_INFINITY);
    for x in [-radius, radius] {
        for y in [-radius, radius] {
            for z in [-radius, radius] {
                let p = clip * (center + Vec3::new(x, y, z)).extend(1.0);
                let uv = p.truncate().truncate() / p.w * Vec2::new(0.5, -0.5) + Vec2::splat(0.5);
                min = min.min(uv);
                max = max.max(uv);
            }
        }
    }
    min = min.max(Vec2::ZERO);
    max = max.min(Vec2::ONE);
    (min.cmplt(max).all()).then(|| Rect::from_corners(min, max))
}

const SPHERE_LUT_SIZE: u32 = 64;
// Fit to the front-facing part of the measured LUT. See the fixed-camera notes.
const SPHERE_LUT_GAIN: f64 = 0.9486766786240498;

fn generated_sphere_lut() -> Image {
    let mut data = Vec::with_capacity(2 * (SPHERE_LUT_SIZE * SPHERE_LUT_SIZE) as usize);
    for row in 0..SPHERE_LUT_SIZE {
        let normal_cosine = 2.0 * f64::from(row) / f64::from(SPHERE_LUT_SIZE - 1) - 1.0;
        for column in 0..SPHERE_LUT_SIZE {
            let radius_over_distance = 10.0 / (10.0 + f64::from(column));
            let cosine_integral = spherical_cap_irradiance(radius_over_distance, normal_cosine);
            let value = crate::look::f16_bits((SPHERE_LUT_GAIN * cosine_integral) as f32);
            data.extend(value.to_le_bytes());
        }
    }
    fixture_texture([SPHERE_LUT_SIZE, SPHERE_LUT_SIZE, 1], data, TextureFormat::R16Float)
}

/// Projected solid angle divided by π, for a cap clipped to the receiver hemisphere.
fn spherical_cap_irradiance(radius_over_distance: f64, normal_cosine: f64) -> f64 {
    let aperture_squared = radius_over_distance * radius_over_distance;
    let polar_cosine_min = (1.0 - aperture_squared).sqrt();
    if normal_cosine >= radius_over_distance {
        return normal_cosine * aperture_squared;
    }
    if normal_cosine <= -radius_over_distance {
        return 0.0;
    }

    // At each polar cosine, integrate the positive projection over azimuth exactly.
    // The remaining midpoint quadrature runs once when the shared LUT is created.
    const STEPS: u32 = 512;
    let step = (1.0 - polar_cosine_min) / f64::from(STEPS);
    let normal_sine = (1.0 - normal_cosine * normal_cosine).sqrt();
    let mut integral = 0.0;
    for index in 0..STEPS {
        let polar_cosine = polar_cosine_min + (f64::from(index) + 0.5) * step;
        let axial = normal_cosine * polar_cosine;
        let radial = normal_sine * (1.0 - polar_cosine * polar_cosine).sqrt();
        let azimuth = (-axial / radial).clamp(-1.0, 1.0).acos();
        integral += axial * azimuth + radial * azimuth.sin();
    }
    integral * (2.0 * step / std::f64::consts::PI)
}

/// A hybrid diagnostic selector. Spatial matching keeps the capture's ray cube and AABB valid.
#[derive(Clone)]
pub(crate) struct LocatorSelector {
    actor: String,
    prefix: String,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Default)]
pub(crate) enum FixtureRadiance {
    #[default]
    Captured,
    Matched,
    Authored,
}

impl FixtureRadiance {
    pub fn parse(value: &str) -> Result<Self, String> {
        match value {
            "matched" => Ok(Self::Matched),
            "authored" => Ok(Self::Authored),
            _ => Err("expected --local-light-fixture-repack matched or authored".into()),
        }
    }
}

#[derive(Resource)]
struct LiveFixture {
    locators: Vec<LocatorSelector>,
    radiance: FixtureRadiance,
    terrain: Option<HeightSampler>,
}

impl LocatorSelector {
    pub(crate) fn parse(value: &str) -> Result<Self, String> {
        let Some((actor, prefix)) = value.split_once('/') else {
            return Err("expected --local-light-fixture-locator <actor>/<prefix>".into());
        };
        if actor.is_empty() || prefix.is_empty() || prefix.contains('/') {
            return Err("expected nonempty actor and bone prefix".into());
        }
        Ok(Self { actor: actor.into(), prefix: prefix.into() })
    }
}

const LUMA: Vec3 = Vec3::new(0.298_912, 0.586_611, 0.114_478);

fn authored_sphere_luminance(
    rig: &asset_format::envset::LocationalLightRig,
    intensity: f32,
) -> Option<Vec4> {
    let rgb = Vec4::from_array(rig.color).truncate();
    let luma = rgb.dot(LUMA);
    let inner = rig.inner_radius.max(0.01);
    let radiance = (rgb / luma * (intensity / inner.powi(2))).extend(inner);
    (luma > 0.0 && radiance.is_finite() && intensity > 0.0).then_some(radiance)
}

/// The volume's screen range is capped independently of its radial attenuation.
/// These values reproduce P0.x/P0.y for the native variant-102 inventories.
fn point_range(color_radius: Vec4, cap: f32) -> (f32, f32) {
    let intensity = color_radius.truncate().dot(LUMA) * color_radius.w.powi(2);
    let radius_squared = intensity / 0.3;
    (radius_squared.sqrt().min(cap), radius_squared.recip())
}

fn resolve_locator(
    live: Res<LiveFixture>,
    mut fixtures: ResMut<LocalLightFixtures>,
    objects: Res<Objects>,
    models: Res<ModelLibrary>,
    environment: Res<Environment>,
    loading: Res<LoadingEnvironment>,
    placed: Query<(&PlacedObject, &GlobalTransform)>,
    cameras: Query<&GlobalTransform, MainCamera>,
    mut images: ResMut<Assets<Image>>,
    mut exit: MessageWriter<AppExit>,
) {
    const MATCH_TOLERANCE: f32 = 0.01;
    if !objects.is_settled()
        || loading.is_loading()
        || fixtures.0.iter().take(live.locators.len()).all(|fixture| fixture.ready)
    {
        return;
    }
    let Ok(camera) = cameras.single() else {
        return;
    };
    for (fixture, selector) in fixtures.0.iter_mut().zip(&live.locators) {
        if fixture.ready {
            continue;
        }
        let captured = fixture.params.light_world.truncate();
        let mut matches = Vec::new();
        for (actor, transform) in &placed {
            if actor.0.as_ref() != selector.actor.as_str() {
                continue;
            }
            for (_, model, locator) in models.point_light_locators(&actor.0) {
                if !matches_prefix(&locator.name, &selector.prefix) {
                    continue;
                }
                let center = (transform.to_matrix()
                    * Mat4::from_cols_array(&locator.model_from_locator))
                    .w_axis
                    .truncate();
                if center.distance(captured) > MATCH_TOLERANCE {
                    continue;
                }
                if let ProfileMatch::Matched { profile } =
                    match_profile(&environment.renderer.locational_lights, model, &locator.name)
                {
                    matches.push((model, locator.name.as_str(), center, profile.authored));
                }
            }
        }
        let [(model, locator, center, rig)] = matches.as_slice() else {
            error!(
                "local-light hybrid fixture: {}/{} found {} uniquely profiled locators within {MATCH_TOLERANCE} m of capture center {captured}",
                selector.actor, selector.prefix, matches.len(),
            );
            exit.write(AppExit::error());
            return;
        };
        let captured_color = fixture.params.color_radius;
        if live.radiance != FixtureRadiance::Captured {
            let intensity = match live.radiance {
                FixtureRadiance::Matched => captured_color.truncate().dot(LUMA) * captured_color.w.powi(2),
                FixtureRadiance::Authored => rig.intensity,
                FixtureRadiance::Captured => unreachable!(),
            };
            let Some(radiance) = authored_sphere_luminance(rig, intensity) else {
                error!("local-light hybrid fixture: {model}/{locator} has invalid authored radiance");
                exit.write(AppExit::error());
                return;
            };
            fixture.params.color_radius = radiance;
            info!("local-light hybrid fixture: {:?} intensity {intensity:.6}, P3 {radiance}",
                  live.radiance);
        }
        let view_center = camera.to_matrix().inverse().transform_point3(*center);
        let (range, reciprocal_squared_range) = point_range(
            fixture.params.color_radius,
            fixture.params.gate_params.z,
        );
        if !view_center.is_finite() || view_center.z.abs() < 1e-4 || range <= 0.0
            || !reciprocal_squared_range.is_finite() || reciprocal_squared_range <= 0.0
        {
            error!("local-light hybrid fixture: cannot derive screen attenuation for live camera and capture range");
            exit.write(AppExit::error());
            return;
        }
        // P[6].xy = Cview.xy / Cview.z and P[6].z = (Cview.z / P[0].x)^2.
        fixture.params.screen_attenuation = Vec4::new(
            view_center.x / view_center.z,
            view_center.y / view_center.z,
            (view_center.z / range).powi(2),
            fixture.params.screen_attenuation.w,
        );
        fixture.params.gate_params.x = range;
        fixture.params.gate_params.y = reciprocal_squared_range;
        fixture.params.light_world = center.extend(1.0);
        if let Some(terrain) = &live.terrain {
            rebuild_terrain_occlusion(fixture, &mut images, terrain, *center);
        }
        fixture.ready = true;
        info!(
            "local-light hybrid fixture: {model}/{locator} at {center}, {:.6} m from capture center; rebuilt range {range:.6} m",
            center.distance(captured),
        );
    }
}

/// SI-LGT-TERRAIN-RAYS: use the baked heightfield as the only ray blocker.
fn rebuild_terrain_occlusion(
    fixture: &mut LocalLightFixture,
    images: &mut Assets<Image>,
    terrain: &HeightSampler,
    center: Vec3,
) {
    let cap = fixture.params.gate_params.z;
    let mut hits = Vec::with_capacity(54);
    let result = trace_local_light_occlusion(center, cap, |direction, cap| {
        let hit = trace_heightfield(center, direction, cap, |xz| terrain.height_at(xz.x, xz.y));
        hits.push(hit);
        hit
    });
    let occlusion = match result {
        Ok(occlusion) => occlusion,
        Err(error) => {
            warn!("local-light terrain ray probe failed: {error:?}; retaining the capture inputs");
            return;
        }
    };
    info!(
        "local-light terrain ray probe: {}/{} terrain hits, cap {cap:.6} m, AABB {} to {}",
        hits.iter().flatten().count(),
        hits.len(),
        occlusion.min,
        occlusion.max,
    );
    debug!(
        "local-light terrain ray probe: distances in cube order {hits:?}, R8 codes {:?}",
        occlusion.ray_check_r8,
    );
    fixture.params.lower = occlusion.min.extend(fixture.params.lower.w);
    fixture.params.upper = occlusion.max.extend(fixture.params.upper.w);
    fixture.ray_cube = images.add(fixture_texture(
        [3, 3, 6],
        occlusion.ray_check_r8.to_vec(),
        TextureFormat::R8Unorm,
    ));
}

fn required_vector(
    vectors: &BTreeMap<u32, [f32; 4]>,
    name: &str,
    slot: u32,
) -> Result<Vec4, String> {
    let value = vectors
        .get(&slot)
        .copied()
        .map(Vec4::from_array)
        .ok_or_else(|| format!("missing {name}[{slot}]"))?;
    if !value.is_finite() {
        return Err(format!("non-finite {name}[{slot}]"));
    }
    Ok(value)
}

fn read_texture(
    capture: &Capture,
    root: &Path,
    slot: &str,
    extent: [u32; 3],
    format_name: &str,
    format: TextureFormat,
    bytes_per_pixel: usize,
) -> Result<Image, String> {
    let descriptor = capture
        .textures
        .get(slot)
        .ok_or_else(|| format!("missing {slot}"))?;
    let mut file_parts = Path::new(&descriptor.file).components();
    if !matches!(file_parts.next(), Some(std::path::Component::Normal(_)))
        || file_parts.next().is_some()
    {
        return Err(format!("{slot} must name an adjacent texture file"));
    }
    if descriptor.extent != extent || descriptor.format != format_name {
        return Err(format!("unexpected {slot} format or extent"));
    }
    let path = root.join(&descriptor.file);
    let data = fs::read(&path).map_err(|error| format!("{}: {error}", path.display()))?;
    if data.len() != extent.iter().product::<u32>() as usize * bytes_per_pixel {
        return Err(format!("unexpected size for {}", path.display()));
    }
    Ok(fixture_texture(extent, data, format))
}

fn fixture_texture(extent: [u32; 3], data: Vec<u8>, format: TextureFormat) -> Image {
    let [width, height, depth_or_array_layers] = extent;
    let mut image = Image::new(
        Extent3d {
            width,
            height,
            depth_or_array_layers,
        },
        TextureDimension::D2,
        data,
        format,
        RenderAssetUsages::RENDER_WORLD,
    );
    if depth_or_array_layers == 6 {
        image.texture_view_descriptor = Some(TextureViewDescriptor {
            dimension: Some(TextureViewDimension::Cube),
            ..default()
        });
    }
    image.sampler = ImageSampler::linear();
    image
}
