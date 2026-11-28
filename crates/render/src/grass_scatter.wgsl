// Fixed-camera DrawCross geometry check. Positions and attributes come from
// the procedural fixture mesh built against baked terrain.

@group(#{MATERIAL_BIND_GROUP}) @binding(100) var atlas: texture_2d<f32>;
@group(#{MATERIAL_BIND_GROUP}) @binding(101) var atlas_sampler: sampler;

fn outside_card(uv: vec2<f32>, slope: f32) -> bool {
    return (textureSample(atlas, atlas_sampler, uv).a + 0.2) * slope < 0.5;
}

#ifdef BOTW_CROSS_GBUFFER
#import bevy_render::view::View

@group(0) @binding(0) var<uniform> view: View;

struct FieldVertex {
    @invariant @builtin(position) position: vec4<f32>,
    @location(0) normal: vec3<f32>,
    @location(1) color: vec4<f32>,
    @location(2) uv: vec2<f32>,
}

@vertex
fn gbuffer_vertex(
    @location(0) position: vec3<f32>,
    @location(1) normal: vec3<f32>,
    @location(2) color: vec4<f32>,
    @location(4) uv: vec2<f32>,
) -> FieldVertex {
    return FieldVertex(view.clip_from_world * vec4<f32>(position, 1.0), normal, color, uv);
}

struct FieldGBuffer {
    @location(0) classification: vec2<f32>,
    @location(1) albedo: vec4<f32>,
    @location(3) normal: vec4<f32>,
}

@fragment
fn gbuffer_fragment(in: FieldVertex) -> FieldGBuffer {
    if outside_card(in.uv, in.color.a) {
        discard;
    }
    let normal = (view.view_from_world * vec4<f32>(normalize(in.normal), 0.0)).xyz;
    let gloss = floor(19.125 * clamp(1.0 - 2.0 * in.uv.y, 0.0, 1.0));
    return FieldGBuffer(
        vec2<f32>(f32(#{BOTW_FIELD_CLASS}) / 255.0, 0.0),
        vec4<f32>(in.color.rgb, 0.0),
        vec4<f32>(normal * 0.5 + 0.5, gloss * 4.0 / 255.0),
    );
}
#else

#import bevy_pbr::view_transformations::position_world_to_clip

#import bevy_pbr::{
    forward_io::{Vertex, VertexOutput, FragmentOutput},
    pbr_fragment::pbr_input_from_standard_material,
    pbr_functions::{apply_pbr_lighting, main_pass_post_lighting_processing},
}
@vertex
fn vertex(input: Vertex) -> VertexOutput {
    var out: VertexOutput;
    // The fixture vertices are already in world space.
    out.world_position = vec4<f32>(input.position, 1.0);
    out.position = position_world_to_clip(input.position);
    out.uv = input.uv;
    out.color = input.color;
#ifdef VERTEX_NORMALS
    out.world_normal = input.normal;
#endif
#ifdef VERTEX_OUTPUT_INSTANCE_INDEX
    out.instance_index = input.instance_index;
#endif
    return out;
}

@fragment
fn fragment(in: VertexOutput, @builtin(front_facing) is_front: bool) -> FragmentOutput {
    if outside_card(in.uv, in.color.a) {
        discard;
    }
    var pbr_input = pbr_input_from_standard_material(in, is_front);
    pbr_input.material.base_color = vec4<f32>(in.color.rgb, 1.0);
    var out: FragmentOutput;
    // SI-GRS-11: fallback for inspecting the fixture outside the deferred view.
    out.color = main_pass_post_lighting_processing(pbr_input, apply_pbr_lighting(pbr_input));
    return out;
}
#endif
