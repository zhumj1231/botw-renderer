//! Optional late field AO filter; independent from the early analyzer input.
use super::color;
use bevy::asset::{load_internal_asset, uuid_handle};
use bevy::core_pipeline::FullscreenShader;
use bevy::prelude::*;
use bevy::render::render_resource::binding_types::{sampler, texture_2d};
use bevy::render::render_resource::*;
use bevy::render::renderer::{RenderContext, RenderDevice};
use bevy::render::texture::CachedTexture;
use bevy::render::{RenderApp, RenderStartup};

const SHADER: Handle<Shader> = uuid_handle!("90efc206-0465-4598-91b8-f86c30165fba");
const FORMAT: TextureFormat = TextureFormat::R8Unorm;
pub(super) fn enabled() -> bool {
    std::env::var_os("BOTW_FIELD_LATE_AO").as_deref() == Some("1".as_ref())
}
pub(super) struct LateAoPlugin;
impl Plugin for LateAoPlugin {
    fn build(&self, app: &mut App) {
        load_internal_asset!(app, SHADER, "late_ao.wgsl", Shader::from_wgsl);
        if let Some(render) = app.get_sub_app_mut(RenderApp) {
            render.add_systems(RenderStartup, init);
        }
    }
}
pub(super) struct Targets {
    half: [CachedTexture; 2],
    quarter: [CachedTexture; 2],
}
pub(super) fn allocate(
    size: Extent3d,
    get: &mut impl FnMut(&'static str, TextureFormat, Extent3d) -> CachedTexture,
) -> Targets {
    let quarter = Extent3d {
        width: (size.width / 2).max(1),
        height: (size.height / 2).max(1),
        ..size
    };
    Targets {
        half: [
            get("late_ao_half_a", FORMAT, size),
            get("late_ao_half_b", FORMAT, size),
        ],
        quarter: [
            get("late_ao_quarter_a", FORMAT, quarter),
            get("late_ao_quarter_b", FORMAT, quarter),
        ],
    }
}
#[derive(Resource)]
pub(super) struct Pipelines {
    layout: BindGroupLayoutDescriptor,
    ids: [CachedRenderPipelineId; 6],
    sampler: Sampler,
}
fn init(
    mut commands: Commands,
    device: Res<RenderDevice>,
    cache: Res<PipelineCache>,
    fullscreen: Res<FullscreenShader>,
) {
    let layout = BindGroupLayoutDescriptor::new(
        "late_ao",
        &BindGroupLayoutEntries::sequential(
            ShaderStages::FRAGMENT,
            (
                texture_2d(TextureSampleType::Float { filterable: true }),
                sampler(SamplerBindingType::Filtering),
                texture_2d(TextureSampleType::Float { filterable: true }),
            ),
        ),
    );
    let names = [
        "half_x",
        "half_y",
        "downsample",
        "quarter_x",
        "quarter_y",
        "resolve",
    ];
    let ids = names.map(|name| {
        cache.queue_render_pipeline(RenderPipelineDescriptor {
            label: Some(format!("field_late_ao_{name}").into()),
            layout: vec![layout.clone()],
            vertex: fullscreen.to_vertex_state(),
            fragment: Some(FragmentState {
                shader: SHADER,
                entry_point: Some(name.into()),
                targets: vec![Some(ColorTargetState {
                    format: if name == "resolve" {
                        TextureFormat::Rgba8Unorm
                    } else {
                        FORMAT
                    },
                    blend: None,
                    write_mask: if name == "resolve" {
                        ColorWrites::BLUE
                    } else {
                        ColorWrites::ALL
                    },
                })],
                ..default()
            }),
            ..default()
        })
    });
    let sampler = device.create_sampler(&SamplerDescriptor {
        label: Some("late_ao_linear"),
        mag_filter: FilterMode::Linear,
        min_filter: FilterMode::Linear,
        ..default()
    });
    commands.insert_resource(Pipelines {
        layout,
        ids,
        sampler,
    });
}
pub(super) struct Passes {
    stages: Vec<(RenderPipeline, BindGroup)>,
}
impl Pipelines {
    pub(super) fn prepare(
        &self,
        cache: &PipelineCache,
        device: &RenderDevice,
        expand: &TextureView,
        targets: &Targets,
    ) -> Option<Passes> {
        let sources = [
            expand,
            &targets.half[0].default_view,
            &targets.half[1].default_view,
            &targets.quarter[0].default_view,
            &targets.quarter[1].default_view,
            &targets.quarter[0].default_view,
        ];
        let layout = cache.get_bind_group_layout(&self.layout);
        let stages = self
            .ids
            .iter()
            .zip(sources)
            .enumerate()
            .map(|(index, (id, source))| {
                let pipeline = cache.get_render_pipeline(*id)?.clone();
                let group = device.create_bind_group(
                    "late_ao_inputs",
                    &layout,
                    &BindGroupEntries::sequential((
                        source,
                        &self.sampler,
                        &targets.half[if index == 1 { 0 } else { 1 }].default_view,
                    )),
                );
                Some((pipeline, group))
            })
            .collect::<Option<Vec<_>>>()?;
        Some(Passes { stages })
    }
}
impl Passes {
    pub(super) fn draw(&self, render: &mut RenderContext, targets: &Targets, expand: &TextureView) {
        let views = [
            &targets.half[0].default_view,
            &targets.half[1].default_view,
            &targets.quarter[0].default_view,
            &targets.quarter[1].default_view,
            &targets.quarter[0].default_view,
            expand,
        ];
        for (index, ((pipeline, group), view)) in self.stages.iter().zip(views).enumerate() {
            let mut attachment = color(view).unwrap();
            if index == 5 {
                attachment.ops.load = LoadOp::Load;
            }
            let mut pass = render.begin_tracked_render_pass(RenderPassDescriptor {
                label: Some("field late AO"),
                color_attachments: &[Some(attachment)],
                ..default()
            });
            pass.set_render_pipeline(pipeline);
            pass.set_bind_group(0, group, &[]);
            pass.draw(0..3, 0..1);
        }
    }
}
