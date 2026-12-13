// SI-PFX-02: curve output treated as linear light.
//! The game's post-processing in place of Bevy's bloom and tone mapping:
//! the bloom of `agl::pfx::Bloom` and the tone curve of KSys
//! `hdr_compose` (Wii U v208; programs and CPU uploads in
//! `docs/research/wiiu-postfx-materials.md`).
//!
//! Bloom (`0x03aa0714`): a mask at a quarter of the frame (`bloom_mask`:
//! what is brighter than the threshold, clamped, times the intensity),
//! four levels each half the one before (a bilinear halving, then a
//! nine-texel gaussian across and down), then the levels gathered from the
//! smallest up with the blend constant: level 3 = level 4 · colour 4 +
//! level 3 · colour 3, level 2 = level 3 · colour 3 + level 2 · colour 2,
//! level 1 = level 2 · gather + level 1 · gather · colour 1 (colours times
//! their alpha). `hdr_compose` adds level 1 to the frame before the curve.
//!
//! The curve's output is linear light: KSys draws into R10G10B10A2 and the
//! TV buffer is sRGB (`0x03a1147c`), which the viewer's sRGB surface
//! repeats. Bevy's tone mapping is off (`Tonemapping::None`).
//!
//! Open: how the viewer's exposed colour maps onto the game's HDR buffer
//! (`BOTW_HDR_SCALE`, 1 by default), which variant of the curve a frame
//! uses (`BOTW_TONE=lut` for the colour table, PS 549), later writers of
//! `cParam` and of the bloom's scale `+0xc10`, and how KSys hands the
//! palettes' `Bloom*` to the bloom (read by name here).

use bevy::asset::{load_internal_asset, uuid_handle};
use bevy::core_pipeline::FullscreenShader;
use bevy::core_pipeline::schedule::{Core3d, Core3dSystems};
use bevy::core_pipeline::tonemapping::tonemapping;
use bevy::prelude::*;
use bevy::render::camera::ExtractedCamera;
use bevy::render::extract_component::{
    ComponentUniforms, DynamicUniformIndex, ExtractComponent, ExtractComponentPlugin,
    UniformComponentPlugin,
};
use bevy::render::render_asset::RenderAssets;
use bevy::render::render_resource::binding_types::{sampler, texture_2d, uniform_buffer};
use bevy::render::render_resource::*;
use bevy::render::renderer::{RenderContext, RenderDevice, RenderQueue, ViewQuery};
use bevy::render::storage::GpuShaderBuffer;
use bevy::render::texture::{CachedTexture, GpuImage, TextureCache};
use bevy::render::view::{ViewDepthTexture, ViewTarget};
use bevy::render::{Render, RenderApp, RenderStartup, RenderSystems};

use crate::daynight::{Environment, Sky};
use crate::{clouds::reduced::ReducedFrame, volume_mask::VolumeMaskTextures};

pub(crate) mod haze_field;
pub(crate) mod haze_live;
mod haze_raster;
mod heat_haze;
mod overlay;

const SHADER: Handle<Shader> = uuid_handle!("5b0e8c3a-2f47-4d19-9a6e-71c4d2e8b035");

/// The format of the bloom's levels (internal format `0x1a`: GX2
/// R11_G11_B10_FLOAT).
const LEVEL_FORMAT: TextureFormat = TextureFormat::Rg11b10Ufloat;
/// The mask's size against the frame (`+0xc04`).
const MASK_SCALE: f32 = 0.25;
/// Levels after the mask.
const LEVELS: usize = 4;
/// The bloom is skipped for frames smaller than this.
const SMALLEST_FRAME: u32 = 64;

