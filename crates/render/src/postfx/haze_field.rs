//! FieldHaze_Plus in the cloud ReducedBuffer, using the forward particle
//! material and the main view's lighting and atmosphere bindings.

use bevy::ecs::system::SystemParam;
use bevy::mesh::MeshVertexBufferLayoutRef;
use bevy::pbr::{MeshPipeline, MeshPipelineKey, MeshViewBindGroup, ViewKeyCache};
use bevy::prelude::*;
use bevy::render::mesh::{RenderMesh, RenderMeshBufferInfo, allocator::MeshAllocator};
use bevy::render::render_asset::RenderAssets;
use bevy::render::render_resource::binding_types::{sampler, texture_2d, uniform_buffer};
use bevy::render::render_resource::*;
use bevy::render::renderer::{RenderDevice, RenderQueue};
use bevy::render::storage::GpuShaderBuffer;
use bevy::render::texture::GpuImage;
use bevy::render::view::ExtractedView;
use bevy::shader::ShaderDefVal;
use std::collections::HashMap;

use crate::clouds::CloudShadows;
use crate::effects::{HazeDraws, HazeStage, PARTICLE_SHADER, ParticleMaterial};

#[derive(Clone, Copy, ShaderType)]
struct FieldHazeProjector {
    u: Vec4,
    v: Vec4,
    w: Vec4,
    drift: Vec4,
}

#[derive(SystemParam)]
pub(crate) struct ReducedFieldHaze<'w, 's> {
    draws: Option<Res<'w, HazeDraws>>,
    clouds: Option<Res<'w, CloudShadows>>,
    evaluate_visibility: Local<'s, Option<bool>>,
    meshes: Res<'w, RenderAssets<RenderMesh>>,
    allocator: Res<'w, MeshAllocator>,
    buffers: Res<'w, RenderAssets<GpuShaderBuffer>>,
    mesh_pipeline: Res<'w, MeshPipeline>,
    view_keys: Res<'w, ViewKeyCache>,
    pipelines: Local<
        's,
        HashMap<(MeshPipelineKey, MeshVertexBufferLayoutRef, u8, bool, HazeStage), CachedRenderPipelineId>,
    >,
}

fn field_layout(device: &RenderDevice, evaluate_visibility: bool) -> BindGroupLayoutDescriptor {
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
    if evaluate_visibility {
        layout
            .entries
            .extend_from_slice(&BindGroupLayoutEntries::with_indices(
                ShaderStages::FRAGMENT,
                (
                    (
                        14,
                        texture_2d(TextureSampleType::Float { filterable: true }),
                    ),
                    (15, sampler(SamplerBindingType::Filtering)),
                    (16, uniform_buffer::<FieldHazeProjector>(false)),
                ),
            ));
    }
    layout
}

