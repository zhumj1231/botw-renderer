//! Experimental prior-object raster for terrain overlap. No capture inputs.
use super::geometry::draw_geometry;
use super::{ALBEDO_FORMAT, NORMAL_FORMAT, TerrainGBuffer, color, target};
use crate::object_material::ObjectMaterial;
use bevy::asset::{load_internal_asset, uuid_handle};
use bevy::core_pipeline::core_3d::{CORE_3D_DEPTH_FORMAT, main_opaque_pass_3d};
use bevy::core_pipeline::prepass::ViewPrepassTextures;
use bevy::core_pipeline::schedule::{Core3d, Core3dSystems};
use bevy::mesh::{MeshVertexBufferLayoutRef, VertexBufferLayout};
use bevy::prelude::*;
use bevy::render::mesh::{RenderMesh, RenderMeshBufferInfo, allocator::MeshAllocator};
use bevy::render::render_asset::RenderAssets;
use bevy::render::render_resource::{
    binding_types::{sampler, texture_2d, uniform_buffer},
    *,
};
use bevy::render::renderer::{RenderContext, RenderDevice, RenderQueue, ViewQuery};
use bevy::render::sync_world::MainEntity;
use bevy::render::texture::{CachedTexture, GpuImage, TextureCache};
use bevy::render::view::{
    ViewUniform, ViewUniformOffset, ViewUniforms, visibility::RenderVisibleEntities,
};
use bevy::render::{Extract, ExtractSchedule, Render, RenderApp, RenderStartup, RenderSystems};
use std::collections::HashMap;

const SHADER: Handle<Shader> = uuid_handle!("ea8dc505-7590-4de9-8d0d-773ec60fc354");

/// Install from TerrainGBufferPlugin. The environment gate prevents allocations.
pub(super) fn install(app: &mut App) {
    let objects = std::env::var_os("BOTW_FIELD_TERRAIN_OVERLAP").as_deref() == Some("1".as_ref());
    let stone = std::env::var_os("BOTW_FIELD_STONE_PRIOR").as_deref() == Some("1".as_ref());
    if !objects && !stone {
        return;
    }
    load_internal_asset!(app, SHADER, "prior_objects.wgsl", Shader::from_wgsl);
    let Some(render_app) = app.get_sub_app_mut(RenderApp) else {
        return;
    };
    render_app
        .insert_resource(IncludeStone(stone))
        .init_resource::<Objects>()
        .add_systems(RenderStartup, init)
        .add_systems(Render, prepare.in_set(RenderSystems::PrepareResources))
        .add_systems(
            Core3d,
            draw.after(Core3dSystems::Prepass)
                .before(draw_geometry)
                .before(main_opaque_pass_3d)
                .in_set(Core3dSystems::MainPass),
        );
    if objects {
        render_app.add_systems(ExtractSchedule, extract);
    }
}

#[derive(Resource)]
struct IncludeStone(bool);

#[derive(Component)]
pub(crate) struct PriorTargets {
    pub(super) albedo: CachedTexture,
    pub(super) normal: CachedTexture,
    pub(super) eye_depth: CachedTexture,
    pub(super) depth: CachedTexture,
    pub(super) ready: bool,
    pub(super) include_stone: bool,
}

impl PriorTargets {
    pub(crate) fn capture_attachments(&self) -> Option<[&Texture; 3]> {
        (self.ready && self.include_stone).then_some([
            &self.albedo.texture,
            &self.normal.texture,
            &self.eye_depth.texture,
        ])
    }
}

#[derive(Clone)]
struct Object {
    mesh: AssetId<Mesh>,
    image: AssetId<Image>,
    transform: Mat4,
    tint: [f32; 4],
    gloss: f32,
}
#[derive(Resource, Default)]
struct Objects(HashMap<MainEntity, Object>);

fn extract(
    query: Extract<
        Query<(
            Entity,
            &Mesh3d,
            &MeshMaterial3d<ObjectMaterial>,
            &GlobalTransform,
        )>,
    >,
    materials: Extract<Res<Assets<ObjectMaterial>>>,
    mut objects: ResMut<Objects>,
) {
    objects.0.clear();
    for (entity, mesh, handle, transform) in &query {
        let Some(material) = materials.get(&handle.0) else {
            continue;
        };
        let Some(image) = &material.base.base_color_texture else {
            continue;
        };
        if material.base.alpha_mode != AlphaMode::Opaque
            || material.extension.wind_intensity != 0.0
            || material.extension.terrain_albedo_blend.is_some()
            || material.extension.leaf.w != 0.0
            || material.extension.dual_uv_x.w > 0.5
            || material.base.uv_transform != bevy::math::Affine2::IDENTITY
            || material.base.base_color_channel != bevy::mesh::UvChannel::Uv0
            || material.base.cull_mode != Some(Face::Back)
        {
            continue;
        }
        let color = material.base.base_color.to_linear();
        let metal = (material.base.metallic.clamp(0.0, 1.0) * 63.75).floor() * (4.0 / 255.0);
        objects.0.insert(
            entity.into(),
            Object {
                mesh: mesh.id(),
                image: image.id(),
                transform: transform.to_matrix(),
                tint: [color.red, color.green, color.blue, metal],
                gloss: material.extension.gloss.y.clamp(0.0, 1.0),
            },
        );
    }
}

