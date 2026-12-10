// Terrain shading with the game's material textures.
//
// Each tile has a 256×256 `.mate` texture: per sample two material indices
// and a blend. A fragment blends the four surrounding samples bilinearly;
// each sample mixes its two materials from the albedo array, and their
// normals (X, Y in red and green of `MaterialCmb`) and gloss (its blue) the
// same way. Textures are projected from above, and from the side on steep
// slopes so cliffs do not smear. The light is the game's deferred shading of
// the field (`botw::deferred_light`, docs/research/wiiu-field-shading.md).

#ifdef BOTW_TERRAIN_GBUFFER
#import bevy_render::view::View
@group(0) @binding(0) var<uniform> view: View;
#else
#import bevy_pbr::{
    pbr_fragment::pbr_input_from_standard_material,
    pbr_functions::{alpha_discard, main_pass_post_lighting_processing},
    mesh_view_bindings::view,
    forward_io::{VertexOutput, FragmentOutput},
    view_transformations::{position_world_to_view, frag_coord_to_uv},
}
#import botw::look::{read_look_at, apply_haze, sky_cover, field_wetness_at}
#import botw::deferred_light::{FieldSurface, field_color, field_ssao, game_frame, main_light_source}
#endif
#import botw::clouds::{CloudParams, cloud_shadow}

struct MaterialTable {
    // Per material index: u scale, v scale, texture layer, detail strength
    // (`fract(b139[id+9].w)` = `min(unknown[0], 0.999)` in Wii U program9).
    entries: array<vec4<f32>, 88>,
}

