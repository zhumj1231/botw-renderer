// Grass tufts (`grass/cards.rs`): the game's tuft cards, standing along the
// ground's normal, that grow in and shrink away over their type's distances,
// bend in the game's grass wind and catch the sun in its gusts, cut out by
// the tuft's alpha and on steep ground, with the game's tuft G-buffer
// (`uking_grass_cross`, programs 3 and 7: docs/research/wiiu-field-shading.md,
// "Grass") lit like the blades (`field_hybrid` with no ambient occlusion or
// rim light, `botw::deferred_light`).
//
// Per vertex: position the ground under it (the game's vertex shader takes
// each vertex's own place in `grass_summary0`); uv the card's texture (the
// game's `Sem1`, v 1 at the ground); uv_b.x the type's full height (`tera+0x10fc` × `T.1`: 1.56 m, 1.44 m),
// uv_b.y the grass amount there (0-1, the game's `grass_summary0.w`), which
// scales it; normal the ground's; color.rgb the map's
// grass colour there (`.grass.extm`, 0-1), color.a the tuft's type (0 or 1).

#ifdef FIELD_GEOMETRY
#import bevy_render::view::View
@group(0) @binding(0) var<uniform> view: View;
#else
#import bevy_pbr::{
    mesh_functions,
    view_transformations::position_world_to_clip,
    mesh_view_bindings::{globals, view},
}
#endif
#ifndef FIELD_GEOMETRY
#ifdef PREPASS_PIPELINE
#import bevy_pbr::prepass_io::VertexOutput
#ifdef PREPASS_FRAGMENT
#import bevy_pbr::prepass_io::FragmentOutput
#endif

// Bending and the slope cut-out need the ground normal in depth-only views.
struct Vertex {
    @builtin(instance_index) instance_index: u32,
    @location(0) position: vec3<f32>,
    @location(1) uv: vec2<f32>,
    @location(2) uv_b: vec2<f32>,
    @location(3) normal: vec3<f32>,
    @location(7) color: vec4<f32>,
}
#else
#import bevy_pbr::{
    forward_io::{Vertex, VertexOutput, FragmentOutput},
    view_transformations::{position_world_to_view, frag_coord_to_uv},
    pbr_fragment::pbr_input_from_standard_material,
    pbr_functions::main_pass_post_lighting_processing,
}
#import botw::clouds::cloud_shadow
#import botw::look::{read_look_at, apply_haze, sky_cover, field_wetness_at}
#import botw::deferred_light::{FieldSurface, field_color, game_frame, main_light}
#endif
#endif
#import botw::clouds::CloudParams

struct GrassSettings {
    // The game's grass wind, `gsys_environment` 32, 33, 57, 58, 59, 60
    // (grass/wind.rs): e32 = (strength, direction x z, swell clock), e33 =
    // (share of the previous direction w, previous direction, 1 − w), e57 =
    // both directions weighted, e58 = (swell max, min, spot phase, spot
    // shift), e59 and e60 the gust spots' directions.
    wind: array<vec4<f32>, 6>,
    // The material's swell: frequency and dispersion over the world
    // coefficient, the swell's scale, the world coefficient.
    swell: vec4<f32>,
    // `gsys_environment` 34, 35, 36: uv = xz·scale + offset of `grass_lie`,
    // `grass_mow` and `grass_mow_wide` (grass/interact.rs).
    maps: array<vec4<f32>, 3>,
    // Per tuft type (grass/lod.rs), metres at tan 25°: where tufts start
    // growing in, over how far, where the last shrinks away, over how far.
    lod: array<vec4<f32>, 2>,
    // Unused.
    flags: vec4<f32>,
    blade_shape: vec4<f32>,
}