/// The mask's luminance weights (`0x03a9d594`, bits 0x3e990afe,
/// 0x3f162c23, 0x3dea7371), divided by their sum as the game does.
const MASK_WEIGHTS: Vec3 = Vec3::new(0.298_912, 0.586_611, 0.114_478);
/// `cParam` from the KSys constructor (`0x034051f0`): the saturation at
/// black and white and in the middle.
// SI-PFX-01: tone and bloom inputs not traced past the constructor.
const SATURATION_ENDS: f32 = 0.99;
const SATURATION_MIDDLE: f32 = 1.17;
/// The bloom's scale on the threshold and its range (`+0xc10`, 1 from the
/// constructor; later writers not traced).
const BLOOM_SCALE: f32 = 1.0;

pub struct PostFxPlugin;

impl Plugin for PostFxPlugin {
    fn build(&self, app: &mut App) {
        load_internal_asset!(app, SHADER, "postfx.wgsl", Shader::from_wgsl);
        overlay::register_shader(app);
        haze_raster::register_shader(app);
        heat_haze::register_shader(app);
        app.insert_resource(ToneChoice::from_env())
            .add_plugins((
                ExtractComponentPlugin::<PostFx>::default(),
                ExtractComponentPlugin::<heat_haze::HeatHazeParams>::default(),
                UniformComponentPlugin::<PostFx>::default(),
            ))
            .add_systems(PostUpdate, update_postfx);
        let Some(render_app) = app.get_sub_app_mut(RenderApp) else {
            return;
        };
        render_app
            .add_systems(RenderStartup, overlay::init)
            .add_systems(RenderStartup, haze_live::init)
            .add_systems(RenderStartup, heat_haze::init)
            .add_systems(RenderStartup, init_pipelines)
            .add_systems(
                Render,
                prepare_levels.in_set(RenderSystems::PrepareResources),
            )
            .add_systems(
                Core3d,
                game_postfx
                    .before(tonemapping)
                    .in_set(Core3dSystems::PostProcess),
            );
    }
}

/// Which variant of `hdr_compose` to draw, and the scale from the viewer's
/// exposed colour to the game's HDR values (both open, see the module).
#[derive(Resource, Clone, Copy, Debug, PartialEq)]
pub struct ToneChoice {
    pub color_table: bool,
    pub hdr_scale: f32,
    /// `BOTW_NO_BLOOM`: the curve alone, to see what the bloom adds.
    pub no_bloom: bool,
    /// Test zero weights for flagged layers against the wet-weather captures.
    pub zero_unused_bloom: bool,
}

impl ToneChoice {
    fn from_env() -> Self {
        // SI-PFX-01: tone and bloom inputs not traced past the constructor.
        let color_table = std::env::var("BOTW_TONE").is_ok_and(|v| v == "lut");
        let hdr_scale = std::env::var("BOTW_HDR_SCALE")
            .ok()
            .and_then(|v| v.parse().ok())
            .filter(|s: &f32| *s > 0.0)
            .unwrap_or(1.0);
        Self {
            color_table,
            hdr_scale,
            no_bloom: std::env::var_os("BOTW_NO_BLOOM").is_some(),
            zero_unused_bloom: std::env::var("BOTW_ZERO_UNUSED_BLOOM").is_ok_and(|v| v == "1"),
        }
    }
}

/// The camera's post-processing, as uploaded to `postfx.wgsl`.
#[derive(Component, ExtractComponent, ShaderType, Clone, Copy, Debug, PartialEq)]
pub struct PostFx {
    pub mask_weight: Vec4,
    pub mask_param: Vec4,
    pub layer1: Vec4,
    pub layer2: Vec4,
    pub layer3: Vec4,
    pub layer4: Vec4,
    pub final_gather: Vec4,
    pub tone: Vec4,
    pub correction: Vec4,
    pub haze_palette: Vec4,
}

impl Default for PostFx {
    fn default() -> Self {
        postfx(&Environment::fallback(), None, ToneChoice::from_env())
    }
}

/// A colour times its alpha, as the bloom's CPU uploads it.
fn weighted(color: [f32; 4]) -> Vec4 {
    let c = Vec4::from(color);
    (c.truncate() * c.w).extend(1.0)
}

