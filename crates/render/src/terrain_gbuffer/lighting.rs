//! Half-resolution field visibility and lighting, then full-resolution HDR composition.
use std::collections::HashMap;

use bevy::asset::{load_internal_asset, uuid_handle};
use bevy::camera::CameraUpdateSystems;
use bevy::core_pipeline::core_3d::{AlphaMask3d, Opaque3d, main_opaque_pass_3d};
use bevy::core_pipeline::prepass::ViewPrepassTextures;
use bevy::core_pipeline::schedule::{Core3d, Core3dSystems};
use bevy::ecs::system::{SystemParamItem, lifetimeless::SRes};
use bevy::pbr::deferred::DeferredLightingLayout;
use bevy::pbr::{DrawMaterial, MeshPipelineKey, MeshViewBindGroup, ViewKeyCache};
use bevy::prelude::*;
use bevy::render::extract_resource::{ExtractResource, ExtractResourcePlugin};
use bevy::render::render_asset::RenderAssets;
use bevy::render::render_phase::{
    DrawFunctions, PhaseItem, RenderCommand, RenderCommandResult, RenderCommandState,
    TrackedRenderPass,
};
use bevy::render::render_resource::binding_types::{sampler, texture_2d, texture_cube, uniform_buffer};
use bevy::render::render_resource::*;
use bevy::render::renderer::{RenderContext, RenderDevice, RenderQueue, ViewQuery};
use bevy::render::texture::{CachedTexture, GpuImage};
use bevy::render::view::{ExtractedView, ViewTarget};
use bevy::render::{RenderApp, RenderStartup};

use crate::clouds::{CloudParams, CloudShadows};
use crate::deferred_light::{CubeMean, SolarIrradiation, SsaoNoise};
use crate::look::LookTexture;
use crate::local_light_fixture::{LocalLightFixtures, LocalLightParams};
use crate::object_material::{ObjectMaterial, foliage_expand_enabled};

use super::{
    CHARACTER_CLASS, CLASS_DEPTH, FIELD_CLASS, FIELD_OBJECT_CLASS, LEAF_CLASS, Stages, Targets,
    TerrainGBuffer, class_group, classify, color, target,
};
use super::ambient::{LightAnalysis, LightAnalyzerPipelines, LightAnalyzerPlugin, allocate_reduction};
use super::geometry::{TerrainMeshes, draw_geometry};

const SHADER: Handle<Shader> = uuid_handle!("e9b6a2f4-b244-46a5-bf90-36303dcd704a");
const EXPAND: TextureFormat = TextureFormat::Rgba8Unorm;
const SHADOW: TextureFormat = TextureFormat::Rgba8Unorm;
const INDIRECT: TextureFormat = TextureFormat::Rg11b10Ufloat;
const FIELD_GUIDES: TextureFormat = TextureFormat::Rg32Float;

const LOCAL_LIGHT_FORMAT: TextureFormat = TextureFormat::Rgba16Float;

pub(super) struct TerrainLightingPlugin {
    pub(super) local_light_test: bool,
}

impl Plugin for TerrainLightingPlugin {
    fn build(&self, app: &mut App) {
        load_internal_asset!(app, SHADER, "lighting.wgsl", Shader::from_wgsl);
        app.add_plugins(LightAnalyzerPlugin);
        if super::late_ao::enabled() {
            app.add_plugins(super::late_ao::LateAoPlugin);
        }
        app.add_plugins((
            ExtractResourcePlugin::<CloudShadows>::default(),
            ExtractResourcePlugin::<SsaoNoise>::default(),
            ExtractResourcePlugin::<FieldPreshading>::default(),
        ));
        let local_light_fixture = app.world().contains_resource::<LocalLightFixtures>();
        if local_light_fixture {
            app.add_plugins(ExtractResourcePlugin::<LocalLightFixtures>::default());
        }
        app.insert_resource(FieldPreshading {
            local_light_test: self.local_light_test,
            local_light_fixture,
            local_light_object_receivers: std::env::var_os("BOTW_AUTHORED_LIGHT_OBJECT_RECEIVERS")
                .is_some_and(|value| value == "1"),
            ..default()
        })
        .add_systems(PostUpdate, resize_preshading.after(CameraUpdateSystems));
        let Some(render_app) = app.get_sub_app_mut(RenderApp) else {
            return;
        };
        render_app
            .add_systems(RenderStartup, (init_layouts, register_forward_draws))
            .add_systems(
                Core3d,
                (
                    prepare_lighting.after(draw_geometry).before(draw_lighting),
                    // Deformed grass skips the prepass and draws over the lit terrain.
                    draw_lighting.before(main_opaque_pass_3d),
                )
                    .in_set(Core3dSystems::MainPass),
            );
    }
}