@group(#{MATERIAL_BIND_GROUP}) @binding(100) var<uniform> settings: GrassSettings;
@group(#{MATERIAL_BIND_GROUP}) @binding(101) var cloud_shadow_map: texture_2d<f32>;
@group(#{MATERIAL_BIND_GROUP}) @binding(102) var cloud_shadow_sampler: sampler;
@group(#{MATERIAL_BIND_GROUP}) @binding(103) var<uniform> clouds: CloudParams;
@group(#{MATERIAL_BIND_GROUP}) @binding(104) var look_texture: texture_2d<f32>;
@group(#{MATERIAL_BIND_GROUP}) @binding(105) var tuft: texture_2d<f32>;
@group(#{MATERIAL_BIND_GROUP}) @binding(106) var tuft_sampler: sampler;
// The game's `grass_wind_swell` (grass/wind.rs).
@group(#{MATERIAL_BIND_GROUP}) @binding(107) var swell_texture: texture_2d<f32>;
@group(#{MATERIAL_BIND_GROUP}) @binding(108) var swell_sampler: sampler;
// The game's `grass_mow_wide` (1 not mown) and `grass_lie` (0.5 upright)
// around the camera (grass/interact.rs).
@group(#{MATERIAL_BIND_GROUP}) @binding(109) var mow_wide_texture: texture_2d<f32>;
@group(#{MATERIAL_BIND_GROUP}) @binding(110) var mow_wide_sampler: sampler;
@group(#{MATERIAL_BIND_GROUP}) @binding(111) var lie_texture: texture_2d<f32>;
@group(#{MATERIAL_BIND_GROUP}) @binding(112) var lie_sampler: sampler;
// The environment's mean brightness, once a frame (deferred_light.rs).
@group(#{MATERIAL_BIND_GROUP}) @binding(113) var cube_means: texture_2d<f32>;

// The map's usual grass colour, the reference its colour shifts from (as
// on the blades, `grass.wgsl`).
const MAP_GREEN: vec3<f32> = vec3<f32>(0.0941, 0.204, 0.0314);
// The tuft's base colour where the grass is not mown (the vertex shader's
// `Sem2`).
const TUFT_GREEN: vec3<f32> = vec3<f32>(0.09, 0.15, 0.04);
// tan(20°/2) and tan 25°: the least half-angle tangent of the grass
// distances and the one the table is made for.
const MIN_K: f32 = 0.17632698;
const REFERENCE_K: f32 = 0.46631;
const TAU: f32 = 6.2831853;

// The swell under a tuft's root along one of the wind's directions.
fn swell_along(direction: vec2<f32>, root: vec2<f32>) -> f32 {
    let u = settings.swell.w * (settings.swell.x * settings.wind[0].w - dot(direction, root));
    return textureSampleLevel(swell_texture, swell_sampler, vec2<f32>(u, settings.wind[0].x), 0.0).x;
}

// Two saw waves rolling along the gust spots' directions (e59, e60 against
// e58.w), each blended from the previous direction to the current.
fn gust_saw(spots: vec4<f32>, root: vec2<f32>) -> f32 {
    let shift = settings.wind[3].w;
    return mix(fract(dot(spots.xy, root) - shift), fract(dot(spots.zw, root) - shift), settings.wind[1].x);
}

fn gust_wave(direction: vec2<f32>, root: vec2<f32>) -> f32 {
    let a = TAU * 3.0 * fract(0.0212766 * dot(direction, root)) - settings.wind[3].z;
    return sin(a) + sin(a * 5.0 / 3.0);
}

// The game's gust (the tuft shader's `Sem4.w`, VS `9fb39f15a611f4ec`):
// spots of the two saws squared, under a wave 47 m long, rolling with the
// wind; none within 15 m of the camera, full beyond 25 m, as strong as the
// wind and the grass there. `amount` the grass amount, `mown` its mowing.
fn tuft_gust(root: vec3<f32>, amount: f32, mown: f32, to_light: vec3<f32>) -> f32 {
    let e32 = settings.wind[0];
    let spot = gust_saw(settings.wind[4], root.xz) * gust_saw(settings.wind[5], root.xz);
    let wave = 0.5 * mix(gust_wave(e32.yz, root.xz), gust_wave(settings.wind[1].yz, root.xz), settings.wind[1].x);
    let near = saturate(0.1 * length(root - view.world_position) - 1.5);
    let gust = 0.8 * saturate(1.25 * e32.x * amount * mown * spot * spot * wave * near);
    // (Only a light straight along ±x turns it off.)
    return gust * saturate(200.0 - 200.0 * abs(to_light.x));
}

struct DeformedTuft {
    position: vec3<f32>,
    normal: vec3<f32>,
    uv: vec2<f32>,
    uv_b: vec2<f32>,
    slope: f32,
}

// Shared card deformation for the forward/prepass and live G-buffer paths.
fn deform_tuft(base: vec3<f32>, ground: vec3<f32>, uv: vec2<f32>, uv_b: vec2<f32>, color: vec4<f32>) -> DeformedTuft {
    let along = 1.0 - uv.y;
    let distance = length(base - view.world_position);
    let lod = settings.lod[select(0u, 1u, color.a >= 0.5)] *
        (REFERENCE_K / max(MIN_K, 1.0 / view.clip_from_view[1][1]));
    let keep = saturate((lod.z - distance) / lod.w) * saturate((distance - lod.x) / lod.y);
    let wide = textureSampleLevel(mow_wide_texture, mow_wide_sampler,
        base.xz * settings.maps[2].xy + settings.maps[2].zw, 0.0);
    let standing = 0.5 + 0.5 * wide.w;
    let mown = standing * wide.y * clamp(wide.x, 0.35, 1.35);
    let lie_uv = base.xz * settings.maps[0].xy + settings.maps[0].zw;
    let pressed = textureSampleLevel(lie_texture, lie_sampler, lie_uv, 0.0).xy;
    let lie_edge = saturate(5.0 - abs(10.0 * lie_uv - 5.0));
    let lie = vec2<f32>(2.0 * pressed.x - 1.0, 1.0 - 2.0 * pressed.y) *
        standing * lie_edge.x * lie_edge.y;
    // `clouds.sun` is the direction toward the sun; the shader's light
    // vector points from the tuft toward the sun, hence the negation.
    let to_light = -normalize(clouds.sun.xyz);
    let gust = tuft_gust(base, uv_b.y, mown, to_light);
    let lift = 0.3 * uv_b.x * settings.swell.z;
    let a1 = 0.15 * gust + lift * swell_along(settings.wind[0].yz, base.xz);
    let a2 = 0.15 * gust + lift * swell_along(settings.wind[1].yz, base.xz);
    let bend = lie + settings.wind[2].xy * a1 + settings.wind[2].zw * a2;
    let size = keep * mown * uv_b.y;
    let h = along * uv_b.x * size;
    let position = base + h * normalize(ground + 2.0 * h * vec3<f32>(bend.x, 0.0, bend.y));
    let bent = ground + along * vec3<f32>(bend.x, 0.0, bend.y);
    // Match the original vertex Sem3 exactly: the gust pulls the normal
    // toward the sun direction before the fragment sheen blend.
    let normal = mix(bent, to_light, 0.1 * gust);
    return DeformedTuft(position, normal, vec2<f32>(uv.x, uv.y * size),
        vec2<f32>(0.0, gust), min(1000.0 * ground.y - 600.0, 1.0));
}

// Cross1/2 alpha test: Sem2.w times the texture's alpha.
fn outside_tuft(alpha: f32, slope: f32) -> bool {
    return alpha * slope < 0.5;
}

// The tuft's albedo as the game's G-buffer holds it.
fn tuft_albedo(map: vec3<f32>, tuft_green: f32) -> vec3<f32> {
    var shift = map - MAP_GREEN;
    var g = tuft_green;
    if shift.y < 0.0 {
        shift = vec3<f32>(shift.x * 1.15, shift.y * 0.95, shift.z);
        g = 0.1 * (g - 0.09) + 0.09;
    }
    return TUFT_GREEN + shift * saturate(min(8.0 * g - 0.08, 0.8));
}

// The tuft's normal as the game's G-buffer holds it.
fn tuft_normal(bent: vec3<f32>, to_camera: vec3<f32>, to_light: vec3<f32>, gust: f32, v: f32) -> vec3<f32> {
    let half_vector = normalize(to_camera + to_light);
    return normalize(mix(bent, half_vector, saturate(min(gust, 1.0 - 2.0 * v))));
}

#ifndef FIELD_GEOMETRY
@vertex
fn vertex(vertex: Vertex) -> VertexOutput {
    var out: VertexOutput;
    let world_from_local = mesh_functions::get_world_from_local(vertex.instance_index);
    let base = mesh_functions::mesh_position_local_to_world(world_from_local, vec4<f32>(vertex.position, 1.0)).xyz;
    let ground = mesh_functions::mesh_normal_local_to_world(vertex.normal, vertex.instance_index);
    let deformed = deform_tuft(base, ground, vertex.uv, vertex.uv_b, vertex.color);

    out.world_position = vec4<f32>(deformed.position, 1.0);
    out.position = position_world_to_clip(deformed.position);
#ifdef VERTEX_NORMALS
    out.world_normal = deformed.normal;
#endif

#ifdef VERTEX_UVS_A
    // The tuft sinks into the ground rather than shrinking: its texture's v
    // is scaled with its height (`Sem1.y = v·size`), so the top keeps its
    // scale and the rest is below the ground.
    out.uv = deformed.uv;
#endif
#ifdef VERTEX_UVS_B
    // The gust (y); x is unused.
    out.uv_b = deformed.uv_b;
#endif
#ifdef VERTEX_COLORS
    // The map's colour; in alpha the slope's cut (the game's `Sem2.w`):
    // tufts fade out of the alpha test where the ground's normal falls
    // below y 0.6 (the tuft's type is the vertex shader's only).
    out.color = vec4<f32>(vertex.color.rgb, deformed.slope);
#endif
#ifdef VERTEX_OUTPUT_INSTANCE_INDEX
    out.instance_index = vertex.instance_index;
#endif
    return out;
}

#ifdef PREPASS_PIPELINE
#ifdef PREPASS_FRAGMENT
@fragment
fn fragment(in: VertexOutput) -> FragmentOutput {
    if outside_tuft(textureSample(tuft, tuft_sampler, in.uv).a, in.color.a) {
        discard;
    }
    var out: FragmentOutput;
#ifdef NORMAL_PREPASS
    out.normal = vec4<f32>(normalize(in.world_normal) * 0.5 + 0.5, 1.0);
#endif
    return out;
}
#else
@fragment
fn fragment(in: VertexOutput) {
    if outside_tuft(textureSample(tuft, tuft_sampler, in.uv).a, in.color.a) {
        discard;
    }
}
#endif
#else

@fragment
fn fragment(in: VertexOutput, @builtin(front_facing) is_front: bool) -> FragmentOutput {
    let texel = textureSample(tuft, tuft_sampler, in.uv);
    if outside_tuft(texel.a, in.color.a) {
        discard;
    }
    var pbr_input = pbr_input_from_standard_material(in, is_front);
    let albedo = tuft_albedo(in.color.rgb, texel.g);
    pbr_input.material.base_color = vec4<f32>(albedo, 1.0);

    let world = in.world_position.xyz;
    let frame = game_frame(position_world_to_view(world), frag_coord_to_uv(in.position.xy));
    var surface: FieldSurface;
    surface.albedo = albedo;
    surface.N = normalize(in.world_normal);
    if in.uv_b.y > 0.0 {
        let to_light = main_light(pbr_input, frame.p.z).to_light;
        surface.N = tuft_normal(in.world_normal, pbr_input.V, to_light, in.uv_b.y, in.uv.y);
    }
    // Up to 0.3 over the upper half, in the G-buffer's 6 bits.
    surface.gloss = floor(19.125 * saturate(1.0 - 2.0 * in.uv.y)) / 63.0;
    surface.metal = 0.0;
    surface.flag = 0.0;
    surface.leaf = 0.0;
    surface.translucent = 0.0;
    let look = read_look_at(look_texture, world);
    let cover = sky_cover(look_texture, look, world);
    // Class-4 tufts inherit the field's weather scale before cloud shadowing.
    let shade = cloud_shadow(cloud_shadow_map, cloud_shadow_sampler, clouds, world);
    let sun_visibility = (1.0 - shade) * look.light[0].z;
    let rain = vec2<f32>(field_wetness_at(look_texture, look, world, cover, surface.N.y, surface.flag), look.weather[0].y);
    var lit = field_color(pbr_input, surface, frame, sun_visibility, 1.0, cover, cube_means, rain, look.weather[0].w);
    lit = apply_haze(look, lit, world, normalize(world - view.world_position));
    var out: FragmentOutput;
    out.color = main_pass_post_lighting_processing(pbr_input, vec4<f32>(lit, 1.0));
    return out;
}
#endif

#endif

#ifdef FIELD_GEOMETRY

// Live GrassCross cards use world-space chunk meshes (Transform::IDENTITY),
// so no instance translation is required. Keep the card mesh locations:
// position 0, normal 1, UV0 2, UV1 3, colour 7.
struct GeometryVertex {
    @invariant @builtin(position) position: vec4<f32>,
    @location(0) world_position: vec3<f32>,
    @location(1) world_normal: vec3<f32>,
    @location(2) uv: vec2<f32>,
    @location(3) uv_b: vec2<f32>,
    @location(5) color: vec4<f32>,
}

@vertex
fn gbuffer_vertex(
    @location(0) position: vec3<f32>,
    @location(1) normal: vec3<f32>,
    @location(2) uv: vec2<f32>,
    @location(3) uv_b: vec2<f32>,
    @location(5) color: vec4<f32>,
) -> GeometryVertex {
    let base = position;
    let ground = normalize(normal);
    let deformed = deform_tuft(base, ground, uv, uv_b, color);
    return GeometryVertex(view.clip_from_world * vec4<f32>(deformed.position, 1.0),
        deformed.position, deformed.normal, deformed.uv, deformed.uv_b,
        vec4<f32>(color.rgb, deformed.slope));
}

struct GeometryGBuffer {
    @location(0) classification: vec2<f32>,
    @location(1) albedo: vec4<f32>,
    @location(3) normal: vec4<f32>,
}

@fragment
fn gbuffer_fragment(in: GeometryVertex) -> GeometryGBuffer {
    let texel = textureSample(tuft, tuft_sampler, in.uv);
    if outside_tuft(texel.a, in.color.a) {
        discard;
    }
    let to_camera = normalize(view.world_position - in.world_position);
    // The geometry pass only has the sky's sun direction. Compare the
    // active field-light direction for twilight and night separately.
    let to_light = normalize(clouds.sun.xyz);
    let normal = select(in.world_normal,
        tuft_normal(in.world_normal, to_camera, to_light, in.uv_b.y, in.uv.y),
        in.uv_b.y > 0.0);
    let view_normal = (view.view_from_world * vec4<f32>(normalize(normal), 0.0)).xyz;
    let gloss = floor(19.125 * saturate(1.0 - 2.0 * in.uv.y));
    let albedo = tuft_albedo(in.color.rgb, texel.g);
    return GeometryGBuffer(
        vec2<f32>(f32(#{BOTW_FIELD_CLASS}) / 255.0, 0.0),
        vec4<f32>(albedo, 0.0),
        vec4<f32>(view_normal * 0.5 + vec3<f32>(0.5), gloss * 4.0 / 255.0),
    );
}
#endif
