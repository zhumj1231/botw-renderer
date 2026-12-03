#import bevy_render::view::View

@group(0) @binding(0) var<uniform> view: View;
@group(1) @binding(100) var atlas: texture_2d_array<f32>;
@group(1) @binding(101) var atlas_sampler: sampler;

struct Vertex {
    @invariant @builtin(position) position: vec4<f32>,
    @location(0) normal: vec3<f32>,
    @location(1) color: vec3<f32>,
    @location(2) uv: vec2<f32>,
    @location(3) @interpolate(flat) material: vec3<f32>,
}

@vertex
fn gbuffer_vertex(
    @location(0) position: vec3<f32>,
    @location(1) normal: vec3<f32>,
    @location(2) color: vec4<f32>,
    @location(4) uv: vec2<f32>,
    @location(5) material: vec4<f32>,
) -> Vertex {
    let n = (view.view_from_world * vec4<f32>(normal, 0.0)).xyz;
    return Vertex(view.clip_from_world * vec4<f32>(position, 1.0), n, color.rgb, uv, material.xyz);
}

struct GBuffer {
    @location(0) classification: vec2<f32>,
    @location(1) albedo: vec4<f32>,
    @location(3) normal: vec4<f32>,
}

@fragment
fn gbuffer_fragment(in: Vertex) -> GBuffer {
    let albedo = in.color * textureSample(atlas, atlas_sampler, in.uv, i32(in.material.x)).rgb;
    let luma = dot(albedo, vec3<f32>(0.298912, 0.586611, 0.114478));
    let gloss = floor(luma * in.material.z * 191.25);
    return GBuffer(
        vec2<f32>(f32(#{BOTW_FIELD_CLASS}) / 255.0, in.material.y),
        vec4<f32>(albedo, 0.0),
        vec4<f32>(in.normal * 0.5 + 0.5, (4.0 * gloss + 1.0) / 255.0),
    );
}
