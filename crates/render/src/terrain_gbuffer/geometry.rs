//! Draws visible terrain directly into the field G-buffer. The diagnostic
//! uses Bevy's mesh buffers, material bind groups and opaque scene depth.
use std::collections::HashMap;

use bevy::core_pipeline::core_3d::CORE_3D_DEPTH_FORMAT;
use bevy::core_pipeline::prepass::ViewPrepassTextures;
use bevy::ecs::system::SystemParam;
use bevy::mesh::{MeshVertexBufferLayoutRef, VertexBufferLayout};
use bevy::pbr::{MaterialBindGroupAllocators, PreparedMaterial, RenderMaterialInstances};
use bevy::prelude::*;
use bevy::render::Extract;
use bevy::render::erased_render_asset::ErasedRenderAssets;
use bevy::render::mesh::{
    RenderMesh, RenderMeshBufferInfo,
    allocator::{MeshAllocator, MeshBufferSlice},
};
use bevy::render::render_asset::RenderAssets;
use bevy::render::render_phase::TrackedRenderPass;
use bevy::render::render_resource::{
    binding_types::{texture_2d, uniform_buffer},
    *,
};
use bevy::render::renderer::{RenderContext, RenderDevice, RenderQueue, ViewQuery};
use bevy::render::sync_world::MainEntity;
use bevy::render::view::{
    ViewDepthTexture, ViewUniform, ViewUniformOffset, ViewUniforms,
    visibility::RenderVisibleEntities,
};
use bevy::shader::ShaderDefVal;

use crate::grass::stone::{self, StoneGeometry};
use crate::grass::turf::{self, TurfGeometry};
use crate::grass::{
    self, CARD_SHADER, CROSS_CARD_SHADER, CrossCardGeometry, GrassCardChunk, GrassChunk,
};
use crate::terrain::TerrainTile;
use crate::terrain_material;

use super::prior_objects::PriorTargets;
use super::{
    ALBEDO_FORMAT, CLASS_FORMAT, FIELD_CLASS, NORMAL_FORMAT, Targets, TerrainGBuffer, color, target,
};

#[derive(Resource, Default)]
pub(super) struct TerrainMeshes(HashMap<MainEntity, (AssetId<Mesh>, Vec3, FieldKind)>);

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub(super) enum FieldKind {
    Terrain,
    CrossCard,
    Stone,
    PriorStone,
    Turf,
    LiveBlade,
    LiveCard,
}

#[derive(Resource)]
pub(super) struct LiveGrassGeometry;

impl TerrainMeshes {
    pub(super) fn contains(&self, entity: MainEntity) -> bool {
        self.0.contains_key(&entity)
    }
}

pub(super) fn extract_meshes(
    tiles: Extract<
        Query<
            (
                Entity,
                &Mesh3d,
                &GlobalTransform,
                Has<CrossCardGeometry>,
                Has<TurfGeometry>,
                Has<StoneGeometry>,
            ),
            Or<(
                With<TerrainTile>,
                With<CrossCardGeometry>,
                With<TurfGeometry>,
                With<StoneGeometry>,
            )>,
        >,
    >,
    mut meshes: ResMut<TerrainMeshes>,
    live_grass: Option<Res<LiveGrassGeometry>>,
    vegetation: Extract<
        Query<
            (Entity, &Mesh3d, &GlobalTransform, Has<GrassChunk>),
            Or<(With<GrassChunk>, With<GrassCardChunk>)>,
        >,
    >,
) {
    meshes.0.clear();
    meshes.0.extend(
        tiles
            .iter()
            .map(|(entity, mesh, transform, cross, turf, stone)| {
                let kind = if stone {
                    FieldKind::Stone
                } else if turf {
                    FieldKind::Turf
                } else if cross {
                    FieldKind::CrossCard
                } else {
                    FieldKind::Terrain
                };
                (entity.into(), (mesh.id(), transform.translation(), kind))
            }),
    );
    if live_grass.is_some() {
        meshes
            .0
            .extend(vegetation.iter().map(|(entity, mesh, transform, blade)| {
                let kind = if blade {
                    FieldKind::LiveBlade
                } else {
                    FieldKind::LiveCard
                };
                (entity.into(), (mesh.id(), transform.translation(), kind))
            }));
    }
}