fn queue_pipeline(
    mesh_pipeline: &MeshPipeline,
    key: MeshPipelineKey,
    mesh: &RenderMesh,
    material_layout: &BindGroupLayoutDescriptor,
    cull: u8,
    evaluate_visibility: bool,
    stage: HazeStage,
    cache: &PipelineCache,
) -> Result<CachedRenderPipelineId, SpecializedMeshPipelineError> {
    let camera_haze = matches!(stage, HazeStage::NearFieldHaze | HazeStage::DistantFieldHaze);
    let mut desc = mesh_pipeline.specialize(key, &mesh.layout)?;
    desc.label = Some(stage_label(stage).into());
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
    if stage == HazeStage::FieldHaze {
        match std::env::var("BOTW_FIELD_HAZE_ALPHA_PROBE").as_deref() {
            Ok("1") => frag.shader_defs.push("BOTW_FIELD_HAZE_ALPHA_PROBE".into()),
            Ok("material") => frag.shader_defs.push("BOTW_FIELD_HAZE_MATERIAL_ALPHA_PROBE".into()),
            Ok("count") => frag.shader_defs.push("BOTW_FIELD_HAZE_FRAGMENT_COUNT".into()),
            Ok("factors") => frag.shader_defs.push("BOTW_FIELD_HAZE_ALPHA_FACTORS".into()),
            Ok("material-factors") => frag.shader_defs.push("BOTW_FIELD_HAZE_MATERIAL_FACTORS".into()),
            Ok("uv-slot0") => frag.shader_defs.push("BOTW_FIELD_HAZE_UV_SLOT0".into()),
            Ok("uv-slot1") => frag.shader_defs.push("BOTW_FIELD_HAZE_UV_SLOT1".into()),
            _ => {}
        }
    }
    for defs in [&mut desc.vertex.shader_defs, &mut frag.shader_defs] {
        defs.push("BOTW_FIELD_HAZE_REDUCED".into());
        if camera_haze {
            defs.push("BOTW_CAMERA_FIELD_HAZE".into());
        }
        if stage == HazeStage::NearFieldHaze {
            defs.push("BOTW_NEAR_FIELD_HAZE_VERTEX".into());
            if std::env::var_os("BOTW_NEAR_HAZE_CUBE_MIP16").as_deref() == Some("1".as_ref()) {
                defs.push("BOTW_NEAR_HAZE_CUBE_MIP16".into());
            }
            if std::env::var_os("BOTW_NEAR_HAZE_VERTEX_ANALYZER").as_deref() == Some("1".as_ref()) {
                defs.push("BOTW_NEAR_HAZE_VERTEX_ANALYZER".into());
            }
            if std::env::var_os("BOTW_NEAR_HAZE_EFFECT_FLAT").as_deref() == Some("1".as_ref()) {
                defs.push("BOTW_NEAR_HAZE_EFFECT_FLAT".into());
            }
        }
        if stage == HazeStage::DistantFieldHaze {
            defs.push("BOTW_DISTANT_FIELD_HAZE".into());
        }
        defs.push(ShaderDefVal::UInt("MATERIAL_BIND_GROUP".into(), 3));
        if evaluate_visibility {
            defs.push("BOTW_FIELD_HAZE_SHADOW_TARGET".into());
        }
    }
    let attenuation = if camera_haze {
        BlendFactor::OneMinusSrcAlpha
    } else {
        BlendFactor::One
    };
    frag.targets = vec![Some(ColorTargetState {
        format: TextureFormat::Rgba16Float,
        blend: Some(BlendState {
            color: BlendComponent {
                src_factor: BlendFactor::SrcAlpha,
                dst_factor: attenuation,
                operation: BlendOperation::Add,
            },
            alpha: BlendComponent {
                src_factor: BlendFactor::Zero,
                dst_factor: attenuation,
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

fn stage_label(stage: HazeStage) -> &'static str {
    match stage {
        HazeStage::NearFieldHaze => "reduced_near_field_haze",
        HazeStage::DistantFieldHaze => "reduced_distant_field_haze",
        _ => "reduced_field_haze",
    }
}

impl ReducedFieldHaze<'_, '_> {
    #[allow(clippy::too_many_arguments)]
    pub(crate) fn draw(
        &mut self,
        stage: HazeStage,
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
        let evaluate_visibility = stage == HazeStage::FieldHaze
            && *self.evaluate_visibility.get_or_insert_with(|| {
                std::env::var_os("BOTW_FIELD_HAZE_SHADOW_TARGET").is_some_and(|value| value == "1")
            });
        if evaluate_visibility && self.clouds.is_none() {
            warn_once!("FieldHaze_Plus shadow target needs the terrain deferred cloud bindings");
        }
        let mut cloud_projector = None;
        if evaluate_visibility
            && let Some(clouds) = &self.clouds
            && let Some(image) = images.get(&clouds.shadow_map)
        {
            let mut rows = UniformBuffer::from(FieldHazeProjector {
                u: clouds.params.shadow_u,
                v: clouds.params.shadow_v,
                w: clouds.params.shadow_w,
                drift: Vec4::new(clouds.params.shadow.z, clouds.params.shadow.w, 0.0, 0.0),
            });
            rows.write_buffer(device, queue);
            cloud_projector = Some((image, rows));
        }
        let evaluate_visibility = cloud_projector.is_some();
        let mut layout = None;
        for (_, handle, material) in draws.0.iter().filter(|draw| draw.0 == stage) {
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
            let layout = layout.get_or_insert_with(|| field_layout(device, evaluate_visibility));
            let mesh_key = view_key | MeshPipelineKey::from_bits_retain(mesh.key_bits.bits());
            let cull = material.key.cull;
            let key = (mesh_key, mesh.layout.clone(), cull, evaluate_visibility, stage);
            let pipeline = if let Some(&pipeline) = self.pipelines.get(&key) {
                pipeline
            } else {
                let result = queue_pipeline(
                    &self.mesh_pipeline,
                    mesh_key,
                    mesh,
                    layout,
                    cull,
                    evaluate_visibility,
                    stage,
                    cache,
                );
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
            let entries = BindGroupEntries::sequential((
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
            ));
            let extended_entries = cloud_projector.as_ref().map(|(image, rows)| {
                let mut extended = entries.to_vec();
                extended.extend_from_slice(&BindGroupEntries::with_indices((
                    (14, &image.texture_view),
                    (15, &image.sampler),
                    (16, rows.binding().unwrap()),
                )));
                extended
            });
            let group = device.create_bind_group(
                "reduced_field_haze",
                &cache.get_bind_group_layout(layout),
                extended_entries.as_deref().unwrap_or(&entries),
            );
            let mut pass = encoder.begin_render_pass(&RenderPassDescriptor {
                label: Some(stage_label(stage)),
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
            match stage {
                HazeStage::NearFieldHaze => {
                    debug_once!("Near FieldHaze submitted {count} indices to ReducedBuffer");
                }
                HazeStage::DistantFieldHaze => {
                    debug_once!("Distant FieldHaze submitted {count} indices to ReducedBuffer");
                }
                _ => {}
            }
        }
    }
}
