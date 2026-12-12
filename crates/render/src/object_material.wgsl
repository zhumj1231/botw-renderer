// The map's objects: lit by the game's deferred shading of the field
// (`botw::deferred_light`: `field_hybrid`, leaves `field_leaf`) with
// their gloss, ambient occlusion and the leaves' light from behind,
// darkened where a cloud's shadow falls, dissolved into the billboard where
// a tree hands over to it (the visibility range's crossfade, with the
// game's mask instead of Bevy's ordered dither, in the depth prepass too).

#import bevy_pbr::{
    mesh_functions,
    mesh_bindings::mesh,
    mesh_view_bindings::view,
    pbr_bindings,
}
#import bevy_render::bindless::{bindless_samplers_filtering, bindless_textures_2d}
#import botw::clouds::CloudParams
#import botw::hand_off::model_hidden

#ifdef BINDLESS
#import bevy_pbr::pbr_bindings::material_indices
#endif

#ifdef PREPASS_PIPELINE
#import bevy_pbr::{
    prepass_io::VertexOutput,
    pbr_prepass_functions::prepass_alpha_discard,
}
#ifdef OBJECT_WIND_VERTEX
#import bevy_pbr::prepass_io::Vertex
#endif
#ifdef PREPASS_FRAGMENT
#import bevy_pbr::prepass_io::FragmentOutput
#ifdef NORMAL_PREPASS
#import bevy_pbr::pbr_fragment::pbr_input_from_standard_material
#import botw::normal_map::{mapped_normal, pack_expand_receiver}
#endif
#ifdef MOTION_VECTOR_PREPASS
#import bevy_pbr::prepass_bindings
#endif
#endif
#else
#import bevy_pbr::{
    forward_io::{VertexOutput, FragmentOutput},
    pbr_fragment::pbr_input_from_standard_material,
    pbr_functions::{alpha_discard, main_pass_post_lighting_processing},
    pbr_types::{PbrInput, STANDARD_MATERIAL_FLAGS_ALPHA_MODE_RESERVED_BITS, STANDARD_MATERIAL_FLAGS_ALPHA_MODE_MASK},
    mesh_view_bindings::globals,
    view_transformations::{position_world_to_view, frag_coord_to_uv},
}
#import botw::clouds::cloud_shadow
#import botw::look::{read_look_at, apply_haze, sky_cover, field_wetness_at}
#ifdef FIELD_OBJECT_HEIGHT_FOG_MIP1
#import botw::look::authored_height_fog_look
#endif
#import botw::deferred_light::{
    FieldSurface, Frame, field_lighting_from_prepass, field_color_with_lighting, field_ssao,
    game_frame, main_light, main_light_source, field_ambient_at, sky_visibility,
}
#ifdef FIELD_OBJECT_FORWARD_PROBE
#import botw::deferred_light::field_color_lighting_component
#endif
#import botw::normal_map::mapped_normal
#ifdef OBJECT_WIND_VERTEX
#import bevy_pbr::forward_io::Vertex
#endif
#endif

#ifdef OBJECT_WIND_VERTEX
#import bevy_pbr::view_transformations::position_world_to_clip
#endif

#import bevy_pbr::pbr_functions::calculate_tbn_mikktspace

// Light left deep inside a crown, next to its centre: the game's crowns are
// dark inside and bright on their rims (a fit, standing for the vertex
// shader's factor on the leaves' albedo, `Sem6.x`, not read).
// SI-LGT-18: VS field_leaf has no crown-core albedo darkening (1.0 matches native).
const CROWN_CORE_LIGHT: f32 = 1.0;

struct ObjectParams {
    clouds: CloudParams,
    // Foliage: x 1 for leaves, y the share of the normal map kept, z how far
    // the normals bend out from the crown's centre, w how far the light wraps
    // around them.
    leaf: vec4<f32>,
    // The crown's centre in model space (xyz) and radius (w, m).
    crown: vec4<f32>,
    // x: separate gloss map, y: default gloss, z: MaterialCmb normal and gloss.
    gloss: vec4<f32>,
    // The leaves' sheen: its fade per metre and offset, exponent, strength.
    sheen: vec4<f32>,
    dual_uv_x: vec4<f32>,
    dual_uv_y: vec4<f32>,
    wind_intensity: f32,
    terrain_albedo_blend: u32,
    terrain_normal_blend: u32,
}