#[derive(Resource)]
pub(super) struct FieldGeometry {
    view: BindGroupLayoutDescriptor,
    prior: BindGroupLayoutDescriptor,
}

pub(super) fn init_geometry(mut commands: Commands) {
    let texture = || texture_2d(TextureSampleType::Float { filterable: false });
    commands.insert_resource(FieldGeometry {
        view: BindGroupLayoutDescriptor::new(
            "field_gbuffer_view",
            &BindGroupLayoutEntries::single(
                ShaderStages::VERTEX_FRAGMENT,
                uniform_buffer::<ViewUniform>(true),
            ),
        ),
        prior: BindGroupLayoutDescriptor::new(
            "terrain_previous_object_material",
            &BindGroupLayoutEntries::sequential(
                ShaderStages::FRAGMENT,
                (texture(), texture(), texture()),
            ),
        ),
    });
}

impl SpecializedMeshPipeline for FieldGeometry {
    type Key = (BindGroupLayoutDescriptor, FieldKind, bool);

    fn specialize(
        &self,
        (material, kind, overlap): Self::Key,
        layout: &MeshVertexBufferLayoutRef,
    ) -> Result<RenderPipelineDescriptor, SpecializedMeshPipelineError> {
        let mut attributes = vec![
            Mesh::ATTRIBUTE_POSITION.at_shader_location(0),
            Mesh::ATTRIBUTE_NORMAL.at_shader_location(1),
            Mesh::ATTRIBUTE_COLOR.at_shader_location(2),
        ];
        let (shader, mode, cull) = match kind {
            FieldKind::Terrain => (
                &terrain_material::SHADER,
                "BOTW_TERRAIN_GBUFFER",
                Some(Face::Back),
            ),
            FieldKind::CrossCard => {
                attributes.push(Mesh::ATTRIBUTE_UV_0.at_shader_location(4));
                (&CROSS_CARD_SHADER, "BOTW_CROSS_GBUFFER", None)
            }
            FieldKind::Turf => {
                attributes.push(Mesh::ATTRIBUTE_UV_0.at_shader_location(4));
                (&turf::SHADER, "BOTW_TURF_GBUFFER", None)
            }
            FieldKind::Stone | FieldKind::PriorStone => {
                attributes.push(Mesh::ATTRIBUTE_UV_0.at_shader_location(4));
                attributes.push(Mesh::ATTRIBUTE_TANGENT.at_shader_location(5));
                let mode = if kind == FieldKind::PriorStone {
                    "BOTW_STONE_PRIOR"
                } else {
                    "BOTW_STONE_GBUFFER"
                };
                (&stone::SHADER, mode, Some(Face::Back))
            }
            FieldKind::LiveBlade | FieldKind::LiveCard => {
                attributes[2] = Mesh::ATTRIBUTE_UV_0.at_shader_location(2);
                attributes.push(Mesh::ATTRIBUTE_UV_1.at_shader_location(3));
                attributes.push(Mesh::ATTRIBUTE_COLOR.at_shader_location(5));
                let shader = if kind == FieldKind::LiveBlade {
                    attributes.push(Mesh::ATTRIBUTE_TANGENT.at_shader_location(4));
                    &grass::SHADER
                } else {
                    &CARD_SHADER
                };
                (shader, "FIELD_GEOMETRY", None)
            }
        };
        let mesh = layout.0.get_layout(&attributes)?;
        let live = matches!(kind, FieldKind::LiveBlade | FieldKind::LiveCard);
        let instance = VertexBufferLayout {
            array_stride: size_of::<[f32; 3]>() as u64,
            step_mode: VertexStepMode::Instance,
            attributes: vec![VertexAttribute {
                format: VertexFormat::Float32x3,
                offset: 0,
                shader_location: if live { 7 } else { 3 },
            }],
        };
        let mut defs = vec![
            mode.into(),
            "VERTEX_COLORS".into(),
            ShaderDefVal::UInt("MATERIAL_BIND_GROUP".into(), 1),
            ShaderDefVal::UInt("BOTW_FIELD_CLASS".into(), u32::from(FIELD_CLASS)),
        ];
        let mut bindings = vec![self.view.clone(), material];
        if overlap {
            defs.push("BOTW_TERRAIN_OBJECT_OVERLAP".into());
            bindings.push(self.prior.clone());
        }
        let (fragment, targets) = if kind == FieldKind::PriorStone {
            (
                "prior_fragment",
                vec![
                    target(ALBEDO_FORMAT),
                    target(NORMAL_FORMAT),
                    target(TextureFormat::R32Float),
                ],
            )
        } else {
            (
                "gbuffer_fragment",
                vec![
                    target(CLASS_FORMAT),
                    target(ALBEDO_FORMAT),
                    None,
                    target(NORMAL_FORMAT),
                ],
            )
        };
        Ok(RenderPipelineDescriptor {
            label: Some(
                match kind {
                    FieldKind::Turf => "field_gbuffer_turf",
                    FieldKind::Stone => "field_gbuffer_stone",
                    FieldKind::PriorStone => "field_prior_stone",
                    FieldKind::LiveBlade => "field_gbuffer_grass_blade",
                    FieldKind::LiveCard => "field_gbuffer_grass_card",
                    _ => "field_gbuffer_geometry",
                }
                .into(),
            ),
            layout: bindings,
            vertex: VertexState {
                shader: shader.clone(),
                entry_point: Some("gbuffer_vertex".into()),
                shader_defs: defs.clone(),
                buffers: vec![mesh, instance],
                ..default()
            },
            fragment: Some(FragmentState {
                shader: shader.clone(),
                entry_point: Some(fragment.into()),
                shader_defs: defs,
                targets,
                ..default()
            }),
            primitive: PrimitiveState {
                cull_mode: cull,
                ..default()
            },
            depth_stencil: Some(DepthStencilState {
                format: CORE_3D_DEPTH_FORMAT,
                depth_write_enabled: Some(kind != FieldKind::Terrain),
                depth_compare: Some(CompareFunction::GreaterEqual),
                stencil: default(),
                bias: default(),
            }),
            ..default()
        })
    }
}