/// The post-processing for the palette and weather in `sky` (the renderer's
/// base values without one).
pub fn postfx(environment: &Environment, sky: Option<&Sky>, choice: ToneChoice) -> PostFx {
    let base = &environment.renderer.bloom;
    // The palettes' `BloomThreshhold`, `BloomIntencity` and
    // `BloomClampedLuminance` in place of the base's, times the weather's
    // factors (`TempMgr`'s chase on the field's row, `climate::Moisture`).
    // SI-PFX-01: tone and bloom inputs not traced past the constructor.
    let (threshold, intensity, clamped) = match sky {
        Some(sky) => (
            sky.palette.bloom.threshold * sky.scalars.bloom_threshold,
            sky.palette.bloom.intensity * sky.scalars.bloom_intensity,
            base.clamped_luminance
                .map(|_| sky.palette.bloom.clamped_luminance),
        ),
        None => (base.threshold, base.intensity, base.clamped_luminance),
    };
    // `0x03a9e648`: the threshold and its range times the scale; nothing
    // blooms with no range.
    let range = base.threshold_range * BLOOM_SCALE;
    let over_range = if range > 0.0 { 1.0 / range } else { 0.0 };
    let weights = MASK_WEIGHTS / 1.000_001;
    let mask_weight = (weights * over_range).extend(-threshold * BLOOM_SCALE * over_range);
    let mask_param = Vec4::new(
        clamped.unwrap_or(0.0) * over_range,
        0.0,
        intensity,
        if clamped.is_some() { 1.0 } else { 0.0 },
    );
    // In the captured field, the far levels flagged NoUse draw their
    // colour from dir_main. The diffuse colour's alpha is their gain.
    let light_bloom = sky.and_then(|sky| {
        let alpha = sky.palette.light_color_alpha?;
        let rgb = Vec3::from(sky.palette.light_color) * sky.light_feature;
        Some((rgb * alpha).extend(alpha))
    });
    let statics = &environment.palette_static;
    let layer = |i: usize| {
        let (color, unused) = statics.bloom_layers[i];
        match (unused, choice.zero_unused_bloom) {
            (true, true) => Vec4::ZERO,
            (true, false) if i >= 2 => light_bloom.unwrap_or_else(|| weighted(base.colors[i])),
            (true, false) => weighted(base.colors[i]),
            (false, _) => weighted(color),
        }
    };
    let correction = &environment.renderer.color;
    let (saturation, brightness) = if correction.enable {
        (correction.saturation, correction.brightness)
    } else {
        (1.0, 1.0)
    };
    let volume_mask_light_color = std::env::var_os("BOTW_VOLUME_MASK_LIGHT_COLOR").as_deref()
        == Some("1".as_ref());
    PostFx {
        haze_palette: sky.map_or(Vec4::ZERO, |sky| {
            let base = if volume_mask_light_color {
                Vec3::from_array(sky.palette.light_color)
            } else {
                Vec3::from_array(sky.palette.volume_mask_color[..3].try_into().unwrap())
            };
            (base * sky.light_feature)
                .extend(sky.palette.volume_mask_intensity * sky.scalars.volume_mask)
        }),
        mask_weight,
        mask_param,
        layer1: layer(0),
        layer2: layer(1),
        layer3: layer(2),
        layer4: layer(3),
        final_gather: weighted(statics.bloom_compose_color),
        tone: Vec4::new(
            if choice.color_table { 1.0 } else { 0.0 },
            SATURATION_ENDS,
            SATURATION_MIDDLE - SATURATION_ENDS,
            choice.hdr_scale,
        ),
        correction: Vec4::new(
            saturation,
            brightness,
            if base.enable && !choice.no_bloom {
                1.0
            } else {
                0.0
            },
            0.0,
        ),
    }
}

impl PostFx {
    /// The blend constants of the three gathering passes (level 3, 2, 1).
    fn blend_constants(&self) -> [Vec4; 3] {
        let gather = (self.final_gather.truncate() * self.layer1.truncate()).extend(1.0);
        [self.layer3, self.layer2, gather]
    }
}