@group(#{MATERIAL_BIND_GROUP}) @binding(100) var albedo_array: texture_2d_array<f32>;
@group(#{MATERIAL_BIND_GROUP}) @binding(101) var albedo_sampler: sampler;
@group(#{MATERIAL_BIND_GROUP}) @binding(102) var mate: texture_2d<u32>;
// Tile minimum corner (x, z) and edge length; w is 1 for tiles coloured by
// their vertices (no game textures).
@group(#{MATERIAL_BIND_GROUP}) @binding(103) var<uniform> tile: vec4<f32>;
@group(#{MATERIAL_BIND_GROUP}) @binding(104) var<uniform> table: MaterialTable;
@group(#{MATERIAL_BIND_GROUP}) @binding(105) var normal_array: texture_2d_array<f32>;
@group(#{MATERIAL_BIND_GROUP}) @binding(106) var normal_sampler: sampler;
@group(#{MATERIAL_BIND_GROUP}) @binding(107) var cloud_shadow_map: texture_2d<f32>;
@group(#{MATERIAL_BIND_GROUP}) @binding(108) var cloud_shadow_sampler: sampler;
@group(#{MATERIAL_BIND_GROUP}) @binding(109) var<uniform> clouds: CloudParams;
// The shared look values (see look.rs).
@group(#{MATERIAL_BIND_GROUP}) @binding(110) var look_texture: texture_2d<f32>;
// The ambient occlusion's rotations (deferred_light.rs).
@group(#{MATERIAL_BIND_GROUP}) @binding(111) var ssao_noise: texture_2d<f32>;
// The environment's mean brightness, once a frame (deferred_light.rs).
@group(#{MATERIAL_BIND_GROUP}) @binding(112) var cube_means: texture_2d<f32>;

// How strongly the normal maps bend the terrain's shading, near and far
// (from and to the distances in NORMAL_FADE, metres): the game's ground
// reads as soft, broad shapes, not crisp relief.
// SI-LGT-20: terrain normal fade, side projection and .mate blend are ours.
const NORMAL_NEAR: f32 = 1.0;
const NORMAL_FAR: f32 = 0.5;
const NORMAL_FADE: vec2<f32> = vec2<f32>(30.0, 300.0);

// Albedo (rgb), tangent-space normal slope (xy) and gloss of a surface
// point.
struct Surface {
    albedo: vec3<f32>,
    slope: vec2<f32>,
    gloss: f32,
}

struct Projection {
    uv: vec2<f32>,
    ddx: vec2<f32>,
    ddy: vec2<f32>,
}

// Native MaterialCmb decoding centres a flat slope at 128/255.
fn decode_slope(rg: vec2<f32>) -> vec2<f32> {
    return rg * bitcast<f32>(0x40008102u) + bitcast<f32>(0xbf810204u);
}

// Native program9 finest clipmap ring 7 (62.5 m width, PS12[8].zw = 8.53333, -3.16667):
// fade = 0 inside 23.2 m Chebyshev distance from camera, ramping to 1 at 30.5 m.
fn detail_fade(world: vec3<f32>) -> f32 {
    let d = abs(world.xz - view.world_position.xz);
    let g = max(d.x, d.y) / 62.5;
    return saturate(g * 8.533333 - 3.166667);
}

fn sample_material(index: u32, p: Projection) -> Surface {
    let entry = table.entries[min(index, 87u)];
    let scale = entry.xy;
    let uv = p.uv * scale;
    let layer = i32(entry.z);
    let albedo = textureSampleGrad(albedo_array, albedo_sampler, uv, layer, p.ddx * scale, p.ddy * scale).rgb;
    let n = textureSampleGrad(normal_array, normal_sampler, uv, layer, p.ddx * scale, p.ddy * scale).rgb;
    let slope = decode_slope(n.rg);
    return Surface(albedo, slope, n.b);
}

fn mix_surface(a: Surface, b: Surface, t: f32) -> Surface {
    return Surface(mix(a.albedo, b.albedo, t), mix(a.slope, b.slope, t), mix(a.gloss, b.gloss, t));
}

fn sample_blend(texel: vec2<i32>, p: Projection, fade: f32) -> Surface {
    let size = vec2<i32>(textureDimensions(mate)) - vec2<i32>(1);
    let m = textureLoad(mate, clamp(texel, vec2<i32>(0), size), 0);
    let a = sample_material(m.x, p);
    let w = f32(m.z) / 255.0;
    var s = a;
    var d = table.entries[min(m.x, 87u)].w;
    if m.z != 0u {
        // Keep linear per-tap weight until native single-pair tera_material/tera_normal
        // clipmap is wired: applying program9's MaterialCmb.b remap inside the 4-tap
        // .mate filter regresses Tarrey holdout and Snow rock/snow transitions
        // (docs/research/wiiu-fixed-camera-baselines.md#materialcmb-weight-remap-before-object-overlap).
        s = mix_surface(a, sample_material(m.y, p), w);
        d = mix(d, table.entries[min(m.y, 87u)].w, w);
    }
    // Wii U JP v208 uking_terrain program9 (groups 38-61): 2-octave MaterialCmb
    // detail normal (x3.317, x5.913) on the dominant material plus micro albedo/gloss
    // contrast multiplier.
    let detail_strength = saturate(d - fade);
    if detail_strength > 0.001 {
        let dom_id = select(m.x, m.y, w > 0.5);
        let dom = table.entries[min(dom_id, 87u)];
        let dom_uv = p.uv * dom.xy;
        let dom_ddx = p.ddx * dom.xy;
        let dom_ddy = p.ddy * dom.xy;
        let dom_layer = i32(dom.z);
        let s1 = decode_slope(textureSampleGrad(normal_array, normal_sampler, dom_uv * 3.317, dom_layer, dom_ddx * 3.317, dom_ddy * 3.317).rg);
        let s2 = decode_slope(textureSampleGrad(normal_array, normal_sampler, dom_uv * 5.913, dom_layer, dom_ddx * 5.913, dom_ddy * 5.913).rg);
        let det = 0.5 * s.slope + 0.75 * s1 + s2;
        s.slope = s.slope + detail_strength * det;
        let micro = 2.0 * saturate(0.25 * detail_strength * (det.x + det.y) + 0.5);
        s.albedo *= micro;
        s.gloss = saturate(s.gloss * micro);
    }
    return s;
}

// A tangent-space slope turned into a world normal around `n`, with the
// texture's u axis along `u_axis` and v along `v_axis`.
fn bend(n: vec3<f32>, slope: vec2<f32>, u_axis: vec3<f32>, v_axis: vec3<f32>, strength: f32) -> vec3<f32> {
    let t = normalize(u_axis - n * dot(n, u_axis));
    let b = normalize(v_axis - n * dot(n, v_axis) - t * dot(t, v_axis));
    let s = slope * strength;
    return normalize(n + t * s.x + b * s.y);
}

fn terrain_surface(world: vec3<f32>, p: Projection) -> Surface {
    // SI-LGT-20: terrain normal fade, side projection and .mate blend are ours.
    let samples = f32(textureDimensions(mate).x - 1u);
    let local = (world.xz - tile.xy) / tile.z * samples;
    let base = floor(local);
    let f = local - base;
    let t = vec2<i32>(base);
    let fade = detail_fade(world);
    let c00 = sample_blend(t, p, fade);
    let c10 = sample_blend(t + vec2<i32>(1, 0), p, fade);
    let c01 = sample_blend(t + vec2<i32>(0, 1), p, fade);
    let c11 = sample_blend(t + vec2<i32>(1, 1), p, fade);
    return mix_surface(mix_surface(c00, c10, f.x), mix_surface(c01, c11, f.x), f.y);
}

struct SampledTerrain {
    albedo: vec3<f32>,
    normal: vec3<f32>,
    gloss: f32,
}

fn sample_terrain(world: vec3<f32>, world_normal: vec3<f32>, vertex_color: vec3<f32>) -> SampledTerrain {
    let normal = normalize(world_normal);
    // Derivatives must be taken in uniform control flow, before any branch.
    let top_uv = world.xz;
    let facing_z = abs(normal.z) > abs(normal.x);
    let side_uv = select(vec2<f32>(world.z, -world.y), vec2<f32>(world.x, -world.y), facing_z);
    let side_u = select(vec3<f32>(0.0, 0.0, 1.0), vec3<f32>(1.0, 0.0, 0.0), facing_z);
    let top = Projection(top_uv, dpdx(top_uv), dpdy(top_uv));
    let side = Projection(side_uv, dpdx(side_uv), dpdy(side_uv));

    let from_top = terrain_surface(world, top);
    var albedo = from_top.albedo;
    var gloss = from_top.gloss;
    let strength = mix(NORMAL_NEAR, NORMAL_FAR, smoothstep(NORMAL_FADE.x, NORMAL_FADE.y, distance(world, view.world_position)));
    var n = bend(normal, from_top.slope, vec3<f32>(1.0, 0.0, 0.0), vec3<f32>(0.0, 0.0, 1.0), strength);
    let steep = 1.0 - smoothstep(0.5, 0.8, abs(normal.y));
    if steep > 0.001 {
        let from_side = terrain_surface(world, side);
        albedo = mix(albedo, from_side.albedo, steep);
        gloss = mix(gloss, from_side.gloss, steep);
        n = normalize(mix(n, bend(normal, from_side.slope, side_u, vec3<f32>(0.0, -1.0, 0.0), strength), steep));
    }
#ifdef VERTEX_COLORS
    if tile.w > 0.5 {
        albedo = vertex_color;
    }
#endif
    return SampledTerrain(albedo, n, gloss);
}

#ifdef BOTW_TERRAIN_GBUFFER
struct FieldVertex {
    @builtin(position) position: vec4<f32>,
    @location(0) world: vec3<f32>,
    @location(1) normal: vec3<f32>,
    @location(2) color: vec3<f32>,
};

@vertex
fn gbuffer_vertex(
    @location(0) position: vec3<f32>,
    @location(1) normal: vec3<f32>,
    @location(2) color: vec4<f32>,
    @location(3) translation: vec3<f32>,
) -> FieldVertex {
    let world = position + translation;
    return FieldVertex(view.clip_from_world * vec4(world, 1.0), world, normalize(normal), color.rgb);
}

struct FieldGBuffer {
    @location(0) classification: vec2<f32>,
    @location(1) albedo: vec4<f32>,
    @location(3) normal: vec4<f32>,
};

#ifdef BOTW_TERRAIN_OBJECT_OVERLAP
@group(2) @binding(0) var prior_albedo: texture_2d<f32>;
@group(2) @binding(1) var prior_normal: texture_2d<f32>;
@group(2) @binding(2) var prior_eye_depth: texture_2d<f32>;

fn terrain_overlap_weight(view_pos: vec3<f32>, world_normal: vec3<f32>, depth_difference: f32) -> f32 {
    // The native shader derives this normal from the terrain normal atlas.
    // This path uses the viewer's interpolated geometric normal.
    let n = normalize(world_normal);
    let view_normal = (view.view_from_world * vec4(n, 0.0)).xyz;
    let grazing = 1.0 - saturate(1.0 + dot(view_normal, normalize(view_pos)));
    let texture_scale = (5.0 / 3.0) * (1.0 + 8.0 * grazing);
    let view_scale = 20.0 * abs(view.clip_from_view[1][1]) / max(-view_pos.z, 1e-6);
    let up = saturate(1.25 * n.y);
    let slope = mix(min(texture_scale, view_scale), texture_scale, up * up * up * up);
    return saturate(slope * depth_difference);
}
#endif

@fragment
fn gbuffer_fragment(in: FieldVertex) -> FieldGBuffer {
    let field = sample_terrain(in.world, in.normal, in.color);
    let gloss = floor(clamp(field.gloss, 0.0, 1.0) * 63.75);
    let view_normal = (view.view_from_world * vec4(field.normal, 0.0)).xyz;
    var output = FieldGBuffer(
        vec2(f32(#{BOTW_FIELD_CLASS}) / 255.0, 0.0),
        vec4(field.albedo, 0.0),
        vec4(view_normal * 0.5 + vec3(0.5), (gloss * 4.0 + 1.0) / 255.0),
    );
#ifdef BOTW_TERRAIN_OBJECT_OVERLAP
    let pixel = vec2<i32>(in.position.xy);
    let object_depth = textureLoad(prior_eye_depth, pixel, 0).r;
    let view_pos = (view.view_from_world * vec4(in.world, 1.0)).xyz;
    let depth_difference = object_depth + view_pos.z;
    if object_depth > 0.0 && depth_difference >= 0.0 {
        let weight = terrain_overlap_weight(view_pos, in.normal, depth_difference);
        if weight < 1.0 {
            let previous_normal = textureLoad(prior_normal, pixel, 0);
            let previous_flags = u32(round(previous_normal.a * 255.0));
            let t = saturate(weight + f32(previous_flags & 2u));
            let previous_albedo = textureLoad(prior_albedo, pixel, 0);
            let previous_metal = f32(u32(round(previous_albedo.a * 255.0)) & 252u) / 252.0;
            let metal = 4.0 * floor(63.75 * previous_metal * (1.0 - t)) / 255.0;
            let blended_gloss = floor(63.75 * mix(previous_normal.a, field.gloss, t));
            output.albedo = vec4(mix(previous_albedo.rgb, output.albedo.rgb, t), metal);
            output.normal = vec4(
                mix(previous_normal.rgb, output.normal.rgb, t),
                (blended_gloss * 4.0 + 1.0) / 255.0,
            );
        }
    }
#endif
    return output;
}
#else
@fragment
fn fragment(
    in: VertexOutput,
    @builtin(front_facing) is_front: bool,
) -> FragmentOutput {
    var pbr_input = pbr_input_from_standard_material(in, is_front);
    let world = in.world_position.xyz;
    var vertex_color = vec3(1.0);
#ifdef VERTEX_COLORS
    vertex_color = in.color.rgb;
#endif
    let sampled = sample_terrain(world, in.world_normal, vertex_color);
    pbr_input.material.base_color = vec4<f32>(sampled.albedo, 1.0);
    pbr_input.N = sampled.normal;
    pbr_input.material.base_color = alpha_discard(pbr_input.material, pbr_input.material.base_color);

    var out: FragmentOutput;
    let look = read_look_at(look_texture, world);
    // SI-LGT-21: terrain gloss without floor(63.75 * gl).
    // The game's G-buffer of the terrain: no metal, normal.w's flag set
    // (ambient occlusion and rim light on). Its gloss from `MaterialCmb`'s
    // blue goes through a formula not read; taken as it is.
    var surface: FieldSurface;
    surface.albedo = sampled.albedo;
    surface.N = sampled.normal;
    surface.gloss = sampled.gloss;
    surface.metal = 0.0;
    surface.flag = 1.0;
    let frame = game_frame(position_world_to_view(world), frag_coord_to_uv(in.position.xy));
    let ao = field_ssao(frame, ssao_noise, main_light_source().index);
    // The clouds' shadow on the land (the game's `gsys_projection0`).
    let shade = cloud_shadow(cloud_shadow_map, cloud_shadow_sampler, clouds, world);
    let cover = sky_cover(look_texture, look, world);
    let rain = vec2<f32>(field_wetness_at(look_texture, look, world, cover, surface.N.y, surface.flag), look.weather[0].y);
    var lit = field_color(pbr_input, surface, frame, 1.0 - shade, ao, cover, cube_means, rain, look.weather[0].w);
    // The air between the camera and the ground.
    lit = apply_haze(look, lit, world, normalize(world - view.world_position));
    out.color = main_pass_post_lighting_processing(pbr_input, vec4<f32>(lit, 1.0));
    return out;
}
#endif
