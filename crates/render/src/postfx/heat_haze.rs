//! Native Wii U BotW Heat Haze Mirage (`EID 7753 -> 7761 -> 7772`, `frame64666.rdc`).
//! Runs after half-res particles and immediately before 4-layer Bloom.

use std::f32::consts::TAU;

use bevy::asset::{load_internal_asset, uuid_handle};
use bevy::core_pipeline::FullscreenShader;
use bevy::prelude::*;
use bevy::render::extract_component::ExtractComponent;
use bevy::render::render_resource::binding_types::{
    sampler, texture_2d, texture_depth_2d, uniform_buffer,
};
use bevy::render::render_resource::*;
use bevy::render::renderer::{RenderDevice, RenderQueue};
use bevy::render::texture::{CachedTexture, TextureCache};

use super::LEVEL_FORMAT;

pub(super) const SHADER: Handle<Shader> = uuid_handle!("8c41d3e2-71a9-4b5e-9d12-3f6a82c9e104");

/// Per-camera Heat Haze Mirage parameters: `(strength, scroll_y, aspect, near_m)`.
#[derive(Component, ExtractComponent, Clone, Copy, Debug, Default, PartialEq)]
pub(super) struct HeatHazeParams(pub Vec4);

/// Native scroll phase captured on Gerudo Desert frame 64666 (`12:03:20`).
pub(super) const DETERMINISTIC_SCROLL_Y: f32 = 149.730_93;

pub(super) fn register_shader(app: &mut App) {
    load_internal_asset!(app, SHADER, "heat_haze.wgsl", Shader::from_wgsl);
}

#[derive(ShaderType, Clone, Copy, Debug)]
struct HeatHazeUniform {
    params: Vec4,
}

#[derive(Resource)]
pub(super) struct HeatHazePipeline {
    layout: BindGroupLayoutDescriptor,
    pipeline: CachedRenderPipelineId,
    clamp_sampler: Sampler,
    repeat_sampler: Sampler,
    distort_view: TextureView,
    uniform: Buffer,
}

#[derive(Component)]
pub(super) struct HeatHazeTargets {
    pub(super) half: CachedTexture,
    pub(super) output: CachedTexture,
}

/// Returns whether Heat Haze Mirage is active for the given climate name and hour.
/// Matches Wii U Gerudo Desert captures (`50622/56238/79606/85164`: OFF; `64666/75536`: ON)
/// and Death Mountain summit (`EldinClimateLv2`). Overridable via `BOTW_HEAT_HAZE=0|1`.
pub(super) fn heat_haze_strength(climate_name: Option<&str>, hours: f32) -> f32 {
    if let Ok(val) = std::env::var("BOTW_HEAT_HAZE") {
        return match val.trim() {
            "0" | "false" | "off" => 0.0,
            "1" | "true" | "on" => 1.0,
            other => other.parse::<f32>().unwrap_or(0.0).clamp(0.0, 2.0),
        };
    }
    let Some(name) = climate_name else {
        return 0.0;
    };
    if name.starts_with("GerudoDesert") {
        if (9.5..=17.5).contains(&hours) {
            1.0
        } else {
            0.0
        }
    } else if name == "EldinClimateLv2" {
        1.0
    } else {
        0.0
    }
}

/// Synthesizes a seamless 32x32 2-channel smooth wavy distortion map matching
/// the low-frequency blob spectrum of native `rid 640654` (`32x32 BC5`).
fn build_distortion_texels() -> Vec<u8> {
    const N: usize = 32;
    let mut data = vec![0u8; N * N * 4];
    for y in 0..N {
        let v = y as f32 / N as f32;
        for x in 0..N {
            let u = x as f32 / N as f32;
            let dx = 0.50 * (TAU * (2.0 * u + 1.0 * v + 0.13)).sin()
                + 0.30 * (TAU * (3.0 * u - 2.0 * v + 0.41)).cos()
                + 0.20 * (TAU * (1.0 * u + 3.0 * v + 0.77)).sin();
            let dy = 0.50 * (TAU * (1.0 * u + 2.0 * v + 0.62)).cos()
                + 0.30 * (TAU * (-2.0 * u + 3.0 * v + 0.29)).sin()
                + 0.20 * (TAU * (3.0 * u + 1.0 * v + 0.05)).cos();
            let idx = (y * N + x) * 4;
            data[idx] = ((dx * 0.48 + 0.5).clamp(0.0, 1.0) * 255.0).round() as u8;
            data[idx + 1] = ((dy * 0.48 + 0.5).clamp(0.0, 1.0) * 255.0).round() as u8;
            data[idx + 2] = 0;
            data[idx + 3] = 255;
        }
    }
    data
}