fn update_postfx(
    sky: Option<Res<Sky>>,
    environment: Option<Res<Environment>>,
    climate: Option<Res<crate::climate::Climate>>,
    clock: Option<Res<crate::daynight::TimeOfDay>>,
    time: Option<Res<Time>>,
    choice: Res<ToneChoice>,
    mut commands: Commands,
    mut cameras: Query<(Entity, Option<&mut PostFx>, Option<&Projection>), crate::camera::MainCamera>,
) {
    let Some(environment) = environment else {
        return;
    };
    let new = postfx(&environment, sky.as_deref(), *choice);
    let climate_name = climate
        .as_deref()
        .and_then(|c| asset_format::eco::CLIMATES.get(c.current).copied());
    let hours = clock.as_deref().map_or(12.0, |c| c.hours);
    let strength = heat_haze::heat_haze_strength(climate_name, hours);
    let deterministic = std::env::var_os("BOTW_DETERMINISTIC_CAPTURE").is_some();
    let scroll_y = if deterministic {
        heat_haze::DETERMINISTIC_SCROLL_Y
    } else {
        time.as_deref().map_or(0.0, |t| t.elapsed_secs() * 0.35)
    };
    for (entity, current, projection) in &mut cameras {
        match current {
            Some(mut current) => {
                current.set_if_neq(new);
            }
            None => {
                commands.entity(entity).insert(new);
            }
        }
        let near = match projection {
            Some(Projection::Perspective(p)) => p.near,
            _ => 1.0,
        };
        commands
            .entity(entity)
            .insert(heat_haze::HeatHazeParams(Vec4::new(
                strength,
                scroll_y,
                16.0 / 9.0,
                near,
            )));
    }
}

#[derive(Resource)]
struct PostFxPipelines {
    single: BindGroupLayoutDescriptor,
    compose: BindGroupLayoutDescriptor,
    sampler: Sampler,
    mask: CachedRenderPipelineId,
    copy: CachedRenderPipelineId,
    blur_x: CachedRenderPipelineId,
    blur_y: CachedRenderPipelineId,
    gather: [CachedRenderPipelineId; 3],
    hdr_compose: CachedRenderPipelineId,
}

fn init_pipelines(
    mut commands: Commands,
    render_device: Res<RenderDevice>,
    fullscreen_shader: Res<FullscreenShader>,
    pipeline_cache: Res<PipelineCache>,
) {
    let single = BindGroupLayoutDescriptor::new(
        "postfx_single",
        &BindGroupLayoutEntries::sequential(
            ShaderStages::FRAGMENT,
            (
                texture_2d(TextureSampleType::Float { filterable: true }),
                sampler(SamplerBindingType::Filtering),
                uniform_buffer::<PostFx>(true),
            ),
        ),
    );
    let compose = BindGroupLayoutDescriptor::new(
        "postfx_compose",
        &BindGroupLayoutEntries::sequential(
            ShaderStages::FRAGMENT,
            (
                texture_2d(TextureSampleType::Float { filterable: true }),
                sampler(SamplerBindingType::Filtering),
                uniform_buffer::<PostFx>(true),
                texture_2d(TextureSampleType::Float { filterable: true }),
            ),
        ),
    );
    let sampler = render_device.create_sampler(&SamplerDescriptor {
        label: Some("postfx"),
        mag_filter: FilterMode::Linear,
        min_filter: FilterMode::Linear,
        ..default()
    });
    let pipeline = |entry: &'static str,
                    layout: &BindGroupLayoutDescriptor,
                    format: TextureFormat,
                    blend: Option<BlendState>| {
        pipeline_cache.queue_render_pipeline(RenderPipelineDescriptor {
            label: Some(format!("postfx_{entry}").into()),
            layout: vec![layout.clone()],
            vertex: fullscreen_shader.to_vertex_state(),
            fragment: Some(FragmentState {
                shader: SHADER,
                entry_point: Some(entry.into()),
                targets: vec![Some(ColorTargetState {
                    format,
                    blend,
                    write_mask: ColorWrites::ALL,
                })],
                ..default()
            }),
            ..default()
        })
    };
    // The gathering blend (`0x03a9f934`, CB_BLEND_CONTROL 0x0d010d01):
    // source · 1 + destination · constant.
    let gathering = Some(BlendState {
        color: BlendComponent {
            src_factor: BlendFactor::One,
            dst_factor: BlendFactor::Constant,
            operation: BlendOperation::Add,
        },
        alpha: BlendComponent::REPLACE,
    });
    commands.insert_resource(PostFxPipelines {
        mask: pipeline("mask", &single, LEVEL_FORMAT, None),
        copy: pipeline("copy", &single, LEVEL_FORMAT, None),
        blur_x: pipeline("blur_x", &single, LEVEL_FORMAT, None),
        blur_y: pipeline("blur_y", &single, LEVEL_FORMAT, None),
        gather: [
            pipeline("compose4", &single, LEVEL_FORMAT, gathering),
            pipeline("compose3", &single, LEVEL_FORMAT, gathering),
            pipeline("compose_final", &single, LEVEL_FORMAT, gathering),
        ],
        hdr_compose: pipeline(
            "hdr_compose",
            &compose,
            // The HDR main texture (the camera has `Hdr`).
            TextureFormat::Rgba16Float,
            None,
        ),
        single,
        compose,
        sampler,
    });
}

