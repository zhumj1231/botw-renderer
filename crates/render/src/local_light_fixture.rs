//! Local-only capture fixture for the reduced local-light pass.
use std::{collections::BTreeMap, fs, path::Path};

use bevy::asset::RenderAssetUsages;
use bevy::image::ImageSampler;
use bevy::prelude::*;
use bevy::render::{extract_resource::ExtractResource, render_resource::*};
use serde::Deserialize;

use crate::camera::MainCamera;
use crate::daynight::{Environment, LoadingEnvironment};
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

#[derive(Resource, Clone, ExtractResource)]
pub(crate) struct LocalLightFixture {
    pub params: LocalLightParams,
    pub ready: bool,
    pub ray_cube: Handle<Image>,
    pub sphere_lut: Handle<Image>,
}

pub(crate) struct LocalLightCapture {
    params: LocalLightParams,
    ray_cube: Image,
    sphere_lut: Image,
}

impl LocalLightCapture {
    pub fn read(path: &Path) -> Result<Self, String> {
        let json = fs::read(path).map_err(|error| error.to_string())?;
        let capture: Capture = serde_json::from_slice(&json).map_err(|error| error.to_string())?;
        if (capture.native_frame, capture.native_draw) != (4188, 12706) {
            return Err("expected frame 4188 draw 12706 sphere-light fixture".into());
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

    pub fn install(self, app: &mut App, locator: Option<LocatorSelector>) {
        let mut images = app.world_mut().resource_mut::<Assets<Image>>();
        let fixture = LocalLightFixture {
            params: self.params,
            ready: locator.is_none(),
            ray_cube: images.add(self.ray_cube),
            sphere_lut: images.add(self.sphere_lut),
        };
        app.insert_resource(fixture);
        if let Some(locator) = locator {
            app.insert_resource(locator).add_systems(Last, resolve_locator);
        }
    }
}

/// A hybrid diagnostic selector. Spatial matching keeps the capture's ray cube and AABB valid.
#[derive(Clone, Resource)]
pub(crate) struct LocatorSelector {
    actor: String,
    prefix: String,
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

fn resolve_locator(
    selector: Res<LocatorSelector>,
    mut fixture: ResMut<LocalLightFixture>,
    objects: Res<Objects>,
    models: Res<ModelLibrary>,
    environment: Res<Environment>,
    loading: Res<LoadingEnvironment>,
    placed: Query<(&PlacedObject, &GlobalTransform)>,
    cameras: Query<&GlobalTransform, With<MainCamera>>,
    mut exit: MessageWriter<AppExit>,
) {
    const MATCH_TOLERANCE: f32 = 0.01;
    if fixture.ready || !objects.is_settled() || loading.is_loading() {
        return;
    }
    let Ok(camera) = cameras.single() else {
        return;
    };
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
            if center.distance(captured) <= MATCH_TOLERANCE
                && matches!(
                    match_profile(&environment.renderer.locational_lights, model, &locator.name),
                    ProfileMatch::Matched { .. }
                )
            {
                matches.push((model, locator.name.as_str(), center));
            }
        }
    }
    let [(model, locator, center)] = matches.as_slice() else {
        error!(
            "local-light hybrid fixture: {}/{} found {} uniquely profiled locators within {MATCH_TOLERANCE} m of capture center {captured}",
            selector.actor, selector.prefix, matches.len(),
        );
        exit.write(AppExit::error());
        return;
    };
    let view_center = camera.to_matrix().inverse().transform_point3(*center);
    let range = fixture.params.gate_params.x;
    if !view_center.is_finite() || view_center.z.abs() < 1e-4 || range <= 0.0 {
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
    fixture.params.light_world = center.extend(1.0);
    fixture.ready = true;
    info!(
        "local-light hybrid fixture: {model}/{locator} at {center}, {:.6} m from capture center; captured range, RGB, bounds and textures retained",
        center.distance(captured),
    );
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
    let [width, height, depth_or_array_layers] = extent;
    if data.len() != (width * height * depth_or_array_layers) as usize * bytes_per_pixel {
        return Err(format!("unexpected size for {}", path.display()));
    }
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
    Ok(image)
}