#[derive(SystemParam)]
pub(super) struct SceneGeometry<'w> {
    terrain: Res<'w, TerrainMeshes>,
    meshes: Res<'w, RenderAssets<RenderMesh>>,
    instances: Res<'w, RenderMaterialInstances>,
    materials: Res<'w, ErasedRenderAssets<PreparedMaterial>>,
    material_groups: Res<'w, MaterialBindGroupAllocators>,
    allocator: Res<'w, MeshAllocator>,
}

struct TileDraw<'a> {
    kind: FieldKind,
    pipeline: &'a RenderPipeline,
    prior_pipeline: Option<&'a RenderPipeline>,
    material: &'a BindGroup,
    vertices: MeshBufferSlice<'a>,
    indices: Option<(MeshBufferSlice<'a>, IndexFormat, u32)>,
    vertex_count: u32,
    instance: u32,
}

impl<'a> TileDraw<'a> {
    fn draw_mesh(&self, pass: &mut TrackedRenderPass<'a>) {
        pass.set_vertex_buffer(0, self.vertices.buffer.slice(..));
        let instance = self.instance..self.instance + 1;
        if let Some((indices, index_format, count)) = &self.indices {
            pass.set_index_buffer(indices.buffer.slice(..), *index_format);
            pass.draw_indexed(
                indices.range.start..indices.range.start + *count,
                self.vertices.range.start as i32,
                instance,
            );
        } else {
            pass.draw(
                self.vertices.range.start..self.vertices.range.start + self.vertex_count,
                instance,
            );
        }
    }
}

