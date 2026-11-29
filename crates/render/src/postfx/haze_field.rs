//! FieldHaze_Plus in the cloud ReducedBuffer, using the forward particle
//! material and the main view's lighting and atmosphere bindings.

use bevy::ecs::system::SystemParam;
use bevy::mesh::MeshVertexBufferLayoutRef;
use bevy::pbr::{MeshPipeline, MeshPipelineKey, MeshViewBindGroup, ViewKeyCache};
use bevy::prelude::*;
use bevy::render::mesh::{RenderMesh, RenderMeshBufferInfo, allocator::MeshAllocator};
use bevy::render::render_asset::RenderAssets;
use bevy::render::render_resource::binding_types::{texture_2d, uniform_buffer};
use bevy::render::render_resource::*;
use bevy::render::renderer::{RenderDevice, RenderQueue};
use bevy::render::storage::GpuShaderBuffer;
use bevy::render::texture::GpuImage;
use bevy::render::view::ExtractedView;
use bevy::shader::ShaderDefVal;
use std::collections::HashMap;

use crate::effects::{HazeDraws, HazeStage, PARTICLE_SHADER, ParticleMaterial};

#[derive(SystemParam)]
pub(crate) struct ReducedFieldHaze<'w, 's> {
    draws: Option<Res<'w, HazeDraws>>,
    meshes: Res<'w, RenderAssets<RenderMesh>>,
    allocator: Res<'w, MeshAllocator>,
    buffers: Res<'w, RenderAssets<GpuShaderBuffer>>,
    mesh_pipeline: Res<'w, MeshPipeline>,
    view_keys: Res<'w, ViewKeyCache>,
    pipelines: Local<
        's,
        HashMap<(MeshPipelineKey, MeshVertexBufferLayoutRef, u8), CachedRenderPipelineId>,
    >,
}

fn field_layout(device: &RenderDevice) -> BindGroupLayoutDescriptor {
    let mut layout = ParticleMaterial::bind_group_layout_descriptor(device);
    layout
        .entries
        .extend_from_slice(&BindGroupLayoutEntries::with_indices(
            ShaderStages::FRAGMENT,
            (
                (
                    12,
                    texture_2d(TextureSampleType::Float { filterable: false }),
                ),
                (13, uniform_buffer::<Vec4>(false)),
            ),
        ));
    layout
}

fn queue_pipeline(
    mesh_pipeline: &MeshPipeline,
    key: MeshPipelineKey,
    mesh: &RenderMesh,
    material_layout: &BindGroupLayoutDescriptor,
    cull: u8,
    cache: &PipelineCache,
) -> Result<CachedRenderPipelineId, SpecializedMeshPipelineError> {
    let mut desc = mesh_pipeline.specialize(key, &mesh.layout)?;
    desc.label = Some("reduced_field_haze".into());
    desc.layout[2] = mesh_pipeline.get_view_layout(key.into()).empty_layout;
    desc.layout.push(material_layout.clone());
    desc.vertex.shader = PARTICLE_SHADER;
    desc.vertex.entry_point = Some("vertex".into());
    desc.vertex.buffers = vec![mesh.layout.0.get_layout(&[
        Mesh::ATTRIBUTE_POSITION.at_shader_location(0),
        Mesh::ATTRIBUTE_NORMAL.at_shader_location(1),
        Mesh::ATTRIBUTE_UV_0.at_shader_location(2),
        Mesh::ATTRIBUTE_COLOR.at_shader_location(3),
        Mesh::ATTRIBUTE_UV_1.at_shader_location(4),
    ])?];
    let frag = desc
        .fragment
        .as_mut()
        .expect("HDR mesh pipeline has a fragment stage");
    frag.shader = PARTICLE_SHADER;
    frag.entry_point = Some("fragment".into());
    for defs in [&mut desc.vertex.shader_defs, &mut frag.shader_defs] {
        defs.push("BOTW_FIELD_HAZE_REDUCED".into());
        defs.push(ShaderDefVal::UInt("MATERIAL_BIND_GROUP".into(), 3));
    }
    frag.targets = vec![Some(ColorTargetState {
        format: TextureFormat::Rgba16Float,
        blend: Some(BlendState {
            color: BlendComponent {
                src_factor: BlendFactor::SrcAlpha,
                dst_factor: BlendFactor::One,
                operation: BlendOperation::Add,
            },
            alpha: BlendComponent {
                src_factor: BlendFactor::Zero,
                dst_factor: BlendFactor::One,
                operation: BlendOperation::Add,
            },
        }),
        write_mask: ColorWrites::ALL,
    })];
    desc.primitive.cull_mode = match cull {
        1 => Some(Face::Back),
        2 => Some(Face::Front),
        _ => None,
    };
    desc.multisample = MultisampleState::default();
    desc.depth_stencil = None;
    Ok(cache.queue_render_pipeline(desc))
}