/// The bloom's mask and levels (`levels[0]` is the mask) and a scratch
/// texture per level for the blur's first pass.
#[derive(Component)]
struct BloomLevels {
    levels: Vec<CachedTexture>,
    scratch: Vec<CachedTexture>,
}

/// The mask's size: a quarter of the frame, rounded up to four texels
/// (`0x03aa0714`).
fn mask_size(frame: UVec2) -> UVec2 {
    let quarter = (frame.as_vec2() * MASK_SCALE).as_uvec2();
    (quarter + 3) & !3
}

fn prepare_levels(
    mut commands: Commands,
    mut texture_cache: ResMut<TextureCache>,
    render_device: Res<RenderDevice>,
    views: Query<(Entity, &ExtractedCamera, Option<&heat_haze::HeatHazeParams>), With<PostFx>>,
) {
    for (entity, camera, hh) in &views {
        let Some(frame) = camera.physical_viewport_size else {
            continue;
        };
        if frame.x < SMALLEST_FRAME || frame.y < SMALLEST_FRAME {
            commands.entity(entity).remove::<BloomLevels>();
            commands.entity(entity).remove::<heat_haze::HeatHazeTargets>();
            continue;
        }
        if hh.is_some_and(|p| p.0.x > 0.0) {
            heat_haze::prepare(&mut commands, entity, frame, &mut texture_cache, &render_device);
        } else {
            commands.entity(entity).remove::<heat_haze::HeatHazeTargets>();
        }
        let base = mask_size(frame);
        let audit = crate::capture::postfx_tone_audit_enabled();
        let mut texture = |label: &'static str, level: usize| {
            let size = (base >> level as u32).max(UVec2::ONE);
            texture_cache.get(
                &render_device,
                TextureDescriptor {
                    label: Some(label),
                    size: Extent3d {
                        width: size.x,
                        height: size.y,
                        depth_or_array_layers: 1,
                    },
                    mip_level_count: 1,
                    sample_count: 1,
                    dimension: TextureDimension::D2,
                    format: LEVEL_FORMAT,
                    usage: TextureUsages::RENDER_ATTACHMENT | TextureUsages::TEXTURE_BINDING
                        | if audit && level == 1 { TextureUsages::COPY_SRC } else { TextureUsages::empty() },
                    view_formats: &[],
                },
            )
        };
        let levels = (0..=LEVELS)
            .map(|i| texture("postfx_bloom_level", i))
            .collect();
        let scratch = (1..=LEVELS)
            .map(|i| texture("postfx_bloom_scratch", i))
            .collect();
        commands
            .entity(entity)
            .insert(BloomLevels { levels, scratch });
    }
}