fn draw_stone_prior<'a>(
    render: &mut RenderContext,
    targets: &mut PriorTargets,
    draws: &[TileDraw<'a>],
    bindings: &'a BindGroup,
    view_offset: u32,
    offsets: &'a Buffer,
) {
    let has_stone = draws.iter().any(|draw| draw.prior_pipeline.is_some());
    if targets.ready && !has_stone {
        return;
    }
    let attachment = |view| {
        let mut attachment = color(view);
        if targets.ready {
            attachment.as_mut().unwrap().ops.load = LoadOp::Load;
        }
        attachment
    };
    let mut pass = render.begin_tracked_render_pass(RenderPassDescriptor {
        label: Some("prior DrawStone"),
        color_attachments: &[
            attachment(&targets.albedo.default_view),
            attachment(&targets.normal.default_view),
            attachment(&targets.eye_depth.default_view),
        ],
        depth_stencil_attachment: Some(RenderPassDepthStencilAttachment {
            view: &targets.depth.default_view,
            depth_ops: Some(Operations {
                load: if targets.ready {
                    LoadOp::Load
                } else {
                    LoadOp::Clear(0.0)
                },
                store: StoreOp::Store,
            }),
            stencil_ops: None,
        }),
        ..default()
    });
    for draw in draws {
        if let Some(program) = draw.prior_pipeline {
            pass.set_render_pipeline(program);
            pass.set_bind_group(0, bindings, &[view_offset]);
            pass.set_bind_group(1, draw.material, &[]);
            pass.set_vertex_buffer(1, offsets.slice(..));
            draw.draw_mesh(&mut pass);
        }
    }
    drop(pass);
    targets.ready = true;
}

pub(super) struct Batch {
    offsets: RawBufferVec<[f32; 3]>,
    pipelines: SpecializedMeshPipelines<FieldGeometry>,
    reported_geometry: bool,
}

impl Default for Batch {
    fn default() -> Self {
        Self {
            offsets: RawBufferVec::new(BufferUsages::VERTEX),
            pipelines: default(),
            reported_geometry: false,
        }
    }
}

