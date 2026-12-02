use super::{CubeFrame, CubeTargets};
use bevy::asset::{load_internal_asset, uuid_handle};
use bevy::prelude::*;
use bevy::render::render_asset::RenderAssets;
use bevy::render::render_resource::*;
use bevy::render::renderer::{RenderContext, RenderDevice};
use bevy::render::texture::GpuImage;
use bevy::render::{Render, RenderApp, RenderStartup};

const SHADER: Handle<Shader> = uuid_handle!("26e6c47d-cff2-4bd0-8415-f7687c23ca43");
const STAGING_SIZE: u32 = 64;
const FILTER_PASSES: [u32; 4] = [1, 2, 3, 6];
// Final bank after the 64-square seed and each level's ping-pong sequence.
const BANKS: [usize; 4] = [0, 0, 1, 1];

#[derive(Resource)]
pub(super) struct NativeFilterState {
    banks: [Texture; 2],
    layout: BindGroupLayoutDescriptor,
    pipeline: CachedComputePipelineId,
    sampler: Sampler,
    ready: bool,
}
impl NativeFilterState {
    pub(super) fn ready(&self) -> bool {
        self.ready
    }
    pub(super) fn source(&self, specular_mip: u32, face: u32) -> Option<TextureView> {
        if !self.ready || !(2..=5).contains(&specular_mip) || face >= 6 {
            return None;
        }
        let mip = specular_mip - 2;
        Some(
            self.banks[BANKS[mip as usize]].create_view(&TextureViewDescriptor {
                dimension: Some(TextureViewDimension::D2),
                base_mip_level: mip,
                mip_level_count: Some(1),
                base_array_layer: face,
                array_layer_count: Some(1),
                ..default()
            }),
        )
    }
}

pub(super) fn install(app: &mut App) {
    load_internal_asset!(app, SHADER, "native_filter.wgsl", Shader::from_wgsl);
    app.sub_app_mut(RenderApp)
        .add_systems(RenderStartup, init)
        .add_systems(
            Render,
            run_filter
                .after(super::copy_faces)
                .before(super::temporal::PublishCube),
        );
}

fn init(mut commands: Commands, device: Res<RenderDevice>, cache: Res<PipelineCache>) {
    let texture = || {
        device.create_texture(&TextureDescriptor {
            label: Some("native_cube_staging"),
            size: Extent3d {
                width: STAGING_SIZE,
                height: STAGING_SIZE,
                depth_or_array_layers: 6,
            },
            mip_level_count: 4,
            sample_count: 1,
            dimension: TextureDimension::D2,
            format: TextureFormat::Rgba16Float,
            usage: TextureUsages::TEXTURE_BINDING | TextureUsages::STORAGE_BINDING,
            view_formats: &[],
        })
    };
    let layout = BindGroupLayoutDescriptor::new(
        "native_cube_filter",
        &[
            BindGroupLayoutEntry {
                binding: 0,
                visibility: ShaderStages::COMPUTE,
                ty: BindingType::Texture {
                    sample_type: TextureSampleType::Float { filterable: true },
                    view_dimension: TextureViewDimension::Cube,
                    multisampled: false,
                },
                count: None,
            },
            BindGroupLayoutEntry {
                binding: 1,
                visibility: ShaderStages::COMPUTE,
                ty: BindingType::Sampler(SamplerBindingType::Filtering),
                count: None,
            },
            BindGroupLayoutEntry {
                binding: 2,
                visibility: ShaderStages::COMPUTE,
                ty: BindingType::StorageTexture {
                    access: StorageTextureAccess::WriteOnly,
                    format: TextureFormat::Rgba16Float,
                    view_dimension: TextureViewDimension::D2Array,
                },
                count: None,
            },
        ],
    );
    let pipeline = cache.queue_compute_pipeline(ComputePipelineDescriptor {
        label: Some("native_cube_filter".into()),
        layout: vec![layout.clone()],
        shader: SHADER,
        entry_point: Some("filter_cube_faces".into()),
        ..default()
    });
    let sampler = device.create_sampler(&SamplerDescriptor {
        label: Some("native_cube_filter"),
        mag_filter: FilterMode::Linear,
        min_filter: FilterMode::Linear,
        mipmap_filter: MipmapFilterMode::Nearest,
        ..default()
    });
    commands.insert_resource(NativeFilterState {
        banks: [texture(), texture()],
        layout,
        pipeline,
        sampler,
        ready: false,
    });
}

fn run_filter(
    frame: Res<CubeFrame>,
    targets: Option<Res<CubeTargets>>,
    images: Res<RenderAssets<GpuImage>>,
    mut state: ResMut<NativeFilterState>,
    cache: Res<PipelineCache>,
    device: Res<RenderDevice>,
    mut ctx: RenderContext,
) {
    if !frame.filter {
        return;
    }
    let Some(raw) = targets.and_then(|t| images.get(&t.cube)) else {
        return;
    };
    let Some(pipeline) = cache.get_compute_pipeline(state.pipeline) else {
        return;
    };
    let layout = cache.get_bind_group_layout(&state.layout);
    let mut source_bank: Option<usize> = None;
    let mut source_mip = 0;
    for (stage, passes) in FILTER_PASSES.into_iter().enumerate() {
        let stage = stage as u32;
        let width = STAGING_SIZE >> stage;
        for _ in 0..passes {
            let dest = match source_bank {
                None => 0,
                Some(bank) => 1 - bank,
            };
            let (source, base_mip) = match source_bank {
                None => (&raw.texture, 0),
                Some(bank) => (&state.banks[bank], source_mip),
            };
            let source_view = source.create_view(&TextureViewDescriptor {
                dimension: Some(TextureViewDimension::Cube),
                base_mip_level: base_mip,
                mip_level_count: Some(1),
                base_array_layer: 0,
                array_layer_count: Some(6),
                ..default()
            });
            let dest_view = state.banks[dest].create_view(&TextureViewDescriptor {
                dimension: Some(TextureViewDimension::D2Array),
                base_mip_level: stage,
                mip_level_count: Some(1),
                base_array_layer: 0,
                array_layer_count: Some(6),
                ..default()
            });
            let group = device.create_bind_group(
                "native_cube_filter",
                &layout,
                &BindGroupEntries::sequential((&source_view, &state.sampler, &dest_view)),
            );
            let mut pass = ctx
                .command_encoder()
                .begin_compute_pass(&ComputePassDescriptor {
                    label: Some("native_cube_filter"),
                    ..default()
                });
            pass.set_pipeline(pipeline);
            pass.set_bind_group(0, &group, &[]);
            pass.dispatch_workgroups(width.div_ceil(8), width.div_ceil(8), 6);
            drop(pass);
            source_bank = Some(dest);
            source_mip = stage;
        }
    }
    state.ready = true;
}