fn prepare(
    mut commands: Commands,
    mut cache: ResMut<TextureCache>,
    device: Res<RenderDevice>,
    stone: Res<IncludeStone>,
    views: Query<(Entity, &ViewPrepassTextures), With<TerrainGBuffer>>,
) {
    for (entity, view) in &views {
        let mut make = |label, format| {
            let mut usage = TextureUsages::RENDER_ATTACHMENT | TextureUsages::TEXTURE_BINDING;
            if stone.0
                && crate::capture::snow_stone_prior_audit_enabled()
                && format != CORE_3D_DEPTH_FORMAT
            {
                usage |= TextureUsages::COPY_SRC;
            }
            cache.get(
                &device,
                TextureDescriptor {
                    label: Some(label),
                    size: view.size,
                    mip_level_count: 1,
                    sample_count: 1,
                    dimension: TextureDimension::D2,
                    format,
                    usage,
                    view_formats: &[],
                },
            )
        };
        commands.entity(entity).insert(PriorTargets {
            albedo: make("prior object albedo", ALBEDO_FORMAT),
            normal: make("prior object normal", NORMAL_FORMAT),
            eye_depth: make("prior object eye depth", TextureFormat::R32Float),
            depth: make("prior object depth", CORE_3D_DEPTH_FORMAT),
            ready: false,
            include_stone: stone.0,
        });
    }
}

#[derive(Resource)]
struct Pipeline {
    view: BindGroupLayoutDescriptor,
    image: BindGroupLayoutDescriptor,
}
fn init(mut commands: Commands) {
    commands.insert_resource(Pipeline {
        view: BindGroupLayoutDescriptor::new(
            "prior view",
            &BindGroupLayoutEntries::single(
                ShaderStages::VERTEX,
                uniform_buffer::<ViewUniform>(true),
            ),
        ),
        image: BindGroupLayoutDescriptor::new(
            "prior image",
            &BindGroupLayoutEntries::sequential(
                ShaderStages::FRAGMENT,
                (
                    texture_2d(TextureSampleType::Float { filterable: true }),
                    sampler(SamplerBindingType::Filtering),
                ),
            ),
        ),
    });
}
impl SpecializedMeshPipeline for Pipeline {
    type Key = ();
    fn specialize(
        &self,
        _: (),
        layout: &MeshVertexBufferLayoutRef,
    ) -> Result<RenderPipelineDescriptor, SpecializedMeshPipelineError> {
        let mesh = layout.0.get_layout(&[
            Mesh::ATTRIBUTE_POSITION.at_shader_location(0),
            Mesh::ATTRIBUTE_NORMAL.at_shader_location(1),
            Mesh::ATTRIBUTE_UV_0.at_shader_location(2),
        ])?;
        let attributes = (0..8)
            .map(|i| VertexAttribute {
                format: VertexFormat::Float32x4,
                offset: i * 16,
                shader_location: 3 + i as u32,
            })
            .collect();
        Ok(RenderPipelineDescriptor {
            label: Some("prior objects".into()),
            layout: vec![self.view.clone(), self.image.clone()],
            vertex: VertexState {
                shader: SHADER,
                entry_point: Some("vertex".into()),
                buffers: vec![
                    mesh,
                    VertexBufferLayout {
                        array_stride: 128,
                        step_mode: VertexStepMode::Instance,
                        attributes,
                    },
                ],
                ..default()
            },
            fragment: Some(FragmentState {
                shader: SHADER,
                entry_point: Some("fragment".into()),
                targets: vec![
                    target(ALBEDO_FORMAT),
                    target(NORMAL_FORMAT),
                    target(TextureFormat::R32Float),
                ],
                ..default()
            }),
            primitive: PrimitiveState {
                cull_mode: Some(Face::Back),
                ..default()
            },
            depth_stencil: Some(DepthStencilState {
                format: CORE_3D_DEPTH_FORMAT,
                depth_write_enabled: Some(true),
                depth_compare: Some(CompareFunction::GreaterEqual),
                stencil: default(),
                bias: default(),
            }),
            ..default()
        })
    }
}