#ifdef BINDLESS
// Per material slot: where its parameters, textures and sampler are.
struct ObjectIndices {
    params: u32,
    shadow_map: u32,
    shadow_sampler: u32,
    mask: u32,
    look: u32,
    ssao_noise: u32,
    gloss_map: u32,
    translucency_map: u32,
    cube_mean: u32,
    field_diffuse: u32,
    field_guides: u32,
    field_shadow: u32,
}
@group(#{MATERIAL_BIND_GROUP}) @binding(109) var<storage> object_indices: array<ObjectIndices>;
@group(#{MATERIAL_BIND_GROUP}) @binding(110) var<storage> object_params: array<ObjectParams>;
#else
@group(#{MATERIAL_BIND_GROUP}) @binding(100) var<uniform> params: ObjectParams;
@group(#{MATERIAL_BIND_GROUP}) @binding(101) var cloud_shadow_map: texture_2d<f32>;
@group(#{MATERIAL_BIND_GROUP}) @binding(102) var cloud_shadow_sampler: sampler;
@group(#{MATERIAL_BIND_GROUP}) @binding(103) var dither_mask: texture_2d<f32>;
@group(#{MATERIAL_BIND_GROUP}) @binding(104) var look_texture: texture_2d<f32>;
@group(#{MATERIAL_BIND_GROUP}) @binding(105) var ssao_noise: texture_2d<f32>;
@group(#{MATERIAL_BIND_GROUP}) @binding(106) var gloss_map: texture_2d<f32>;
@group(#{MATERIAL_BIND_GROUP}) @binding(107) var translucency_map: texture_2d<f32>;
// The environment's mean brightness, once a frame (deferred_light.rs).
@group(#{MATERIAL_BIND_GROUP}) @binding(108) var cube_means: texture_2d<f32>;
@group(#{MATERIAL_BIND_GROUP}) @binding(111) var field_diffuse: texture_2d<f32>;
@group(#{MATERIAL_BIND_GROUP}) @binding(112) var field_guides: texture_2d<f32>;
@group(#{MATERIAL_BIND_GROUP}) @binding(113) var field_shadow: texture_2d<f32>;
@group(#{MATERIAL_BIND_GROUP}) @binding(114) var wind_swell: texture_2d<f32>;
@group(#{MATERIAL_BIND_GROUP}) @binding(115) var wind_sampler: sampler;
@group(#{MATERIAL_BIND_GROUP}) @binding(116) var terrain_blend_albedo: texture_2d<f32>;
@group(#{MATERIAL_BIND_GROUP}) @binding(117) var terrain_blend_normal: texture_2d<f32>;
@group(#{MATERIAL_BIND_GROUP}) @binding(118) var field_expand: texture_2d<f32>;
#endif

#ifdef OBJECT_WIND_VERTEX
#ifdef CROWN_RADIAL_EXPERIMENT
#ifndef BINDLESS
// Match Bevy's forward ABI and add the interpolated native radial vector.
struct CrownVertexOutput {
    @builtin(position) position: vec4<f32>,
    @location(0) world_position: vec4<f32>,
    @location(1) world_normal: vec3<f32>,
#ifdef VERTEX_UVS_A
    @location(2) uv: vec2<f32>,
#endif
#ifdef VERTEX_UVS_B
    @location(3) uv_b: vec2<f32>,
#endif
#ifdef VERTEX_TANGENTS
    @location(4) world_tangent: vec4<f32>,
#endif
#ifdef VERTEX_COLORS
    @location(5) color: vec4<f32>,
#endif
#ifdef VERTEX_OUTPUT_INSTANCE_INDEX
    @location(6) @interpolate(flat) instance_index: u32,
#endif
#ifdef VISIBILITY_RANGE_DITHER
    @location(7) @interpolate(flat) visibility_range_dither: i32,
#endif
    @location(8) radial: vec3<f32>,
}
#endif
#endif
// Wii U channel 41. The normal-lock, coreinfo, lie and height
// variants use different vertex programs and do not reach here.
fn apply_object_wind(position: vec3<f32>, model_row0: vec2<f32>, weight: f32) -> vec3<f32> {
    let state = textureLoad(look_texture, vec2<i32>(29, 0), 0)
        + textureLoad(look_texture, vec2<i32>(31, 0), 0);
    let other = textureLoad(look_texture, vec2<i32>(30, 0), 0)
        + textureLoad(look_texture, vec2<i32>(32, 0), 0);
    let seed = fract(fma(model_row0.y, 0.414213568, model_row0.x));
    let offset = state.w * 403.677948 + seed * 0.224265531;
    let uv0 = vec2((offset - dot(position.xz, state.yz)) * 0.022295, state.x);
    let uv1 = vec2((offset - dot(position.xz, other.yz)) * 0.022295, state.x);
    let clock = (state.w + seed) * 3.0;
    let strength = state.x * (abs(fract(clock) - 0.5) + 0.5);
    let angle = clock * 157.079636;
    let wave = 0.02 * clamp(2.0 * min(strength, 1.0 - strength), 0.0, 1.0) * sin(angle)
        + 0.057144 * clamp(strength - 0.3, 0.0, 1.0) * sin(angle * 4.0);
    let gust_angle = (state.w + weight * 0.5) * (100.0 * 3.1415);
    let gust = 0.05 * sin(gust_angle * 5.0) * sin(gust_angle * 7.0) * sin(gust_angle * 3.0);
    let amplitude = 20.0 * weight * (params.wind_intensity + gust * clamp(state.x - 0.5, 0.0, 1.0));
    let first = wave + textureSampleLevel(wind_swell, wind_sampler, uv0, 0.0).x;
    let second = wave + textureSampleLevel(wind_swell, wind_sampler, uv1, 0.0).x;
    let offset_xz = mix(first * state.yz, second * other.yz, other.x) * amplitude;
    let bend = mix(first, second, other.x) * amplitude;
    let sag = max(0.16 * bend * bend * bend, 0.0);
    return position + vec3(offset_xz.x, -sag, offset_xz.y);
}

@vertex
#ifdef CROWN_RADIAL_EXPERIMENT
#ifndef BINDLESS
fn wind_vertex(vertex: Vertex, @location(10) wind_weight: f32) -> CrownVertexOutput {
#else
fn wind_vertex(vertex: Vertex, @location(10) wind_weight: f32) -> VertexOutput {
#endif
#else
fn wind_vertex(vertex: Vertex, @location(10) wind_weight: f32) -> VertexOutput {
#endif
    let instance = vertex.instance_index;
    let model = mesh_functions::get_world_from_local(instance);
    let rest = mesh_functions::mesh_position_local_to_world(model, vec4(vertex.position, 1.0));
    let position = apply_object_wind(rest.xyz, vec2(model[0].x, model[3].x), wind_weight);
    var out: VertexOutput;
    out.world_position = vec4(position, rest.w);
    out.position = position_world_to_clip(position);
#ifdef UNCLIPPED_DEPTH_ORTHO_EMULATION
    out.unclipped_depth = out.position.z;
    out.position.z = min(out.position.z, 1.0);
#endif
#ifdef VERTEX_UVS_A
    out.uv = vertex.uv;
#endif
#ifdef VERTEX_UVS_B
    out.uv_b = vertex.uv_b;
#endif
#ifndef PREPASS_PIPELINE
    out.world_normal = mesh_functions::mesh_normal_local_to_world(vertex.normal, instance);
#ifdef VERTEX_TANGENTS
    out.world_tangent = mesh_functions::mesh_tangent_local_to_world(model, vertex.tangent, instance);
#endif
#else
#ifdef NORMAL_PREPASS_OR_DEFERRED_PREPASS
    out.world_normal = mesh_functions::mesh_normal_local_to_world(vertex.normal, instance);
#ifdef VERTEX_TANGENTS
    out.world_tangent = mesh_functions::mesh_tangent_local_to_world(model, vertex.tangent, instance);
#endif
#endif
#ifdef MOTION_VECTOR_PREPASS
    let previous = mesh_functions::get_previous_world_from_local(instance);
    let previous_rest = mesh_functions::mesh_position_local_to_world(previous, vec4(vertex.position, 1.0));
    out.previous_world_position = vec4(
        apply_object_wind(previous_rest.xyz, vec2(previous[0].x, previous[3].x), wind_weight),
        previous_rest.w,
    );
#endif
#endif
#ifdef VERTEX_COLORS
    out.color = vertex.color;
#endif
#ifdef VERTEX_OUTPUT_INSTANCE_INDEX
    out.instance_index = instance;
#endif
#ifdef VISIBILITY_RANGE_DITHER
    out.visibility_range_dither = mesh_functions::get_visibility_range_dither_level(instance, model[3]);
#endif
#ifdef CROWN_RADIAL_EXPERIMENT
#ifndef BINDLESS
    var crown: CrownVertexOutput;
    crown.position = out.position;
    crown.world_position = out.world_position;
    crown.world_normal = out.world_normal;
#ifdef VERTEX_UVS_A
    crown.uv = out.uv;
#endif
#ifdef VERTEX_UVS_B
    crown.uv_b = out.uv_b;
#endif
#ifdef VERTEX_TANGENTS
    crown.world_tangent = out.world_tangent;
#endif
#ifdef VERTEX_COLORS
    crown.color = out.color;
#endif
#ifdef VERTEX_OUTPUT_INSTANCE_INDEX
    crown.instance_index = out.instance_index;
#endif
#ifdef VISIBILITY_RANGE_DITHER
    crown.visibility_range_dither = out.visibility_range_dither;
#endif
    let delta = position - (model * vec4(params.crown.xyz, 1.0)).xyz;
    crown.radial = select(vec3(0.0), normalize(delta) * (2.0 * params.crown.w), dot(delta, delta) > 1e-8);
    return crown;
#else
    return out;
#endif
#else
    return out;
#endif
}
#endif

// Whether the model's pixel is dissolved into its billboard.
fn dissolved(in: VertexOutput) -> bool {
#ifdef VISIBILITY_RANGE_DITHER
#ifdef BINDLESS
    let slot = mesh[in.instance_index].material_and_lightmap_bind_group_slot & 0xffffu;
    let mask = bindless_textures_2d[object_indices[slot].mask];
#else
    let mask = dither_mask;
#endif
    return model_hidden(mask, in.position.xy, in.visibility_range_dither);
#else
    return false;
#endif
}

#ifdef VERTEX_UVS_A
fn second_uv(uv: vec2<f32>, object: ObjectParams) -> vec2<f32> {
    let p = vec3(uv, 1.0);
    return vec2(dot(object.dual_uv_x.xyz, p), dot(object.dual_uv_y.xyz, p));
}

// Native two-stage alpha-masked moss blend (`frame64593.rdc` EID 4421 / `uking_mat` color0..2).
fn dual_uv_alpha_weight(v_alpha: f32, tex_alpha: f32) -> f32 {
    let c0 = clamp((v_alpha - 0.5) * 2.0, 0.0, 1.0);
    let c1 = clamp(v_alpha * 2.0, 0.0, 1.0);
    return c1 * mix(tex_alpha, 1.0, c0);
}
#endif

fn decode_material_cmb(texel: vec2<f32>) -> vec3<f32> {
    let slope = 2.0039216 * texel - vec2(1.0039216);
    return vec3(slope, sqrt(1.0 - saturate(dot(slope, slope))));
}

fn object_normal_gloss(
    in: VertexOutput, object: ObjectParams, world_normal: vec3<f32>,
    uv_transform: mat3x3<f32>, fallback: vec3<f32>,
) -> vec4<f32> {
#ifdef VERTEX_UVS_A
#ifdef VERTEX_TANGENTS
#ifdef STANDARD_MATERIAL_NORMAL_MAP
#ifdef BINDLESS
    let slot = mesh[in.instance_index].material_and_lightmap_bind_group_slot & 0xffffu;
    let normal_texture = bindless_textures_2d[material_indices[slot].normal_map_texture];
    let normal_sampler = bindless_samplers_filtering[material_indices[slot].normal_map_sampler];
#else
    let normal_texture = pbr_bindings::normal_map_texture;
    let normal_sampler = pbr_bindings::normal_map_sampler;
#endif
    let mip = exp2(view.mip_bias);
    let uv_tmc = (uv_transform * vec3(in.uv, 1.0)).xy;
    let dx_tmc = dpdx(uv_tmc) * mip;
    let dy_tmc = dpdy(uv_tmc) * mip;
#ifdef VERTEX_COLORS
    let uv = second_uv(in.uv, object);
    let dx = dpdx(in.uv) * mip;
    let dy = dpdy(in.uv) * mip;
    let dx2 = dpdx(uv) * mip;
    let dy2 = dpdy(uv) * mip;
#ifdef VERTEX_UVS_B
#ifndef BINDLESS
    let tmc_dx = dpdx(in.uv_b) * mip;
    let tmc_dy = dpdy(in.uv_b) * mip;
#endif
#endif
#endif
    if object.gloss.z > 0.5 {
        let texel = textureSampleGrad(normal_texture, normal_sampler, uv_tmc, dx_tmc, dy_tmc);
        if object.gloss.z > 1.5 {
            let xy = (255.0 * texel.rg - vec2(128.0)) / 127.0;
            let z = sqrt(1.0 - saturate(dot(xy, xy)));
            let normal = calculate_tbn_mikktspace(world_normal, in.world_tangent) * vec3(xy, z);
            return vec4(normalize(normal), floor(63.75 * texel.b) / 63.0);
        }
        var tangent_normal = decode_material_cmb(texel.rg);
        var gloss = texel.b;
#ifdef VERTEX_COLORS
#ifdef VERTEX_UVS_B
#ifndef BINDLESS
        if object.terrain_normal_blend != 0u {
            let second = textureSampleGrad(terrain_blend_normal, normal_sampler, in.uv_b, tmc_dx, tmc_dy);
            tangent_normal = mix(decode_material_cmb(second.rg), tangent_normal, in.color.a);
            gloss = mix(second.b, gloss, in.color.a);
        }
#endif
#endif
#endif
        let normal = calculate_tbn_mikktspace(world_normal, in.world_tangent) * tangent_normal;
        return vec4(normalize(normal), gloss);
    }
#ifdef VERTEX_COLORS
    if object.dual_uv_x.w > 1.5 {
#ifndef BINDLESS
        let a = textureSampleGrad(normal_texture, normal_sampler, in.uv, dx, dy);
        let b = textureSampleGrad(terrain_blend_normal, normal_sampler, uv, dx2, dy2);
        let a1_alpha = textureSampleGrad(terrain_blend_albedo, normal_sampler, uv, dx2, dy2).a;
        let w = dual_uv_alpha_weight(in.color.a, a1_alpha);
        let n0 = (255.0 * a.rg - vec2(128.0)) / 127.0;
        let n1 = (255.0 * b.rg - vec2(128.0)) / 127.0;
        let t0 = vec3(n0, sqrt(1.0 - saturate(dot(n0, n0))));
        let t1 = vec3(n1, sqrt(1.0 - saturate(dot(n1, n1))));
        let tangent_normal = normalize(mix(t0, t1, w));
        let normal = calculate_tbn_mikktspace(world_normal, in.world_tangent) * tangent_normal;
        let gloss = select(-1.0, mix(a.b, b.b, w), object.dual_uv_y.w > 0.5);
        return vec4(normal, gloss);
#endif
    } else if object.dual_uv_x.w > 0.5 {
        let a = textureSampleGrad(normal_texture, normal_sampler, in.uv, dx, dy);
        let b = textureSampleGrad(normal_texture, normal_sampler, uv, dx2, dy2);
        let n0 = (255.0 * a.rg - vec2(128.0)) / 127.0;
        let n1 = (255.0 * b.rg - vec2(128.0)) / 127.0;
        let t0 = vec3(n0, sqrt(1.0 - saturate(dot(n0, n0))));
        let t1 = vec3(n1, sqrt(1.0 - saturate(dot(n1, n1))));
        let tangent_normal = normalize(mix(t1, t0, in.color.a));
        let normal = calculate_tbn_mikktspace(world_normal, in.world_tangent) * tangent_normal;
        let gloss = select(-1.0, mix(b.b, a.b, in.color.a), object.dual_uv_y.w > 0.5);
        return vec4(normal, gloss);
    }
#endif
#endif
#endif
#endif
    return vec4(fallback, -1.0);
}
#ifdef PREPASS_PIPELINE

// Match the forward cutout and the field object's mapped normal.
#ifdef PREPASS_FRAGMENT
@fragment
fn fragment(in: VertexOutput, @builtin(front_facing) is_front: bool) -> FragmentOutput {
    if dissolved(in) {
        discard;
    }
    prepass_alpha_discard(in);
    var out: FragmentOutput;
#ifdef NORMAL_PREPASS
#ifdef BINDLESS
    let slot = mesh[in.instance_index].material_and_lightmap_bind_group_slot & 0xffffu;
    let object = object_params[object_indices[slot].params];
#else
    let object = params;
#endif
    let pbr = pbr_input_from_standard_material(in, is_front);
    let raw_normal = normalize(object_normal_gloss(in, object, pbr.world_normal,
        pbr.material.uv_transform, mapped_normal(in, is_front, pbr)).xyz);
    let normal = select(raw_normal, -raw_normal, dot(pbr.world_normal, pbr.N) < 0.0);
    out.normal = vec4(normal * 0.5 + vec3(0.5), 0.0);
    if object.leaf.x > 0.5 {
        // PS 120 gates its one-metre receiver offset on albedo bit 1.
        // The authored transmission option sets that bit on these leaves.
        let offset = select(0u, 1u, object.leaf.y > 0.5);
        out.normal = pack_expand_receiver(normal, offset, 1u);
    }
#endif
#ifdef UNCLIPPED_DEPTH_ORTHO_EMULATION
    out.frag_depth = in.unclipped_depth;
#endif
#ifdef MOTION_VECTOR_PREPASS
    let clip = view.unjittered_clip_from_world * in.world_position;
    let previous_clip = prepass_bindings::previous_view_uniforms.clip_from_world * in.previous_world_position;
    out.motion_vector = (clip.xy / clip.w - previous_clip.xy / previous_clip.w) * vec2(0.5, -0.5);
#endif
    return out;
}
#else
@fragment
fn fragment(in: VertexOutput) {
    if dissolved(in) {
        discard;
    }
    prepass_alpha_discard(in);
}
#endif

#else

// The surface's gloss map and translucency map, read like its albedo and
// normal map (the first UV set): x the gloss (the material's constant
// without a map), y the translucency.
fn surface_maps(in: VertexOutput, params: ObjectParams, shared_gloss: f32) -> vec2<f32> {
#ifdef VERTEX_UVS_A
#ifdef BINDLESS
    let slot = mesh[in.instance_index].material_and_lightmap_bind_group_slot & 0xffffu;
    let uv_transform = pbr_bindings::material_array[material_indices[slot].material].uv_transform;
    let gloss_texture = bindless_textures_2d[object_indices[slot].gloss_map];
    let translucency_texture = bindless_textures_2d[object_indices[slot].translucency_map];
    let map_sampler = bindless_samplers_filtering[material_indices[slot].base_color_sampler];
#else
    let uv_transform = pbr_bindings::material.uv_transform;
    let gloss_texture = gloss_map;
    let translucency_texture = translucency_map;
    let map_sampler = pbr_bindings::base_color_sampler;
#endif
    let uv = (uv_transform * vec3<f32>(in.uv, 1.0)).xy;
    var gloss = textureSampleBias(gloss_texture, map_sampler, uv, view.mip_bias).r;
    let translucency = textureSampleBias(translucency_texture, map_sampler, uv, view.mip_bias).r;
#ifdef VERTEX_COLORS
    let uv2 = second_uv(in.uv, params);
    let mip = exp2(view.mip_bias);
    let dx = dpdx(uv2) * mip;
    let dy = dpdy(uv2) * mip;
    if params.dual_uv_x.w > 0.5 && shared_gloss < 0.0 {
        let secondary = textureSampleGrad(gloss_texture, map_sampler, uv2, dx, dy).r;
        gloss = mix(secondary, gloss, in.color.a);
    }
#endif
    return vec2<f32>(select(mix(params.gloss.y, gloss, params.gloss.x), shared_gloss, shared_gloss >= 0.0), translucency);
#else
    return vec2<f32>(params.gloss.y, 0.0);
#endif
}

// A leaf as the game's G-buffer holds it (`uking_mat` 8061,
// docs/research/wiiu-field-shading.md, "Foliage"): its normal, and its
// albedo brightened where it is lit through from behind and by its sheen.
fn leaf_surface(in: VertexOutput, pbr: PbrInput, params: ObjectParams, frame: Frame, translucency: f32, radial_applied: bool) -> FieldSurface {
    var n = pbr.N;
    // Light left inside the crown (1 but deep inside).
    var reach = 1.0;
    if params.leaf.z > 0.0 {
        // A crown shades as one soft volume: normals bend out from its
        // centre, on both sides of every card…
        let world_from_local = mesh_functions::get_world_from_local(in.instance_index);
        let centre = (world_from_local * vec4<f32>(params.crown.xyz, 1.0)).xyz;
        let outward = in.world_position.xyz - centre;
        if !radial_applied && dot(outward, outward) > 1e-4 {
            n = normalize(mix(n, normalize(outward), params.leaf.z));
        }
        // …and darkens towards its core, where little light gets in.
        let radius = params.crown.w * length(world_from_local[0].xyz);
        let depth = length(outward) / max(radius, 0.1);
        // SI-LGT-18: crown core light and bend are ours, not VS field_leaf.
        reach = mix(CROWN_CORE_LIGHT, 1.0, smoothstep(0.2, 0.95, depth));
    }
    var albedo = pbr.material.base_color.rgb * reach;
    if params.leaf.w > 0.0 {
        // From the camera, and the way the main light travels.
        let V = -pbr.V;
        let L = -main_light(pbr, frame.p.z).to_light;
        let H = normalize(V + L);
        let fade = saturate(params.sheen.y - params.sheen.x * frame.p.z);
        let s = saturate(dot(n, -L) * dot(n, -H) * (1.0 - fade));
        let rim = saturate(1.0 + dot(V, n));
        let behind = saturate(-dot(V, L));
        let through = params.leaf.w * saturate(rim * rim + 2.0 * translucency - 1.0) * behind * behind;
        let sheen = rim * params.sheen.w * pow(s, params.sheen.z);
        // Native `uking_mat` 8061 writes leaf albedo into an R8G8B8A8_SRGB
        // G-buffer target, clamping the backlit/sheen boost to [0, 1].
        albedo = saturate(albedo * (1.0 + through + sheen));
    }
    var surface: FieldSurface;
    surface.albedo = albedo;
    surface.N = n;
    surface.leaf = 1.0;
    surface.translucent = params.leaf.y;
    return surface;
}

@fragment
fn fragment(
    in: VertexOutput,
    @builtin(front_facing) is_front: bool,
#ifdef CROWN_RADIAL_EXPERIMENT
#ifndef BINDLESS
    @location(8) crown_radial: vec3<f32>,
#endif
#endif
) -> FragmentOutput {
    if dissolved(in) {
        discard;
    }
#ifdef BINDLESS
    let slot = mesh[in.instance_index].material_and_lightmap_bind_group_slot & 0xffffu;
    let indices = object_indices[slot];
    let params = object_params[indices.params];
#endif

    var pbr_input = pbr_input_from_standard_material(in, is_front);
    let normal_gloss = object_normal_gloss(in, params, pbr_input.world_normal,
        pbr_input.material.uv_transform, mapped_normal(in, is_front, pbr_input));
    // Match Native double-sided back-face normal flip (verified on 64593 palm fronds).
    pbr_input.N = select(normal_gloss.xyz, -normal_gloss.xyz, dot(pbr_input.world_normal, pbr_input.N) < 0.0);
    var radial_applied = false;
#ifdef CROWN_RADIAL_EXPERIMENT
#ifndef BINDLESS
#ifdef VERTEX_UVS_A
#ifdef VERTEX_TANGENTS
#ifdef STANDARD_MATERIAL_NORMAL_MAP
    let crown_uv = (pbr_input.material.uv_transform * vec3(in.uv, 1.0)).xy;
    let crown_map = textureSample(pbr_bindings::normal_map_texture, pbr_bindings::normal_map_sampler, crown_uv).rg;
    if params.leaf.x > 0.5 && params.leaf.z > 0.0 && params.crown.w > 0.0 {
        let qxy = (255.0 * crown_map - vec2(128.0)) / 127.0;
        let qz = sqrt(1.0 - saturate(dot(qxy, qxy)));
        let n = normalize(crown_radial + in.world_normal);
        let b = cross(n, in.world_tangent.xyz);
        let t = cross(b, n);
        pbr_input.N = normalize(n * qz + t * qxy.x + b * (in.world_tangent.w * qxy.y));
        radial_applied = true;
    }
#endif
#endif
#endif
#endif
#endif
#ifdef VERTEX_UVS_B
#ifdef VERTEX_COLORS
#ifndef BINDLESS
    let albedo_dx = dpdx(in.uv_b) * exp2(view.mip_bias);
    let albedo_dy = dpdy(in.uv_b) * exp2(view.mip_bias);
    if params.terrain_albedo_blend != 0u {
        let second = textureSampleGrad(terrain_blend_albedo, pbr_bindings::base_color_sampler,
            in.uv_b, albedo_dx, albedo_dy).rgb;
        pbr_input.material.base_color = vec4(
            mix(second * in.color.rgb, pbr_input.material.base_color.rgb, in.color.a),
            pbr_input.material.base_color.a,
        );
    }
#endif
#endif
#endif
#ifdef VERTEX_UVS_A
#ifdef VERTEX_COLORS
    let uv2 = second_uv(in.uv, params);
    let mip = exp2(view.mip_bias);
    let dx = dpdx(uv2) * mip;
    let dy = dpdy(uv2) * mip;
    if params.dual_uv_x.w > 1.5 {
#ifndef BINDLESS
        let a1 = textureSampleGrad(terrain_blend_albedo, pbr_bindings::base_color_sampler, uv2, dx, dy);
        let w = dual_uv_alpha_weight(in.color.a, a1.a);
        pbr_input.material.base_color = vec4(
            mix(pbr_input.material.base_color.rgb, a1.rgb * in.color.rgb, w),
            pbr_input.material.base_color.a,
        );
#endif
    } else if params.dual_uv_x.w > 0.5 {
#ifdef BINDLESS
        let albedo_texture = bindless_textures_2d[material_indices[slot].base_color_texture];
        let albedo_sampler = bindless_samplers_filtering[material_indices[slot].base_color_sampler];
#else
        let albedo_texture = pbr_bindings::base_color_texture;
        let albedo_sampler = pbr_bindings::base_color_sampler;
#endif
        let albedo2 = textureSampleGrad(albedo_texture, albedo_sampler, uv2, dx, dy).rgb;
        pbr_input.material.base_color = vec4(
            mix(albedo2 * in.color.rgb, pbr_input.material.base_color.rgb, in.color.a),
            pbr_input.material.base_color.a,
        );
    }
#endif
#endif
    pbr_input.material.base_color = alpha_discard(pbr_input.material, pbr_input.material.base_color);
    let maps = surface_maps(in, params, normal_gloss.w);
    let world = in.world_position.xyz;
#ifdef BINDLESS
    let look = read_look_at(bindless_textures_2d[indices.look], world);
    let cover = sky_cover(bindless_textures_2d[indices.look], look, world);
    let shade = cloud_shadow(
        bindless_textures_2d[indices.shadow_map],
        bindless_samplers_filtering[indices.shadow_sampler],
        params.clouds,
        world,
    );
    let noise = bindless_textures_2d[indices.ssao_noise];
    let means = bindless_textures_2d[indices.cube_mean];
    let look_t = bindless_textures_2d[indices.look];
#else
    let look = read_look_at(look_texture, world);
    let cover = sky_cover(look_texture, look, world);
    let shade = cloud_shadow(cloud_shadow_map, cloud_shadow_sampler, params.clouds, world);
    let noise = ssao_noise;
    let means = cube_means;
    let look_t = look_texture;
#endif

    let frame = game_frame(position_world_to_view(world), frag_coord_to_uv(in.position.xy));
    var surface: FieldSurface;
    var ao = 1.0;
    var shared_lighting = vec4(0.0, 0.0, 0.0, -1.0);
    if params.leaf.x > 0.5 {
        // Foliage (`field_leaf`): no metal, gloss or normal.w flag, so no
        // ambient occlusion or rim light.
        surface = leaf_surface(in, pbr_input, params, frame, maps.y, radial_applied);
#ifdef FIELD_FOLIAGE_EXPAND
#ifndef BINDLESS
        let size = vec2<i32>(textureDimensions(field_expand));
        if surface.translucent <= 0.5 && all(size > vec2(1)) {
            let texel = clamp(vec2<i32>(frame.uv * vec2<f32>(size)), vec2(0), size - vec2(1));
            let visibility = textureLoad(field_expand, texel, 0);
            if visibility.g > 0.5 {
                let open = sky_visibility(cover, world.y, surface.N.y, surface.flag, -frame.p.z);
                let ambient = field_ambient_at(surface, -frame.p.z, 1.0, open, means);
                let sun = (1.0 - shade) * min(visibility.r, visibility.a);
                shared_lighting = vec4(ambient, sun);
            }
        }
#endif
#endif
    } else {
        // The objects' G-buffer (docs/research/wiiu-field-shading.md): no
        // metal but where the viewer reads a metal map, normal.w's flag set
        // (ambient occlusion and rim light on), gloss from the normal map.
        surface.albedo = pbr_input.material.base_color.rgb;
        surface.N = pbr_input.N;
        surface.gloss = maps.x;
        // SI-LGT-19: gloss without a map and metal are ours.
        surface.metal = pbr_input.material.metallic;
        surface.flag = 1.0;
#ifdef FIELD_SHARED_PRESHADING
        let alpha_mode = pbr_input.material.flags & STANDARD_MATERIAL_FLAGS_ALPHA_MODE_RESERVED_BITS;
        if alpha_mode <= STANDARD_MATERIAL_FLAGS_ALPHA_MODE_MASK {
#ifdef BINDLESS
            let diffuse = bindless_textures_2d[indices.field_diffuse];
            let guides = bindless_textures_2d[indices.field_guides];
            let shadows = bindless_textures_2d[indices.field_shadow];
#else
            let diffuse = field_diffuse;
            let guides = field_guides;
            let shadows = field_shadow;
#endif
            shared_lighting = field_lighting_from_prepass(frame, surface.N, diffuse, guides, shadows);
        }
#endif
        if shared_lighting.w < 0.0 {
            ao = field_ssao(frame, noise, main_light_source().index);
        }
    }
    let rain = vec2<f32>(field_wetness_at(look_t, look, world, cover, surface.N.y, surface.flag), look.weather[0].y);
    // PS 108 gets this weather scale through the filtered Expand visibility.
    let sun_visibility = (1.0 - shade) * select(1.0, look.light[0].z, surface.leaf > 0.5);
    var lit = field_color_with_lighting(pbr_input, surface, frame, sun_visibility, ao, cover, means,
        rain, look.weather[0].w, shared_lighting);
#ifdef FIELD_OBJECT_FORWARD_PROBE
    let base_lit = lit;
#endif
    // Glowing parts: the game's G-buffer writes them into the scene colour,
    // which its main pass adds under the shaded colour times `src.a`, the
    // fog's transmittance squared (`field_hybrid` PS 32: bit 0 of the
    // albedo's alpha × Shadow.z²); the haze below takes one of the two.
    let view_dir = normalize(world - view.world_position);
    var haze_look = look;
#ifdef FIELD_ADHOC_CAPTURE_4188
    if all(view.viewport.zw == vec2<f32>(1280.0, 720.0)) {
        haze_look.adhoc[0].w = 0.1620297;
        haze_look.adhoc[2].x = 0.7777424;
    }
#endif
#ifdef FIELD_OBJECT_HEIGHT_FOG_MIP1
    let fog_alpha_mode = pbr_input.material.flags & STANDARD_MATERIAL_FLAGS_ALPHA_MODE_RESERVED_BITS;
    if fog_alpha_mode <= STANDARD_MATERIAL_FLAGS_ALPHA_MODE_MASK
        && all(view.viewport.zw == vec2<f32>(1280.0, 720.0)) {
        haze_look = authored_height_fog_look(look_t, haze_look, world);
    }
#endif
    let emissive = pbr_input.material.emissive;
    if any(emissive.rgb > vec3<f32>(0.0)) {
        let through = apply_haze(haze_look, vec3<f32>(1.0), world, view_dir)
            - apply_haze(haze_look, vec3<f32>(0.0), world, view_dir);
        lit += emissive.rgb * mix(1.0, view.exposure, emissive.a) * through;
    }
#ifdef FIELD_FOLIAGE_AIR_PROBE
    // Keep the registered probe out of the cubemap views.
    if surface.leaf > 0.5 && all(view.viewport.zw == vec2<f32>(1280.0, 720.0)) {
        let probe = u32(#{FIELD_FOLIAGE_AIR_PROBE});
        switch probe {
            case 3u: { lit = surface.albedo; }
            case 4u: {
                let open = sky_visibility(cover, world.y, surface.N.y, surface.flag, -frame.p.z);
                lit = field_ambient_at(surface, -frame.p.z, ao, open, means);
            }
            default: { lit = vec3<f32>(f32(probe) * 0.5); }
        }
    }
#endif
#ifdef FIELD_OBJECT_FORWARD_PROBE
    let pre_haze_lit = lit;
#endif
    // The air between the camera and the object.
    lit = apply_haze(haze_look, lit, world, view_dir);
    var out: FragmentOutput;
    out.color = main_pass_post_lighting_processing(pbr_input, vec4<f32>(lit, pbr_input.material.base_color.a));
#ifdef FIELD_OBJECT_FORWARD_PROBE
    let mode = u32(#{FIELD_OBJECT_FORWARD_PROBE});
    var rgb = select(surface.albedo, pre_haze_lit, mode == 1u);
    if mode >= 2u {
        rgb = field_color_lighting_component(pbr_input, surface, frame, sun_visibility, ao, cover, means,
            rain, look.weather[0].w, shared_lighting, mode);
        if mode == 5u {
            rgb += pre_haze_lit - base_lit;
        }
    }
    // Limit readback colors to the registered Snow day crop in the main view.
    let pixel = in.position.xy;
    if all(view.viewport.zw == vec2<f32>(1280.0, 720.0))
        && all(pixel >= vec2<f32>(192.0, 96.0)) && all(pixel < vec2<f32>(288.0, 192.0)) {
        out.color = vec4<f32>(rgb, out.color.a);
    }
#endif
    return out;
}

#endif