/// One fullscreen draw into `target` (cleared first unless `blend_constant`
/// asks to blend with what is there).
fn draw(
    encoder: &mut CommandEncoder,
    label: &'static str,
    target: &TextureView,
    (pipeline, bind_group, offset): (&RenderPipeline, &BindGroup, u32),
    blend_constant: Option<Vec4>,
) {
    let load = match blend_constant {
        Some(_) => LoadOp::Load,
        None => LoadOp::Clear(Default::default()),
    };
    let mut pass = encoder.begin_render_pass(&RenderPassDescriptor {
        label: Some(label),
        color_attachments: &[Some(RenderPassColorAttachment {
            view: target,
            depth_slice: None,
            resolve_target: None,
            ops: Operations {
                load,
                store: StoreOp::Store,
            },
        })],
        depth_stencil_attachment: None,
        timestamp_writes: None,
        occlusion_query_set: None,
        multiview_mask: None,
    });
    pass.set_pipeline(pipeline);
    pass.set_bind_group(0, bind_group, &[offset]);
    if let Some(c) = blend_constant {
        pass.set_blend_constant(LinearRgba::new(c.x, c.y, c.z, c.w).into());
    }
    pass.draw(0..3, 0..1);
}

fn game_postfx(
    view: ViewQuery<(
        &ViewTarget,
        &PostFx,
        &DynamicUniformIndex<PostFx>,
        Option<&BloomLevels>,
        Option<&VolumeMaskTextures>,
        Option<&ViewDepthTexture>,
        Option<&crate::terrain_gbuffer::Targets>,
        Option<&crate::terrain_gbuffer::PriorTargets>,
        Option<&heat_haze::HeatHazeParams>,
        Option<&heat_haze::HeatHazeTargets>,
    )>,
    pipelines: Res<PostFxPipelines>,
    heat_haze_pipe: Option<Res<heat_haze::HeatHazePipeline>>,
    pipeline_cache: Res<PipelineCache>,
    uniforms: Res<ComponentUniforms<PostFx>>,
    overlay: Option<Res<overlay::OverlayReplay>>,
    reduced: Option<Res<ReducedFrame>>,
    images: Res<RenderAssets<GpuImage>>,
    probe: Option<Res<crate::capture::SceneReadback>>,
    buffers: Res<RenderAssets<GpuShaderBuffer>>,
    queue: Res<RenderQueue>,
    mut ctx: RenderContext,
) {
    let (target, settings, uniform_index, levels, volume, depth, gbuffer, prior, hh_params, hh_targets) =
        view.into_inner();
    let Some(uniform) = uniforms.binding() else {
        return;
    };
    let get = |id| pipeline_cache.get_render_pipeline(id);
    let (Some(mask), Some(copy), Some(blur_x), Some(blur_y), Some(hdr_compose)) = (
        get(pipelines.mask),
        get(pipelines.copy),
        get(pipelines.blur_x),
        get(pipelines.blur_y),
        get(pipelines.hdr_compose),
    ) else {
        return;
    };
    let gather: Option<Vec<&RenderPipeline>> = pipelines.gather.iter().map(|&id| get(id)).collect();
    let Some(gather) = gather else { return };
    let offset = uniform_index.index();
    let single_layout = pipeline_cache.get_bind_group_layout(&pipelines.single);
    let device = ctx.render_device().clone();
    let single = |input: &TextureView| {
        device.create_bind_group(
            "postfx_single",
            &single_layout,
            &BindGroupEntries::sequential((input, &pipelines.sampler, uniform.clone())),
        )
    };

    if let Some(probe) = probe.as_deref()
        && let Some(buffer) = buffers.get(&probe.buffer)
        && let Some(depth) = depth
    {
        probe.copy(
            ctx.command_encoder(),
            &buffer.buffer,
            target.main_texture(),
            &depth.texture,
        );
    }
    if let Some(probe) = probe.as_deref()
        && let Some(buffer) = probe
            .gbuffer
            .as_ref()
            .and_then(|handle| buffers.get(handle))
        && let Some(attachments) = gbuffer.and_then(|targets| targets.capture_attachments())
    {
        probe.copy_gbuffer(ctx.command_encoder(), &buffer.buffer, attachments);
    }
    if let Some(probe) = probe.as_deref()
        && let Some(buffer) = probe
            .snow_stone_prior
            .as_ref()
            .and_then(|handle| buffers.get(handle))
        && let Some(attachments) = prior.and_then(|targets| targets.capture_attachments())
    {
        probe.copy_snow_stone_prior(ctx.command_encoder(), &buffer.buffer, attachments);
    }
    let post_process = target.post_process_write();
    let bases = volume
        .zip(reduced.as_deref())
        .and_then(|(volume, reduced)| {
            let (full_depth, half_depth, edge_adjust) = reduced.overlay_guides(&images)?;
            Some(overlay::LiveBases {
                scene: post_process.source,
                mask: volume.unmerged_near_mask(),
                full_depth,
                half_depth,
                edge_adjust,
            })
        });
    let bloom_on = settings.correction.z > 0.5;
    let encoder = ctx.command_encoder();
    encoder.push_debug_group("game_postfx");
    let scene = overlay
        .as_deref()
        .and_then(|overlay| {
            overlay.draw(
                encoder,
                &device,
                &queue,
                &pipeline_cache,
                target.main_texture().size(),
                bases,
            )
        })
        .unwrap_or(post_process.source);
    let scene = if let (Some(hh_pipe), Some(hh_p), Some(hh_t), Some(depth)) =
        (heat_haze_pipe.as_deref(), hh_params, hh_targets, depth)
        && hh_p.0.x > 0.0
    {
        let sz = target.main_texture().size();
        let aspect = sz.width as f32 / sz.height.max(1) as f32;
        let params = Vec4::new(hh_p.0.x, hh_p.0.y, aspect, hh_p.0.w);
        let copy_bg = single(scene);
        hh_pipe
            .draw(
                encoder,
                &device,
                &queue,
                &pipeline_cache,
                scene,
                depth.view(),
                hh_t,
                (copy, &copy_bg, offset),
                params,
            )
            .unwrap_or(scene)
    } else {
        scene
    };
    let bloom = match levels {
        Some(levels) if bloom_on => {
            let view = |t: &CachedTexture| t.default_view.clone();
            let lv: Vec<TextureView> = levels.levels.iter().map(view).collect();
            let sc: Vec<TextureView> = levels.scratch.iter().map(view).collect();
            let source = single(scene);
            draw(encoder, "bloom_mask", &lv[0], (mask, &source, offset), None);
            for i in 0..LEVELS {
                let (level, halved, across) = (single(&lv[i]), single(&lv[i + 1]), single(&sc[i]));
                draw(
                    encoder,
                    "bloom_reduce",
                    &lv[i + 1],
                    (copy, &level, offset),
                    None,
                );
                draw(
                    encoder,
                    "bloom_gaussian",
                    &sc[i],
                    (blur_x, &halved, offset),
                    None,
                );
                draw(
                    encoder,
                    "bloom_gaussian",
                    &lv[i + 1],
                    (blur_y, &across, offset),
                    None,
                );
            }
            let constants = settings.blend_constants();
            for (k, level) in [3, 2, 1].into_iter().enumerate() {
                let smaller = single(&lv[level + 1]);
                let pass = (gather[k], &smaller, offset);
                draw(
                    encoder,
                    "bloom_compose",
                    &lv[level],
                    pass,
                    Some(constants[k]),
                );
            }
            Some(lv[1].clone())
        }
        _ => None,
    };
    // Without a bloom the shader skips the texture; bind the frame there.
    let bloom_view = bloom.as_ref().unwrap_or(scene);
    let compose_group = device.create_bind_group(
        "postfx_compose",
        &pipeline_cache.get_bind_group_layout(&pipelines.compose),
        &BindGroupEntries::sequential((scene, &pipelines.sampler, uniform.clone(), bloom_view)),
    );
    let pass = (hdr_compose, &compose_group, offset);
    draw(encoder, "hdr_compose", post_process.destination, pass, None);
    if let Some(probe) = probe.as_deref()
        && let Some(buffer) = probe.postfx_tone.as_ref().and_then(|handle| buffers.get(handle))
        && let Some(audit_offset) = probe.copy_postfx_tone(
            encoder, &buffer.buffer, target.main_texture(),
            levels.filter(|_| bloom_on).map(|levels| &levels.levels[1].texture),
        )
    {
        let rows = [settings.tone.to_array(), settings.correction.to_array()];
        queue.write_buffer(&buffer.buffer, audit_offset, bytemuck::cast_slice(&rows));
    }
    encoder.pop_debug_group();
}

