use bevy::asset::{RenderAssetUsages, load_internal_asset, uuid_handle};
use bevy::core_pipeline::FullscreenShader;
use bevy::pbr::generate::{
    GeneratorBindGroups, GeneratorPipelines, RenderEnvironmentMap, filtering_system,
    prepare_generated_environment_map_intermediate_textures,
};
use bevy::prelude::*;
use bevy::render::extract_resource::{ExtractResource, ExtractResourcePlugin};
use bevy::render::render_asset::RenderAssets;
use bevy::render::render_resource::binding_types::texture_2d;
use bevy::render::render_resource::*;
use bevy::render::renderer::{RenderContext, RenderDevice};
use bevy::render::storage::GpuShaderBuffer;
use bevy::render::texture::GpuImage;
use bevy::render::{Render, RenderApp, RenderStartup, RenderSystems};

use crate::capture::{CUBE_AUDIT_MIP, CUBE_AUDIT_ROW_PITCH, CubeMipReadback};

use super::native_filter::NativeFilterState;
use super::{CubeFrame, FACE_SIZE};

const MIP_COUNT: u32 = FACE_SIZE.ilog2() + 1;
const PUBLISH_SHADER: Handle<Shader> = uuid_handle!("536bf189-b876-430f-98ec-18523f40a892");
const SOURCE_WEIGHT: f32 = 0.2;

#[derive(SystemSet, Debug, Hash, PartialEq, Eq, Clone)]
pub(crate) struct PublishCube;

pub(super) fn install(app: &mut App, native_filter: bool) {
    load_internal_asset!(app, PUBLISH_SHADER, "publish.wgsl", Shader::from_wgsl);
    // Keep the publication format independent of filter choice for parity tests.
    let format = match std::env::var("BOTW_CUBE_PUBLISH_FORMAT").as_deref() {
        Ok("rgba16f") => TextureFormat::Rgba16Float,
        Ok("r11g11b10f") => TextureFormat::Rg11b10Ufloat,
        _ if native_filter => TextureFormat::Rg11b10Ufloat,
        _ => TextureFormat::Rgba16Float,
    };
    app.insert_resource(TemporalTargets {
        filtered: default(),
        published: default(),
        format,
    })
    .add_plugins((
        ExtractResourcePlugin::<TemporalTargets>::default(),
        ExtractResourcePlugin::<CubeMipReadback>::default(),
    ));
    app.sub_app_mut(RenderApp)
        .insert_resource(PublishFormat(format))
        .add_systems(RenderStartup, init_pipeline)
        .add_systems(
            Render,
            (
                redirect_specular_output
                    .after(RenderSystems::PrepareAssets)
                    .before(prepare_generated_environment_map_intermediate_textures),
                publish_faces
                    .in_set(PublishCube)
                    .after(filtering_system)
                    .before(RenderSystems::Render),
                copy_published_mip
                    .after(PublishCube)
                    .before(RenderSystems::Render)
                    .run_if(resource_exists::<CubeMipReadback>),
            ),
        );
}

fn copy_published_mip(
    targets: Res<TemporalTargets>,
    probe: Res<CubeMipReadback>,
    images: Res<RenderAssets<GpuImage>>,
    buffers: Res<RenderAssets<GpuShaderBuffer>>,
    mut ctx: RenderContext,
) {
    let (Some(published), Some(buffer)) =
        (images.get(&targets.published), buffers.get(&probe.buffer))
    else {
        return;
    };
    let mut source = published.texture.as_image_copy();
    source.mip_level = CUBE_AUDIT_MIP;
    ctx.command_encoder().copy_texture_to_buffer(
        source,
        TexelCopyBufferInfo {
            buffer: &buffer.buffer,
            layout: TexelCopyBufferLayout {
                offset: 0,
                bytes_per_row: Some(CUBE_AUDIT_ROW_PITCH),
                rows_per_image: Some(probe.size.height),
            },
        },
        probe.size,
    );
}

#[derive(Resource, Clone, ExtractResource)]
pub(super) struct TemporalTargets {
    filtered: Handle<Image>,
    published: Handle<Image>,
    format: TextureFormat,
}

impl TemporalTargets {
    pub(super) fn allocate(&mut self, images: &mut Assets<Image>) -> EnvironmentMapLight {
        self.filtered = images.add(cube_image(
            FACE_SIZE,
            MIP_COUNT,
            TextureFormat::Rgba16Float,
            TextureUsages::STORAGE_BINDING,
        ));
        self.published = images.add(cube_image(
            FACE_SIZE,
            MIP_COUNT,
            self.format,
            TextureUsages::RENDER_ATTACHMENT
                | if crate::capture::cube_audit_enabled() {
                    TextureUsages::COPY_SRC
                } else {
                    TextureUsages::empty()
                },
        ));
        let diffuse = images.add(cube_image(
            32,
            1,
            TextureFormat::Rgba16Float,
            TextureUsages::STORAGE_BINDING,
        ));
        EnvironmentMapLight {
            diffuse_map: diffuse,
            specular_map: self.published.clone(),
            intensity: crate::daynight::SKY_LIGHT,
            ..default()
        }
    }
}

fn cube_image(size: u32, mip_count: u32, format: TextureFormat, usage: TextureUsages) -> Image {
    let mut image = Image::new_fill(
        Extent3d {
            width: size,
            height: size,
            depth_or_array_layers: 6,
        },
        TextureDimension::D2,
        &[0; 8],
        format,
        RenderAssetUsages::all(),
    );
    image.data = None;
    image.texture_descriptor.mip_level_count = mip_count;
    image.texture_descriptor.usage = TextureUsages::TEXTURE_BINDING | usage;
    image.texture_view_descriptor = Some(TextureViewDescriptor {
        dimension: Some(TextureViewDimension::Cube),
        ..default()
    });
    image
}

