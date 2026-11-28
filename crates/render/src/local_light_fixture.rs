//! Local-only capture fixture for the reduced local-light pass.
use std::{collections::BTreeMap, fs, path::Path};

use bevy::asset::RenderAssetUsages;
use bevy::image::ImageSampler;
use bevy::prelude::*;
use bevy::render::{extract_resource::ExtractResource, render_resource::*};
use serde::Deserialize;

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

    pub fn install(self, app: &mut App) {
        let mut images = app.world_mut().resource_mut::<Assets<Image>>();
        let fixture = LocalLightFixture {
            params: self.params,
            ray_cube: images.add(self.ray_cube),
            sphere_lut: images.add(self.sphere_lut),
        };
        app.insert_resource(fixture);
    }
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