/// The main view's field light and its depth/normal guides, also
/// sampled by the forward field materials.
#[derive(Resource, Default, Clone, ExtractResource)]
pub(crate) struct FieldPreshading {
    pub diffuse: Option<Handle<Image>>,
    pub guides: Option<Handle<Image>>,
    pub shadow: Option<Handle<Image>>,
    pub expand: Option<Handle<Image>>,
    pub ambient_audit: Option<Handle<Image>>,
    pub fog_audit: Option<Handle<Image>>,
    pub preshade_diffuse_audit: Option<Handle<Image>>,
    size: UVec2,
    local_light_test: bool,
    local_light_fixture: bool,
    local_light_object_receivers: bool,
    local_light_layer1: Option<Handle<Image>>,
}

impl FieldPreshading {
    fn has_local_light(&self) -> bool {
        self.local_light_test || self.local_light_fixture
    }

    fn diffuse_format(&self) -> TextureFormat {
        if self.has_local_light() {
            LOCAL_LIGHT_FORMAT
        } else {
            INDIRECT
        }
    }
}

fn resize_preshading(
    views: Query<(&Camera, &TerrainGBuffer)>,
    mut shared: ResMut<FieldPreshading>,
    mut images: ResMut<Assets<Image>>,
    mut materials: ResMut<Assets<ObjectMaterial>>,
) {
    let Ok((camera, TerrainGBuffer::Lighting)) = views.single() else {
        return;
    };
    let Some(frame) = camera.physical_target_size() else {
        return;
    };
    let size = (frame / 2).max(UVec2::ONE);
    if shared.size == size {
        return;
    }
    shared.size = size;
    let diffuse_format = shared.diffuse_format();
    let dump = crate::capture::field_audit_enabled();
    let target = |format| {
        let mut image = Image::new_target_texture(size.x, size.y, format, None);
        if dump {
            image.texture_descriptor.usage |= TextureUsages::COPY_SRC;
        }
        image
    };
    shared.diffuse = Some(images.add(target(diffuse_format)));
    shared.local_light_layer1 = shared.has_local_light().then(|| {
        images.add(Image::new_target_texture(size.x, size.y, LOCAL_LIGHT_FORMAT, None))
    });
    shared.guides = Some(images.add(target(FIELD_GUIDES)));
    shared.shadow = Some(images.add(target(SHADOW)));
    shared.ambient_audit = dump.then(|| images.add(target(TextureFormat::Rgba16Float)));
    shared.fog_audit = dump.then(|| images.add(target(INDIRECT)));
    shared.preshade_diffuse_audit = dump.then(|| {
        let mut image = target(diffuse_format);
        image.texture_descriptor.usage |= TextureUsages::COPY_DST;
        images.add(image)
    });
    shared.expand = foliage_expand_enabled().then(|| {
        images.add(Image::new_target_texture(size.x, size.y, EXPAND, None))
    });
    for (_, material) in materials.iter_mut() {
        material.extension.field_diffuse = shared.diffuse.clone();
        material.extension.field_guides = shared.guides.clone();
        material.extension.field_shadow = shared.shadow.clone();
        material.extension.field_expand = shared.expand.clone();
    }
}

fn register_forward_draws(world: &mut World) {
    // Use the normal material draw for other batches and views. Prepass and
    // shadow phases have their own draw functions.
    let draw = RenderCommandState::<Opaque3d, (SkipDeferredTerrain, DrawMaterial)>::new(world);
    world
        .resource::<DrawFunctions<Opaque3d>>()
        .write()
        .add_with::<DrawMaterial, _>(draw);
    // DrawCross cards use AlphaMode::Mask even when the field pass draws them.
    let draw = RenderCommandState::<AlphaMask3d, (SkipDeferredTerrain, DrawMaterial)>::new(world);
    world
        .resource::<DrawFunctions<AlphaMask3d>>()
        .write()
        .add_with::<DrawMaterial, _>(draw);
}

struct SkipDeferredTerrain;