pub(super) fn draw_geometry(
    view: ViewQuery<
        (
            &mut Targets,
            &ViewDepthTexture,
            &ViewPrepassTextures,
            &ViewUniformOffset,
            &RenderVisibleEntities,
            Option<&mut PriorTargets>,
        ),
        With<TerrainGBuffer>,
    >,
    views: Res<ViewUniforms>,
    field: Res<FieldGeometry>,
    geometry: SceneGeometry,
    cache: Res<PipelineCache>,
    device: Res<RenderDevice>,
    queue: Res<RenderQueue>,
    mut render: RenderContext,
    mut batch: Local<Batch>,
    live_grass: Option<Res<LiveGrassGeometry>>,
) {
    let (mut out, depth, prepass, offset, visible, mut prior) = view.into_inner();
    let batch = &mut *batch;
    out.geometry_ready = false;
    let (Some(view_binding), Some(visible)) = (views.uniforms.binding(), visible.get::<Mesh3d>())
    else {
        return;
    };
    let include_stone = prior.as_ref().is_some_and(|targets| targets.include_stone);
    let use_prior = include_stone || prior.as_ref().is_some_and(|targets| targets.ready);
    batch.offsets.clear();
    let mut draws = Vec::new();
    // A GPU-culled tile is outside the list this pass can draw.
    let mut visible_tiles = visible
        .entities_gpu_culling
        .keys()
        .filter(|&&entity| geometry.terrain.contains(entity))
        .count();
    for &(_, entity) in &visible.entities_cpu_culling {
        let Some(&(mesh_id, translation, kind)) = geometry.terrain.0.get(&entity) else {
            continue;
        };
        visible_tiles += 1;
        let (Some(mesh), Some(vertices), Some(instance)) = (
            geometry.meshes.get(mesh_id),
            geometry.allocator.mesh_vertex_slice(&mesh_id),
            geometry.instances.instances.get(&entity),
        ) else {
            continue;
        };
        let Some(material) = geometry.materials.get(instance.asset_id) else {
            continue;
        };
        let (Some(layout), Some(material_group)) = (
            &material.properties.material_layout,
            geometry
                .material_groups
                .get(&instance.asset_id.type_id())
                .and_then(|allocator| allocator.get(material.binding.group))
                .and_then(|allocation| allocation.bind_group()),
        ) else {
            continue;
        };
        let Ok(pipeline) = batch.pipelines.specialize(
            &cache,
            &field,
            (
                layout.clone(),
                kind,
                use_prior && kind == FieldKind::Terrain,
            ),
            &mesh.layout,
        ) else {
            continue;
        };
        let Some(pipeline) = cache.get_render_pipeline(pipeline) else {
            continue;
        };
        let prior_pipeline = if include_stone && kind == FieldKind::Stone {
            let Ok(id) = batch.pipelines.specialize(
                &cache,
                &field,
                (layout.clone(), FieldKind::PriorStone, false),
                &mesh.layout,
            ) else {
                continue;
            };
            let Some(program) = cache.get_render_pipeline(id) else {
                continue;
            };
            Some(program)
        } else {
            None
        };
        let indices = match mesh.buffer_info {
            RenderMeshBufferInfo::Indexed {
                index_format,
                count,
            } => {
                let Some(indices) = geometry.allocator.mesh_index_slice(&mesh_id) else {
                    continue;
                };
                Some((indices, index_format, count))
            }
            RenderMeshBufferInfo::NonIndexed => None,
        };
        draws.push(TileDraw {
            kind,
            pipeline,
            prior_pipeline,
            material: material_group,
            vertices,
            indices,
            vertex_count: mesh.vertex_count,
            instance: batch.offsets.push(translation.to_array()) as u32,
        });
    }

    let bindings = device.create_bind_group(
        "field_gbuffer_view",
        &cache.get_bind_group_layout(&field.view),
        &BindGroupEntries::single(view_binding),
    );
    batch.offsets.write_buffer(&device, &queue);
    let Some(offsets) = batch.offsets.buffer() else {
        return;
    };
    if let Some(targets) = prior.as_mut().filter(|targets| targets.include_stone) {
        draw_stone_prior(
            &mut render,
            targets,
            &draws,
            &bindings,
            offset.offset,
            offsets,
        );
    }
    let prior_material = prior.filter(|targets| targets.ready).map(|targets| {
        device.create_bind_group(
            "terrain_previous_object_material",
            &cache.get_bind_group_layout(&field.prior),
            &BindGroupEntries::sequential((
                &targets.albedo.default_view,
                &targets.normal.default_view,
                &targets.eye_depth.default_view,
            )),
        )
    });
    let geometry_ready = !draws.is_empty() && draws.len() == visible_tiles;
    if live_grass.is_some() && !geometry_ready {
        // Leave opaque depth untouched while the forward route owns the scene.
        return;
    }
    if geometry_ready && !batch.reported_geometry {
        let blades = draws
            .iter()
            .filter(|draw| draw.kind == FieldKind::LiveBlade)
            .count();
        let cards = draws
            .iter()
            .filter(|draw| draw.kind == FieldKind::LiveCard)
            .count();
        info!(
            "Field G-buffer geometry draws directly to RT0/1/3 ({} draws, {blades} live blade batches, {cards} live card batches)",
            draws.len(),
        );
        batch.reported_geometry = true;
    }
    let writes_depth = draws.iter().any(|draw| draw.kind != FieldKind::Terrain);
    // Seed the terrain attachments before drawing depth-tested vegetation.
    if writes_depth {
        draws.sort_by_key(|draw| draw.kind != FieldKind::Terrain);
    }
    let mut pass = render.begin_tracked_render_pass(RenderPassDescriptor {
        label: Some("field gbuffer geometry"),
        color_attachments: &[
            color(&out.class.default_view),
            color(&out.albedo.default_view),
            None,
            color(&out.normal.default_view),
        ],
        depth_stencil_attachment: Some(RenderPassDepthStencilAttachment {
            view: depth.view(),
            depth_ops: writes_depth.then_some(Operations {
                load: LoadOp::Load,
                store: StoreOp::Store,
            }),
            stencil_ops: None,
        }),
        ..default()
    });
    pass.set_vertex_buffer(1, offsets.slice(..));
    for draw in draws {
        pass.set_render_pipeline(draw.pipeline);
        pass.set_bind_group(0, &bindings, &[offset.offset]);
        pass.set_bind_group(1, draw.material, &[]);
        if draw.kind == FieldKind::Terrain
            && let Some(material) = &prior_material
        {
            pass.set_bind_group(2, material, &[]);
        }
        draw.draw_mesh(&mut pass);
    }
    drop(pass);
    if writes_depth && let Some(sampled) = &prepass.depth {
        // Bevy copied depth before the field pass. Publish the updated depth
        // for Expand and subsequent shaders that read the prepass texture.
        render.command_encoder().copy_texture_to_texture(
            depth.texture.as_image_copy(),
            sampled.texture.texture.as_image_copy(),
            prepass.size,
        );
    }
    out.geometry_ready = geometry_ready;
}