pub(super) fn init(
    mut commands: Commands,
    device: Res<RenderDevice>,
    queue: Res<RenderQueue>,
    fullscreen: Res<FullscreenShader>,
    cache: Res<PipelineCache>,
) {
    let layout = BindGroupLayoutDescriptor::new(
        "postfx_heat_haze_layout",
        &BindGroupLayoutEntries::sequential(
            ShaderStages::FRAGMENT,
            (
                texture_2d(TextureSampleType::Float { filterable: true }),
                texture_2d(TextureSampleType::Float { filterable: true }),
                texture_depth_2d(),
                texture_2d(TextureSampleType::Float { filterable: true }),
                sampler(SamplerBindingType::Filtering),
                sampler(SamplerBindingType::Filtering),
                uniform_buffer::<HeatHazeUniform>(false),
            ),
        ),
    );
    let pipeline = cache.queue_render_pipeline(RenderPipelineDescriptor {
        label: Some("postfx_heat_haze".into()),
        layout: vec![layout.clone()],
        vertex: fullscreen.to_vertex_state(),
        fragment: Some(FragmentState {
            shader: SHADER,
            entry_point: Some("fragment".into()),
            targets: vec![Some(ColorTargetState {
                format: LEVEL_FORMAT,
                blend: None,
                write_mask: ColorWrites::ALL,
            })],
            ..default()
        }),
        ..default()
    });
    let clamp_sampler = device.create_sampler(&SamplerDescriptor {
        label: Some("postfx_heat_haze_clamp"),
        mag_filter: FilterMode::Linear,
        min_filter: FilterMode::Linear,
        address_mode_u: AddressMode::ClampToEdge,
        address_mode_v: AddressMode::ClampToEdge,
        ..default()
    });
    let repeat_sampler = device.create_sampler(&SamplerDescriptor {
        label: Some("postfx_heat_haze_repeat"),
        mag_filter: FilterMode::Linear,
        min_filter: FilterMode::Linear,
        address_mode_u: AddressMode::Repeat,
        address_mode_v: AddressMode::Repeat,
        ..default()
    });
    let tex_size = Extent3d {
        width: 32,
        height: 32,
        depth_or_array_layers: 1,
    };
    let distort_tex = device.create_texture_with_data(
        &queue,
        &TextureDescriptor {
            label: Some("postfx_heat_haze_distort"),
            size: tex_size,
            mip_level_count: 1,
            sample_count: 1,
            dimension: TextureDimension::D2,
            format: TextureFormat::Rgba8Unorm,
            usage: TextureUsages::TEXTURE_BINDING,
            view_formats: &[],
        },
        TextureDataOrder::LayerMajor,
        &build_distortion_texels(),
    );
    let distort_view = distort_tex.create_view(&TextureViewDescriptor::default());
    let uniform = device.create_buffer(&BufferDescriptor {
        label: Some("postfx_heat_haze_uniform"),
        size: std::mem::size_of::<Vec4>() as u64,
        usage: BufferUsages::UNIFORM | BufferUsages::COPY_DST,
        mapped_at_creation: false,
    });
    commands.insert_resource(HeatHazePipeline {
        layout,
        pipeline,
        clamp_sampler,
        repeat_sampler,
        distort_view,
        uniform,
    });
}