impl<P: PhaseItem> RenderCommand<P> for SkipDeferredTerrain {
    type Param = (SRes<TerrainMeshes>, Local<'static, (bool, bool)>);
    type ViewQuery = Option<&'static Targets>;
    type ItemQuery = ();

    fn render<'w>(
        item: &P,
        targets: Option<&'w Targets>,
        _: Option<()>,
        (terrain, mut reported): SystemParamItem<'w, '_, Self::Param>,
        _: &mut TrackedRenderPass<'w>,
    ) -> RenderCommandResult {
        let Some(targets) = targets.filter(|targets| targets.lighting.is_some()) else {
            return RenderCommandResult::Success;
        };
        if !terrain.contains(item.main_entity()) {
            return RenderCommandResult::Success;
        }
        if targets.lighting_passes.is_some() {
            if !reported.0 {
                debug!("Field forward draw skipped: deferred geometry and lighting ready");
                reported.0 = true;
            }
            return RenderCommandResult::Skip;
        }
        if !reported.1 {
            debug!("Field forward fallback selected: deferred geometry or lighting pending");
            reported.1 = true;
        }
        RenderCommandResult::Success
    }
}

pub(super) struct LightingTargets {
    expand: CachedTexture,
    reduction: Vec<CachedTexture>,
    fog: CachedTexture,
    late_ao: Option<super::late_ao::Targets>,
}

