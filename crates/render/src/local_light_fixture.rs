//! Local-only capture fixture for the reduced local-light pass.
use std::{collections::BTreeMap, fs, path::Path};

use bevy::asset::RenderAssetUsages;
use bevy::image::ImageSampler;
use bevy::prelude::*;
use bevy::render::{extract_resource::ExtractResource, render_resource::*};
use serde::Deserialize;

use crate::camera::MainCamera;
use crate::daynight::{Environment, LoadingEnvironment};
use crate::heights::HeightSampler;
use crate::local_light_occlusion::{trace_heightfield, trace_local_light_occlusion};
use crate::locational_light_audit::{ProfileMatch, match_profile, matches_prefix};
use crate::models::ModelLibrary;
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
}

#[derive(Resource, Clone, ExtractResource)]
pub(crate) struct LocalLightFixtures(pub Vec<LocalLightFixture>);

pub(crate) struct LocalLightCapture {
    params: LocalLightParams,
    ray_cube: Image,
    sphere_lut: Image,
}

impl LocalLightCapture {
    pub fn read(path: &Path) -> Result<Self, String> {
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
            sphere_lut: read_texture(
                &capture,
                root,
                "textureUnitPS3",
                [64, 64, 1],
                "R16_FLOAT",
                TextureFormat::R16Float,
                2,
            )?,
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
        let fixtures = captures.into_iter().enumerate().map(|(index, capture)| LocalLightFixture {
            params: capture.params,
            ready: index >= locators.len(),
            ray_cube: images.add(capture.ray_cube),
            sphere_lut: images.add(capture.sphere_lut),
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
            "local-light hybrid fixture: {model}/{locator} at {center}, {:.6} m from capture center; rebuilt range {range:.6} m, captured sphere LUT retained",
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