pub(super) fn prepare(
    commands: &mut Commands,
    entity: Entity,
    frame: UVec2,
    texture_cache: &mut TextureCache,
    device: &RenderDevice,
) {
    let make = |cache: &mut TextureCache, label: &'static str, size: UVec2| {
        cache.get(
            device,
            TextureDescriptor {
                label: Some(label),
                size: Extent3d {
                    width: size.x.max(1),
                    height: size.y.max(1),
                    depth_or_array_layers: 1,
                },
                mip_level_count: 1,
                sample_count: 1,
                dimension: TextureDimension::D2,
                format: LEVEL_FORMAT,
                usage: TextureUsages::RENDER_ATTACHMENT | TextureUsages::TEXTURE_BINDING,
                view_formats: &[],
            },
        )
    };
    let half = make(texture_cache, "postfx_heat_haze_half", (frame / 2).max(UVec2::ONE));
    let output = make(texture_cache, "postfx_heat_haze_out", frame);
    commands
        .entity(entity)
        .insert(HeatHazeTargets { half, output });
}

impl HeatHazePipeline {
    #[allow(clippy::too_many_arguments)]
    pub(super) fn draw<'a>(
        &self,
        encoder: &mut CommandEncoder,
        device: &RenderDevice,
        queue: &RenderQueue,
        cache: &PipelineCache,
        scene: &TextureView,
        depth: &TextureView,
        targets: &'a HeatHazeTargets,
        copy_pass: (&RenderPipeline, &BindGroup, u32),
        params: Vec4,
    ) -> Option<&'a TextureView> {
        let pipeline = cache.get_render_pipeline(self.pipeline)?;
        queue.write_buffer(&self.uniform, 0, bytemuck::bytes_of(&params.to_array()));
        // Step 1 (native EID 7761): downsample scene HDR to half-res for mip-1 blur.
        super::draw(encoder, "heat_haze_half", &targets.half.default_view, copy_pass, None);
        // Step 2 (native EID 7772): depth-ramped wavy refraction + mip 0/1 blur.
        let layout = cache.get_bind_group_layout(&self.layout);
        let bg = device.create_bind_group(
            "postfx_heat_haze_bg",
            &layout,
            &BindGroupEntries::sequential((
                scene,
                &targets.half.default_view,
                depth,
                &self.distort_view,
                &self.clamp_sampler,
                &self.repeat_sampler,
                self.uniform.as_entire_binding(),
            )),
        );
        let mut pass = encoder.begin_render_pass(&RenderPassDescriptor {
            label: Some("heat_haze"),
            color_attachments: &[Some(RenderPassColorAttachment {
                view: &targets.output.default_view,
                depth_slice: None,
                resolve_target: None,
                ops: Operations {
                    load: LoadOp::Clear(Default::default()),
                    store: StoreOp::Store,
                },
            })],
            depth_stencil_attachment: None,
            timestamp_writes: None,
            occlusion_query_set: None,
            multiview_mask: None,
        });
        pass.set_pipeline(pipeline);
        pass.set_bind_group(0, &bg, &[]);
        pass.draw(0..3, 0..1);
        Some(&targets.output.default_view)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn heat_haze_matches_desert_capture_schedule() {
        // Without BOTW_HEAT_HAZE env override, Gerudo Desert noon/afternoon is ON, dawn/night OFF.
        if std::env::var_os("BOTW_HEAT_HAZE").is_some() {
            return;
        }
        assert_eq!(heat_haze_strength(Some("GerudoDesertClimate"), 4.25), 0.0);
        assert_eq!(heat_haze_strength(Some("GerudoDesertClimate"), 7.37), 0.0);
        assert_eq!(heat_haze_strength(Some("GerudoDesertClimate"), 12.05), 1.0);
        assert_eq!(heat_haze_strength(Some("GerudoDesertClimate"), 17.11), 1.0);
        assert_eq!(heat_haze_strength(Some("GerudoDesertClimate"), 19.37), 0.0);
        assert_eq!(heat_haze_strength(Some("EldinClimateLv2"), 22.36), 1.0);
        assert_eq!(heat_haze_strength(Some("HyrulePlainClimate"), 12.0), 0.0);
    }

    #[test]
    fn distortion_texture_is_centered_and_smooth() {
        let bytes = build_distortion_texels();
        assert_eq!(bytes.len(), 32 * 32 * 4);
        let mean_r: f32 = bytes.iter().step_by(4).map(|&b| f32::from(b)).sum::<f32>() / 1024.0;
        assert!((mean_r - 127.5).abs() < 3.0);
    }
}