pub(super) fn allocate_targets(
    size: Extent3d,
    mut get: impl FnMut(&'static str, TextureFormat, Extent3d) -> CachedTexture,
) -> LightingTargets {
    LightingTargets {
        expand: get("field_half_expand", EXPAND, size),
        reduction: allocate_reduction(size, &mut get),
        fog: get("field_half_fog", INDIRECT, size),
        late_ao: super::late_ao::enabled().then(|| super::late_ao::allocate(size, &mut get)),
    }
}

#[derive(Resource)]
struct LightingLayouts {
    expand: BindGroupLayoutDescriptor,
    pre: BindGroupLayoutDescriptor,
    local_light_fixture: BindGroupLayoutDescriptor,
    compose: BindGroupLayoutDescriptor,
    compose_local_light: BindGroupLayoutDescriptor,
}

fn init_layouts(mut commands: Commands) {
    let float = || texture_2d(TextureSampleType::Float { filterable: false });
    let base = BindGroupLayoutEntries::sequential(
        ShaderStages::FRAGMENT,
        (
            float(),
            float(),
            float(),
            float(),
            float(),
            texture_2d(TextureSampleType::Float { filterable: true }),
            sampler(SamplerBindingType::Filtering),
            uniform_buffer::<CloudParams>(false),
        ),
    );
    let mut compose = base.to_vec();
    compose.extend(
        BindGroupLayoutEntries::with_indices(
            ShaderStages::FRAGMENT,
            (
                (8, float()),
                (9, float()),
                (10, float()),
                (11, float()),
            ),
        )
        .iter()
        .cloned(),
    );
    let mut pre = base.to_vec();
    pre.extend(
        BindGroupLayoutEntries::with_indices(ShaderStages::FRAGMENT, ((13, float()), (14, float())))
            .iter()
            .cloned(),
    );
    let mut expand = base.to_vec();
    expand.extend(
        BindGroupLayoutEntries::with_indices(
            ShaderStages::FRAGMENT,
            (
                (14, float()),
                (15, texture_2d(TextureSampleType::Float { filterable: true })),
                (16, sampler(SamplerBindingType::Filtering)),
            ),
        )
        .iter()
        .cloned(),
    );
    let local = BindGroupLayoutEntries::with_indices(
        ShaderStages::FRAGMENT,
        (
            (0, float()),
            (1, float()),
            (14, float()),
            (17, uniform_buffer::<LocalLightParams>(false)),
            (18, texture_cube(TextureSampleType::Float { filterable: true })),
            (19, texture_2d(TextureSampleType::Float { filterable: true })),
            (20, sampler(SamplerBindingType::Filtering)),
        ),
    );
    let compose_layout = BindGroupLayoutDescriptor::new("field_compose", &compose);
    compose.extend(
        BindGroupLayoutEntries::with_indices(ShaderStages::FRAGMENT, ((21, float()),))
            .iter()
            .cloned(),
    );
    commands.insert_resource(LightingLayouts {
        local_light_fixture: BindGroupLayoutDescriptor::new("field_local_light_fixture", &local),
        expand: BindGroupLayoutDescriptor::new("field_expand", &expand),
        pre: BindGroupLayoutDescriptor::new("field_preshading", &pre),
        compose: compose_layout,
        compose_local_light: BindGroupLayoutDescriptor::new("field_compose_local_light", &compose),
    });
}

fn queue_pipelines(
    cache: &PipelineCache,
    pbr: &DeferredLightingLayout,
    layouts: &LightingLayouts,
    key: MeshPipelineKey,
    shared: &FieldPreshading,
) -> LightingPipelineIds {
    // Reuse Bevy's view specialization for the camera, cube, shadows and clustered lights.
    let mut base = pbr.specialize(key);
    let defs = &mut base.fragment.as_mut().unwrap().shader_defs;
    defs.retain(|def| {
        !matches!(def, bevy::shader::ShaderDefVal::Bool(name, _)
        if name == "DEFERRED_PREPASS" || name == "DEFERRED_LIGHTING_PIPELINE")
    });
    let shader_defs = defs.clone();
    let queue = |name: &str, layout: &BindGroupLayoutDescriptor, targets| {
        let mut shader_defs = shader_defs.clone();
        if super::field_upper_left_enabled() {
            shader_defs.push("FIELD_UPPER_LEFT".into());
        }
        if name == "expand"
            && std::env::var_os("BOTW_FIELD_PCF_720").as_deref() == Some("1".as_ref())
        {
            shader_defs.push("FIELD_NATIVE_SHADOW_PCF".into());
        }
        if matches!(name, "preshade" | "compose") {
            for (variable, shader_def, default_on) in [
                ("BOTW_FIELD_ADHOC_CAPTURE_4188", "FIELD_ADHOC_CAPTURE_4188", false),
                ("BOTW_FIELD_HEIGHT_FOG_MIP1", "FIELD_HEIGHT_FOG_MIP1", true),
                ("BOTW_FIELD_BLACK_FAR_AMBIENT", "FIELD_BLACK_FAR_AMBIENT", true),
                ("BOTW_FIELD_NATIVE_HEIGHT_FOG_RANGE", "FIELD_NATIVE_HEIGHT_FOG_RANGE", false),
            ] {
                let enabled = if default_on {
                    std::env::var_os(variable).as_deref() != Some("0".as_ref())
                } else {
                    std::env::var_os(variable).as_deref() == Some("1".as_ref())
                };
                if enabled {
                    shader_defs.push(shader_def.into());
                }
            }
        }
        if name == "compose" && shared.local_light_fixture {
            shader_defs.push(bevy::shader::ShaderDefVal::Bool(
                "FIELD_LOCAL_LIGHT_SECONDARY".to_owned(),
                true,
            ));
        }
        if name == "compose" {
            match std::env::var("BOTW_FIELD_DIRECT_AUDIT").as_deref() {
                Ok("only") => shader_defs.push("FIELD_DIRECT_ONLY".into()),
                Ok("omit") => shader_defs.push("FIELD_OMIT_DIRECT".into()),
                _ => {}
            }
        }
        if shared.ambient_audit.is_some() {
            shader_defs.push("FIELD_AMBIENT_AUDIT".into());
        }
        if name == "expand" && foliage_expand_enabled() {
            shader_defs.push("FIELD_FOLIAGE_EXPAND".into());
        }
        cache.queue_render_pipeline(RenderPipelineDescriptor {
            label: Some(format!("field_{name}").into()),
            layout: vec![
                base.layout[0].clone(),
                base.layout[1].clone(),
                layout.clone(),
            ],
            vertex: VertexState {
                shader: SHADER,
                entry_point: Some("field_vertex".into()),
                ..default()
            },
            fragment: Some(FragmentState {
                shader: SHADER,
                entry_point: Some(name.to_owned().into()),
                shader_defs,
                targets,
                ..default()
            }),
            depth_stencil: Some(DepthStencilState {
                format: CLASS_DEPTH,
                depth_write_enabled: Some(false),
                depth_compare: Some(CompareFunction::Equal),
                stencil: default(),
                bias: default(),
            }),
            ..default()
        })
    };
    let local_light = shared.has_local_light().then(|| {
        let attachment = Some(ColorTargetState {
            format: LOCAL_LIGHT_FORMAT,
            blend: Some(BlendState {
                color: BlendComponent {
                    src_factor: BlendFactor::One,
                    dst_factor: BlendFactor::One,
                    operation: BlendOperation::Add,
                },
                alpha: BlendComponent::REPLACE,
            }),
            write_mask: ColorWrites::RED | ColorWrites::GREEN | ColorWrites::BLUE,
        });
        let (entry, layout) = if shared.local_light_fixture {
            ("local_light_fixture", &layouts.local_light_fixture)
        } else {
            ("local_light_test", &layouts.pre)
        };
        queue(entry, layout, vec![attachment.clone(), attachment])
    });
    let field = [
        queue("expand", &layouts.expand, vec![target(EXPAND)]),
        queue(
            "preshade",
            &layouts.pre,
            vec![
                target(SHADOW),
                target(INDIRECT),
                target(shared.diffuse_format()),
                shared.ambient_audit.as_ref().and_then(|_| target(TextureFormat::Rgba16Float)),
                target(FIELD_GUIDES),
            ],
        ),
        queue(
            "compose",
            if shared.local_light_fixture {
                &layouts.compose_local_light
            } else {
                &layouts.compose
            },
            vec![target(key.target_format())],
        ),
    ];
    (field, local_light)
}

type LightingPipelineIds = ([CachedRenderPipelineId; 3], Option<CachedRenderPipelineId>);

#[derive(Default)]
struct LightingState {
    pipelines: HashMap<MeshPipelineKey, LightingPipelineIds>,
    clouds: UniformBuffer<CloudParams>,
    local_lights: Vec<UniformBuffer<LocalLightParams>>,
}

pub(super) struct LightingPasses {
    half: RenderPipeline,
    full: RenderPipeline,
    expand: RenderPipeline,
    pre: RenderPipeline,
    compose: RenderPipeline,
    classes: BindGroup,
    scene_classes: BindGroup,
    expand_inputs: BindGroup,
    expand_target: TextureView,
    analysis: LightAnalysis,
    late_ao: Option<super::late_ao::Passes>,
    pre_inputs: BindGroup,
    compose_inputs: BindGroup,
    diffuse: TextureView,
    ambient_audit: Option<TextureView>,
    fog: TextureView,
    preshade_diffuse_audit: Option<(Texture, Texture)>,
    local_light: Option<LocalLightPass>,
    guides: TextureView,
    shadow: TextureView,
}

struct LocalLightPass {
    pipeline: RenderPipeline,
    layer1: TextureView,
    lights: Vec<(BindGroup, Option<Rect>)>,
    synthetic: bool,
}

fn prepare_lighting(
    view: ViewQuery<(&ExtractedView, &ViewPrepassTextures, &MeshViewBindGroup, &mut Targets)>,
    stages: Res<Stages>,
    pbr: Res<DeferredLightingLayout>,
    keys: Res<ViewKeyCache>,
    layouts: Res<LightingLayouts>,
    analyzer: Res<LightAnalyzerPipelines>,
    late_ao: Option<Res<super::late_ao::Pipelines>>,
    cache: Res<PipelineCache>,
    device: Res<RenderDevice>,
    queue: Res<RenderQueue>,
    images: Res<RenderAssets<GpuImage>>,
    shared: Res<FieldPreshading>,
    scene: (
        Option<Res<LookTexture>>,
        Option<Res<SsaoNoise>>,
        Option<Res<CubeMean>>,
        Option<Res<CloudShadows>>,
        Option<Res<SolarIrradiation>>,
        Option<Res<LocalLightFixtures>>,
    ),
    mut state: Local<LightingState>,
) {
    let (view, prepass, _, mut out) = view.into_inner();
    if !out.geometry_ready {
        return;
    }
    let (Some(out_lit), Some(&key)) = (&out.lighting, keys.get(&view.retained_view_entity)) else {
        return;
    };
    let Some(scene_normals) = prepass.normal_view() else {
        return;
    };
    let (Some(diffuse), Some(guides), Some(shadow)) = (
        shared.diffuse.as_ref().and_then(|handle| images.get(handle)),
        shared.guides.as_ref().and_then(|handle| images.get(handle)),
        shared.shadow.as_ref().and_then(|handle| images.get(handle)),
    ) else {
        return;
    };
    if diffuse.texture.size() != out.half.texture.size()
        || guides.texture.size() != diffuse.texture.size()
        || shadow.texture.size() != diffuse.texture.size()
    {
        return;
    }
    let expand_target = if let Some(handle) = &shared.expand {
        let Some(image) = images.get(handle) else { return };
        if image.texture.size() != out.half.texture.size() {
            return;
        }
        &image.texture_view
    } else {
        &out_lit.expand.default_view
    };
    let (Some(look), Some(noise), Some(cube), Some(clouds), Some(solar), fixture) = scene else {
        return;
    };
    let (Some(look), Some(noise), Some(cube), Some(cloud_map), Some(solar)) = (
        images.get(&look.0),
        images.get(&noise.0),
        images.get(&cube.0),
        images.get(&clouds.shadow_map),
        images.get(&solar.0),
    ) else {
        return;
    };
    let Some(analysis) = analyzer.prepare(
        &cache,
        &device,
        expand_target,
        &out_lit.reduction,
        &look.texture_view,
        &cube.texture_view,
    ) else {
        return;
    };
    let ([expand, pre, compose], local_light) = *state
        .pipelines
        .entry(key)
        .or_insert_with(|| queue_pipelines(&cache, &pbr, &layouts, key, &shared));
    let [Some(half), Some(expand), Some(pre), Some(full), Some(compose)] =
        [stages.scene_half.pipeline, expand, pre, stages.full.pipeline, compose]
            .map(|id| cache.get_render_pipeline(id))
    else {
        return;
    };
    let local_light = if let Some(id) = local_light {
        let layer1 = shared
            .local_light_layer1
            .as_ref()
            .and_then(|handle| images.get(handle));
        let Some((pipeline, layer1)) = cache.get_render_pipeline(id).zip(layer1) else {
            return;
        };
        if layer1.texture.size() != diffuse.texture.size() {
            return;
        }
        let mut inputs = Vec::new();
        if shared.local_light_fixture {
            let Some(fixtures) = fixture else { return };
            state.local_lights.resize_with(fixtures.0.len(), UniformBuffer::default);
            for (fixture, uniform) in fixtures.0.iter().zip(&mut state.local_lights) {
                if !fixture.ready {
                    return;
                }
                let (Some(ray), Some(sphere)) = (
                    images.get(&fixture.ray_cube),
                    images.get(&fixture.sphere_lut),
                ) else { return };
                uniform.set(fixture.params.clone());
                uniform.write_buffer(&device, &queue);
                inputs.push((device.create_bind_group(
                    "field local-light fixture inputs",
                    &cache.get_bind_group_layout(&layouts.local_light_fixture),
                    &BindGroupEntries::with_indices((
                        (0, &out.albedo.default_view),
                        (1, &out.normal.default_view),
                        (14, scene_normals),
                        (17, uniform.binding().unwrap()),
                        (18, &ray.texture_view),
                        (19, &sphere.texture_view),
                        (20, &sphere.sampler),
                    )),
                ), fixture.scissor));
            }
        }
        Some(LocalLightPass {
            pipeline: pipeline.clone(),
            layer1: layer1.texture_view.clone(),
            lights: inputs,
            synthetic: !shared.local_light_fixture,
        })
    } else {
        None
    };
    state.clouds.set(clouds.params.clone());
    state.clouds.write_buffer(&device, &queue);
    let base = BindGroupEntries::sequential((
        &out.albedo.default_view,
        &out.normal.default_view,
        &look.texture_view,
        &noise.texture_view,
        &cube.texture_view,
        &cloud_map.texture_view,
        &cloud_map.sampler,
        state.clouds.binding().unwrap(),
    ));
    let mut expand_inputs = base.to_vec();
    expand_inputs.extend(
        BindGroupEntries::with_indices((
            (14, scene_normals),
            (15, &solar.texture_view),
            (16, &solar.sampler),
        ))
        .iter()
        .cloned(),
    );
    let expand_inputs = device.create_bind_group(
        "field_expand_inputs",
        &cache.get_bind_group_layout(&layouts.expand),
        &expand_inputs,
    );
    let mut pre_inputs = base.to_vec();
    pre_inputs.extend(
        BindGroupEntries::with_indices(((13, expand_target), (14, scene_normals)))
            .iter()
            .cloned(),
    );
    let pre_inputs = device.create_bind_group(
        "field_preshade_inputs",
        &cache.get_bind_group_layout(&layouts.pre),
        &pre_inputs,
    );
    let fog = match &shared.fog_audit {
        Some(handle) => {
            let Some(image) = images.get(handle) else { return };
            if image.texture.size() != out_lit.fog.texture.size() {
                return;
            }
            &image.texture_view
        }
        None => &out_lit.fog.default_view,
    };
    let preshade_diffuse_audit = match &shared.preshade_diffuse_audit {
        Some(handle) => {
            let Some(image) = images.get(handle) else { return };
            if image.texture.size() != diffuse.texture.size() {
                return;
            }
            Some((diffuse.texture.clone(), image.texture.clone()))
        }
        None => None,
    };
    let mut compose_inputs = base.to_vec();
    compose_inputs.extend(
        BindGroupEntries::with_indices((
            (8, &shadow.texture_view),
            (9, fog),
            (10, &diffuse.texture_view),
            (11, &guides.texture_view),
        ))
        .iter()
        .cloned(),
    );
    let compose_layout = if shared.local_light_fixture {
        let Some(LocalLightPass { layer1, .. }) = &local_light else {
            return;
        };
        compose_inputs.extend(BindGroupEntries::with_indices(((21, layer1),)).iter().cloned());
        &layouts.compose_local_light
    } else {
        &layouts.compose
    };
    let compose_inputs = device.create_bind_group(
        "field_compose_inputs",
        &cache.get_bind_group_layout(compose_layout),
        &compose_inputs,
    );

    let classes = class_group(&cache, &device, &stages, &out);
    let scene_classes = device.create_bind_group(
        "field_scene_class",
        &cache.get_bind_group_layout(stages.scene_half.layout.as_ref().unwrap()),
        &BindGroupEntries::with_indices(((2, &out.class.default_view), (7, scene_normals))),
    );
    let ambient_audit = match &shared.ambient_audit {
        Some(handle) => {
            let Some(image) = images.get(handle) else { return };
            Some(image.texture_view.clone())
        }
        None => None,
    };
    out.lighting_passes = Some(LightingPasses {
        half: half.clone(),
        full: full.clone(),
        expand: expand.clone(),
        pre: pre.clone(),
        compose: compose.clone(),
        classes,
        scene_classes,
        expand_inputs,
        expand_target: expand_target.clone(),
        analysis,
        late_ao: late_ao.zip(out_lit.late_ao.as_ref()).and_then(|(pipeline, targets)| {
            pipeline.prepare(&cache, &device, expand_target, targets)
        }),
        pre_inputs,
        compose_inputs,
        diffuse: diffuse.texture_view.clone(),
        ambient_audit,
        fog: fog.clone(),
        preshade_diffuse_audit,
        local_light,
        guides: guides.texture_view.clone(),
        shadow: shadow.texture_view.clone(),
    });
}

fn draw_lighting(
    view: ViewQuery<(&ViewTarget, &MeshViewBindGroup, &Targets)>,
    mut render: RenderContext,
    mut logged: Local<bool>,
    shared: Res<FieldPreshading>,
    images: Res<RenderAssets<GpuImage>>,
) {
    let (view_target, bindings, out) = view.into_inner();
    let (Some(out_lit), Some(passes)) = (&out.lighting, &out.lighting_passes) else {
        // Forward materials must never reconstruct from a previous frame.
        if out.lighting.is_some()
            && let Some(guides) = shared.guides.as_ref().and_then(|handle| images.get(handle))
        {
            render.begin_tracked_render_pass(RenderPassDescriptor {
                label: Some("clear field pre-shading guides"),
                color_attachments: &[color(&guides.texture_view)],
                ..default()
            });
        }
        if out.lighting.is_some()
            && let Some(expand) = shared.expand.as_ref().and_then(|handle| images.get(handle))
        {
            render.begin_tracked_render_pass(RenderPassDescriptor {
                label: Some("clear field Expand"),
                color_attachments: &[color(&expand.texture_view)],
                ..default()
            });
        }
        return;
    };
    let LightingPasses {
        half,
        full,
        expand,
        pre,
        compose,
        classes,
        scene_classes,
        expand_inputs,
        expand_target,
        analysis,
        late_ao,
        pre_inputs,
        compose_inputs,
        diffuse,
        ambient_audit,
        fog,
        preshade_diffuse_audit,
        local_light,
        guides,
        shadow,
    } = passes;
    classify(&mut render, "field scene class half", half, scene_classes, &out.half);
    draw(
        &mut render,
        "field half shadow and SSAO (Expand)",
        expand,
        bindings,
        expand_inputs,
        &out.half,
        &[0, FIELD_CLASS, FIELD_OBJECT_CLASS, LEAF_CLASS, CHARACTER_CLASS],
        &[color(expand_target)],
    );
    analysis.draw(&mut render, &out_lit.reduction);
    if let (Some(passes), Some(targets)) = (late_ao, &out_lit.late_ao) {
        passes.draw(&mut render, targets, expand_target);
    }
    draw(
        &mut render,
        "field half pre-shading",
        pre,
        bindings,
        pre_inputs,
        &out.half,
        &[FIELD_CLASS, FIELD_OBJECT_CLASS],
        &[
            color(shadow),
            color(fog),
            color(diffuse),
            ambient_audit.as_ref().and_then(color),
            color(guides),
        ],
    );
    if let Some((source, snapshot)) = preshade_diffuse_audit {
        render.command_encoder().copy_texture_to_texture(
            source.as_image_copy(),
            snapshot.as_image_copy(),
            source.size(),
        );
    }
    if let Some(LocalLightPass { pipeline, layer1, lights, synthetic }) = local_light {
        let mut layer0 = color(diffuse).unwrap();
        layer0.ops.load = LoadOp::Load;
        let mut layer1 = color(layer1).unwrap();
        if *synthetic {
            draw(
                &mut render, "field half local-light test (two additive layers)",
                pipeline, bindings, pre_inputs, &out.half,
                &[FIELD_CLASS, FIELD_OBJECT_CLASS], &[Some(layer0), Some(layer1)],
            );
        } else if lights.is_empty() {
            let _pass = render.begin_tracked_render_pass(RenderPassDescriptor {
                label: Some("clear unused local-light layer"),
                color_attachments: &[Some(layer1)],
                ..default()
            });
        } else if lights[0].1.is_some() {
            draw_authored_local_lights(
                &mut render, pipeline, bindings, &out.half, lights, &[Some(layer0), Some(layer1)],
                shared.local_light_object_receivers,
            );
        } else {
            for (inputs, _) in lights {
                draw(
                    &mut render, "field half local-light fixture (two lobes)",
                    pipeline, bindings, inputs, &out.half,
                    &[FIELD_CLASS], &[Some(layer0.clone()), Some(layer1.clone())],
                );
                layer1.ops.load = LoadOp::Load;
            }
        }
    }
    classify(&mut render, "terrain class full", full, classes, &out.full);
    draw(
        &mut render,
        "field HDR composition",
        compose,
        bindings,
        compose_inputs,
        &out.full,
        &[FIELD_CLASS],
        &[Some(view_target.get_unsampled_color_attachment())],
    );
    if !*logged {
        info!("Terrain deferred chain active: Expand, LightAnalyzer, pre-shading, HDR composition");
        *logged = true;
    }
}

fn draw_authored_local_lights(
    render: &mut RenderContext,
    pipeline: &RenderPipeline,
    view: &MeshViewBindGroup,
    classification: &CachedTexture,
    lights: &[(BindGroup, Option<Rect>)],
    colors: &[Option<RenderPassColorAttachment>],
    object_receivers: bool,
) {
    let mut pass = render.begin_tracked_render_pass(RenderPassDescriptor {
        label: Some("field half authored sphere lights (two lobes)"),
        color_attachments: colors,
        depth_stencil_attachment: Some(RenderPassDepthStencilAttachment {
            view: &classification.default_view,
            depth_ops: None,
            stencil_ops: None,
        }),
        ..default()
    });
    pass.set_render_pipeline(pipeline);
    pass.set_bind_group(0, &view.main, &view.main_offsets);
    pass.set_bind_group(1, &view.binding_array, &[]);
    let size = classification.texture.size();
    let extent = Vec2::new(size.width as f32, size.height as f32);
    let first_class = u32::from(FIELD_CLASS);
    let last_class = u32::from(if object_receivers { FIELD_OBJECT_CLASS } else { FIELD_CLASS });
    for (inputs, scissor) in lights {
        let rect = scissor.expect("authored local-light screen bounds");
        let min = (rect.min * extent).floor().as_uvec2();
        let max = (rect.max * extent).ceil().as_uvec2();
        let size = max - min;
        pass.set_scissor_rect(min.x, min.y, size.x, size.y);
        pass.set_bind_group(2, inputs, &[]);
        pass.draw(0..3, first_class..last_class + 1);
    }
}

fn draw(
    render: &mut RenderContext,
    label: &str,
    pipeline: &RenderPipeline,
    view: &MeshViewBindGroup,
    inputs: &BindGroup,
    classification: &CachedTexture,
    classes: &[u8],
    colors: &[Option<RenderPassColorAttachment>],
) {
    let mut pass = render.begin_tracked_render_pass(RenderPassDescriptor {
        label: Some(label),
        color_attachments: colors,
        depth_stencil_attachment: Some(RenderPassDepthStencilAttachment {
            view: &classification.default_view,
            depth_ops: None,
            stencil_ops: None,
        }),
        ..default()
    });
    pass.set_render_pipeline(pipeline);
    pass.set_bind_group(0, &view.main, &view.main_offsets);
    pass.set_bind_group(1, &view.binding_array, &[]);
    pass.set_bind_group(2, inputs, &[]);
    for &class in classes {
        let class = u32::from(class);
        pass.draw(0..3, class..class + 1);
    }
}