struct Batch {
    instances: RawBufferVec<[f32; 32]>,
    pipelines: SpecializedMeshPipelines<Pipeline>,
}
impl Default for Batch {
    fn default() -> Self {
        Self {
            instances: RawBufferVec::new(BufferUsages::VERTEX),
            pipelines: default(),
        }
    }
}

fn draw(
    view: ViewQuery<
        (
            &mut PriorTargets,
            &ViewUniformOffset,
            &RenderVisibleEntities,
        ),
        With<TerrainGBuffer>,
    >,
    views: Res<ViewUniforms>,
    objects: Res<Objects>,
    meshes: Res<RenderAssets<RenderMesh>>,
    images: Res<RenderAssets<GpuImage>>,
    allocator: Res<MeshAllocator>,
    pipeline: Res<Pipeline>,
    cache: Res<PipelineCache>,
    device: Res<RenderDevice>,
    queue: Res<RenderQueue>,
    mut render: RenderContext,
    mut batch: Local<Batch>,
) {
    let (mut targets, offset, visible) = view.into_inner();
    targets.ready = false;
    let (Some(binding), Some(visible)) = (views.uniforms.binding(), visible.get::<Mesh3d>()) else {
        return;
    };
    let view_group = device.create_bind_group(
        "prior view",
        &cache.get_bind_group_layout(&pipeline.view),
        &BindGroupEntries::single(binding),
    );
    batch.instances.clear();
    let mut draws = Vec::new();
    for &(_, entity) in &visible.entities_cpu_culling {
        let Some(object) = objects.0.get(&entity) else {
            continue;
        };
        let (Some(mesh), Some(image), Some(vertices)) = (
            meshes.get(object.mesh),
            images.get(object.image),
            allocator.mesh_vertex_slice(&object.mesh),
        ) else {
            continue;
        };
        let Ok(id) = batch
            .pipelines
            .specialize(&cache, &pipeline, (), &mesh.layout)
        else {
            continue;
        };
        let Some(program) = cache.get_render_pipeline(id) else {
            continue;
        };
        let indices = match mesh.buffer_info {
            RenderMeshBufferInfo::Indexed {
                index_format,
                count,
            } => {
                let Some(slice) = allocator.mesh_index_slice(&object.mesh) else {
                    continue;
                };
                Some((slice, index_format, count))
            }
            RenderMeshBufferInfo::NonIndexed => None,
        };
        let group = device.create_bind_group(
            "prior texture",
            &cache.get_bind_group_layout(&pipeline.image),
            &BindGroupEntries::sequential((&image.texture_view, &image.sampler)),
        );
        let mut instance = [0.0; 32];
        instance[..16].copy_from_slice(&object.transform.to_cols_array());
        let normal = object.transform.inverse().transpose().to_cols_array();
        instance[16..28].copy_from_slice(&normal[..12]);
        instance[19] = object.gloss;
        instance[28..32].copy_from_slice(&object.tint);
        let index = batch.instances.push(instance) as u32;
        draws.push((program, vertices, indices, mesh.vertex_count, group, index));
    }
    if draws.is_empty() {
        return;
    }
    batch.instances.write_buffer(&device, &queue);
    let Some(instances) = batch.instances.buffer() else {
        return;
    };
    let mut pass = render.begin_tracked_render_pass(RenderPassDescriptor {
        label: Some("prior objects"),
        color_attachments: &[
            color(&targets.albedo.default_view),
            color(&targets.normal.default_view),
            color(&targets.eye_depth.default_view),
        ],
        depth_stencil_attachment: Some(RenderPassDepthStencilAttachment {
            view: &targets.depth.default_view,
            depth_ops: Some(Operations {
                load: LoadOp::Clear(0.0),
                store: StoreOp::Store,
            }),
            stencil_ops: None,
        }),
        ..default()
    });
    pass.set_bind_group(0, &view_group, &[offset.offset]);
    pass.set_vertex_buffer(1, instances.slice(..));
    for (program, vertices, indices, count, group, index) in &draws {
        pass.set_render_pipeline(program);
        pass.set_bind_group(1, group, &[]);
        pass.set_vertex_buffer(0, vertices.buffer.slice(..));
        let instance = *index..*index + 1;
        if let Some((indices, format, count)) = indices {
            pass.set_index_buffer(indices.buffer.slice(..), *format);
            pass.draw_indexed(
                indices.range.start..indices.range.start + *count,
                vertices.range.start as i32,
                instance,
            );
        } else {
            pass.draw(
                vertices.range.start..vertices.range.start + *count,
                instance,
            );
        }
    }
    drop(pass);
    targets.ready = true;
}