#[cfg(test)]
mod tests {
    use super::*;
    use asset_format::env::Influence;

    #[test]
    fn the_weather_lowers_the_threshold_and_strengthens_the_glow() {
        let environment = Environment::fallback();
        let mut sky = crate::fog::tests::sky_at(&environment, 12.0);
        let choice = ToneChoice {
            color_table: false,
            hdr_scale: 1.0,
            no_bloom: false,
            zero_unused_bloom: false,
        };
        let clear = postfx(&environment, Some(&sky), choice);
        sky.scalars = Influence {
            bloom_threshold: 0.1,
            bloom_intensity: 1.5,
            ..Influence::default()
        };
        let rain = postfx(&environment, Some(&sky), choice);
        // The threshold is minus w over the range (x over the weight).
        let threshold =
            |p: &PostFx| -p.mask_weight.w / p.mask_weight.x * MASK_WEIGHTS.x / 1.000_001;
        assert!((threshold(&clear) - sky.palette.bloom.threshold).abs() < 1e-4);
        assert!((threshold(&rain) - 0.1 * sky.palette.bloom.threshold).abs() < 1e-4);
        assert!(rain.mask_param.z > clear.mask_param.z);
    }

    #[test]
    fn a_layer_marked_unused_has_zero_weight() {
        let mut environment = Environment::fallback();
        environment.renderer.bloom.colors[2] = [1.0, 0.5, 0.25, 1.0];
        environment.palette_static.bloom_layers[2] = ([0.0; 4], true);
        environment.palette_static.bloom_layers[0] = ([1.0, 1.0, 1.0, 0.5], false);
        let mut choice = ToneChoice::from_env();
        choice.zero_unused_bloom = true;
        let p = postfx(&environment, None, choice);
        assert_eq!(p.layer3, Vec4::ZERO);
        assert_eq!(p.layer1, Vec4::new(0.5, 0.5, 0.5, 1.0));
        choice.zero_unused_bloom = false;
        let p = postfx(&environment, None, choice);
        assert_eq!(p.layer3, Vec4::new(1.0, 0.5, 0.25, 1.0));
    }

    #[test]
    fn flagged_far_layers_follow_the_premultiplied_light_colour() {
        let environment = Environment::fallback();
        let mut sky = crate::fog::tests::sky_at(&environment, 12.0);
        sky.palette.light_color = [1.0, 0.8, 0.6];
        sky.palette.light_color_alpha = Some(0.5);
        sky.light_feature = Vec3::new(0.8, 1.0, 0.5);
        let mut choice = ToneChoice::from_env();
        choice.zero_unused_bloom = false;
        let effects = postfx(&environment, Some(&sky), choice);
        assert_eq!(effects.layer3, Vec4::new(0.4, 0.4, 0.15, 0.5));
        assert_eq!(effects.layer4, effects.layer3);
    }

    #[test]
    fn the_mask_is_a_quarter_rounded_up_to_four() {
        assert_eq!(mask_size(UVec2::new(1280, 720)), UVec2::new(320, 180));
        assert_eq!(mask_size(UVec2::new(1920, 1080)), UVec2::new(480, 272));
    }
}