// Keep the handle extracted by lighting and CubeMean stable. Redirect just
// the generator's render-world output, before it makes its storage views.
fn redirect_specular_output(
    targets: Option<Res<TemporalTargets>>,
    images: Res<RenderAssets<GpuImage>>,
    mut maps: Query<&mut RenderEnvironmentMap>,
) {
    let Some(targets) = targets else { return };
    let (Some(filtered), Some(published)) = (
        images.get(&targets.filtered),
        images.get(&targets.published),
    ) else {
        return;
    };
    for mut map in &mut maps {
        if map.specular_map.texture.id() == published.texture.id() {
            map.specular_map = filtered.clone();
        }
    }
}

#[derive(Resource)]
struct PublishPipeline {
    layout: BindGroupLayoutDescriptor,
    pipeline: CachedRenderPipelineId,
}

#[derive(Resource)]
struct PublishFormat(TextureFormat);

fn init_pipeline(
    mut commands: Commands,
    fullscreen: Res<FullscreenShader>,
    cache: Res<PipelineCache>,
    format: Res<PublishFormat>,
) {
    let layout = BindGroupLayoutDescriptor::new(
        "cube_temporal_publish",
        &BindGroupLayoutEntries::sequential(
            ShaderStages::FRAGMENT,
            (texture_2d(TextureSampleType::Float { filterable: false }),),
        ),
    );
    let weights = BlendComponent {
        src_factor: BlendFactor::Constant,
        dst_factor: BlendFactor::OneMinusConstant,
        operation: BlendOperation::Add,
    };
    let pipeline = cache.queue_render_pipeline(RenderPipelineDescriptor {
        label: Some("cube_temporal_publish".into()),
        layout: vec![layout.clone()],
        vertex: fullscreen.to_vertex_state(),
        fragment: Some(FragmentState {
            shader: PUBLISH_SHADER,
            entry_point: Some("publish".into()),
            targets: vec![Some(ColorTargetState {
                format: format.0,
                blend: Some(BlendState {
                    color: weights,
                    alpha: weights,
                }),
                write_mask: ColorWrites::ALL,
            })],
            ..default()
        }),
        ..default()
    });
    commands.insert_resource(PublishPipeline { layout, pipeline });
}

fn publish_faces(
    targets: Option<Res<TemporalTargets>>,
    frame: Res<CubeFrame>,
    images: Res<RenderAssets<GpuImage>>,
    filtered_views: Query<(&RenderEnvironmentMap, &GeneratorBindGroups)>,
    generator: Option<Res<GeneratorPipelines>>,
    pipeline: Option<Res<PublishPipeline>>,
    native_filter: Option<Res<NativeFilterState>>,
    cache: Res<PipelineCache>,
    device: Res<RenderDevice>,
    mut ctx: RenderContext,
    mut next_pair: Local<Option<u32>>,
) {
    let (Some(targets), Some(generator), Some(pipeline)) = (targets, generator, pipeline) else {
        return;
    };
    if native_filter.as_ref().is_some_and(|filter| !filter.ready()) {
        return;
    }
    let (Some(filtered), Some(published), Some(render_pipeline)) = (
        images.get(&targets.filtered),
        images.get(&targets.published),
        cache.get_render_pipeline(pipeline.pipeline),
    ) else {
        return;
    };
    if frame.hold {
        return;
    }
    if frame.filter
        && filtered_views
            .iter()
            .any(|(map, _)| map.specular_map.texture.id() == filtered.texture.id())
        && cache.get_compute_pipeline(generator.radiance).is_some()
        && cache.get_compute_pipeline(generator.irradiance).is_some()
        && cache
            .get_compute_pipeline(generator.downsample_first)
            .is_some()
        && cache
            .get_compute_pipeline(generator.downsample_second)
            .is_some()
        && cache.get_compute_pipeline(generator.copy).is_some()
    {
        next_pair.get_or_insert(0);
    }
    let Some(first) = *next_pair else { return };
    for face in first..first + 2 {
        for mip in 0..MIP_COUNT {
            let subresource = TextureViewDescriptor {
                dimension: Some(TextureViewDimension::D2),
                base_mip_level: mip,
                mip_level_count: Some(1),
                base_array_layer: face,
                array_layer_count: Some(1),
                ..default()
            };
            let incoming = native_filter
                .as_ref()
                .and_then(|filter| filter.source(mip, face))
                .unwrap_or_else(|| filtered.texture.create_view(&subresource));
            let history = published.texture.create_view(&subresource);
            let bind_group = device.create_bind_group(
                "cube_temporal_publish",
                &cache.get_bind_group_layout(&pipeline.layout),
                &BindGroupEntries::sequential((&incoming,)),
            );
            let mut pass = ctx
                .command_encoder()
                .begin_render_pass(&RenderPassDescriptor {
                    label: Some("cube_temporal_publish"),
                    color_attachments: &[Some(RenderPassColorAttachment {
                        view: &history,
                        depth_slice: None,
                        resolve_target: None,
                        ops: Operations {
                            load: LoadOp::Load,
                            store: StoreOp::Store,
                        },
                    })],
                    ..default()
                });
            pass.set_pipeline(render_pipeline);
            pass.set_bind_group(0, &bind_group, &[]);
            pass.set_blend_constant(
                LinearRgba::new(SOURCE_WEIGHT, SOURCE_WEIGHT, SOURCE_WEIGHT, SOURCE_WEIGHT).into(),
            );
            pass.draw(0..3, 0..1);
        }
    }
    *next_pair = Some((first + 2) % 6);
}