impl ReducedFieldHaze<'_, '_> {
    #[allow(clippy::too_many_arguments)]
    pub(crate) fn draw(
        &mut self,
        encoder: &mut CommandEncoder,
        device: &RenderDevice,
        queue: &RenderQueue,
        cache: &PipelineCache,
        view: &ExtractedView,
        view_groups: &MeshViewBindGroup,
        images: &RenderAssets<GpuImage>,
        depth: &TextureView,
        color: &TextureView,
        planes: &UniformBuffer<Vec4>,
    ) {
        let (Some(draws), Some(view_key)) =
            (&self.draws, self.view_keys.get(&view.retained_view_entity))
        else {
            return;
        };
        let view_key = *view_key;
        let Some(planes) = planes.binding() else {
            return;
        };
        let mut layout = None;
        for (_, handle, material) in draws.0.iter().filter(|draw| draw.0 == HazeStage::FieldHaze) {
            let id = handle.id();
            let (Some(mesh), Some(vertices), Some(indices)) = (
                self.meshes.get(id),
                self.allocator.mesh_vertex_slice(&id),
                self.allocator.mesh_index_slice(&id),
            ) else {
                continue;
            };
            let RenderMeshBufferInfo::Indexed {
                index_format,
                count,
            } = mesh.buffer_info
            else {
                continue;
            };
            let layout = layout.get_or_insert_with(|| field_layout(device));
            let mesh_key = view_key | MeshPipelineKey::from_bits_retain(mesh.key_bits.bits());
            let cull = material.key.cull;
            let key = (mesh_key, mesh.layout.clone(), cull);
            let pipeline = if let Some(&pipeline) = self.pipelines.get(&key) {
                pipeline
            } else {
                let result =
                    queue_pipeline(&self.mesh_pipeline, mesh_key, mesh, layout, cull, cache);
                let Ok(pipeline) = result else {
                    error_once!("reduced FieldHaze_Plus mesh specialization failed");
                    return;
                };
                self.pipelines.insert(key, pipeline);
                pipeline
            };
            let Some(pipeline) = cache.get_render_pipeline(pipeline) else {
                continue;
            };
            let (Some(stat), Some(particles), Some(dynamic)) = (
                self.buffers.get(&material.statics),
                self.buffers.get(&material.particles),
                self.buffers.get(&material.dynamic),
            ) else {
                continue;
            };
            let (Some(tex0), Some(tex1), Some(tex2), Some(look), Some(means)) = (
                images.get(&material.tex0),
                images.get(&material.tex1),
                images.get(&material.tex2),
                images.get(&material.look),
                images.get(&material.means),
            ) else {
                continue;
            };
            let mut draw = UniformBuffer::from(material.draw);
            draw.write_buffer(device, queue);
            let group = device.create_bind_group(
                "reduced_field_haze",
                &cache.get_bind_group_layout(layout),
                &BindGroupEntries::sequential((
                    stat.buffer.as_entire_binding(),
                    particles.buffer.as_entire_binding(),
                    dynamic.buffer.as_entire_binding(),
                    draw.binding().unwrap(),
                    &tex0.texture_view,
                    &tex0.sampler,
                    &tex1.texture_view,
                    &tex1.sampler,
                    &tex2.texture_view,
                    &tex2.sampler,
                    &look.texture_view,
                    &means.texture_view,
                    depth,
                    planes.clone(),
                )),
            );
            let mut pass = encoder.begin_render_pass(&RenderPassDescriptor {
                label: Some("reduced_field_haze"),
                color_attachments: &[Some(RenderPassColorAttachment {
                    view: color,
                    depth_slice: None,
                    resolve_target: None,
                    ops: Operations {
                        load: LoadOp::Load,
                        store: StoreOp::Store,
                    },
                })],
                ..default()
            });
            pass.set_pipeline(pipeline);
            pass.set_bind_group(0, &view_groups.main, &view_groups.main_offsets);
            pass.set_bind_group(1, &view_groups.binding_array, &[]);
            pass.set_bind_group(2, &view_groups.empty, &[]);
            pass.set_bind_group(3, &group, &[]);
            pass.set_vertex_buffer(0, *vertices.buffer.slice(..));
            pass.set_index_buffer(*indices.buffer.slice(..), index_format);
            pass.draw_indexed(
                indices.range.start..indices.range.start + count,
                vertices.range.start as i32,
                0..1,
            );
        }
    }
}
