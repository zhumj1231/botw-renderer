// SI-GRS-12: procedural turf preview. The material has no fragment texture.
#import bevy_render::view::View

@group(0) @binding(0) var<uniform> view: View;
@group(1) @binding(100) var<uniform> wind: vec4<f32>;

struct Vertex {
    @invariant @builtin(position) position: vec4<f32>,
    @location(0) normal: vec3<f32>,
    @location(1) color: vec4<f32>,
}

@vertex
fn gbuffer_vertex(
    @location(0) root: vec3<f32>,
    @location(1) normal: vec3<f32>,
    @location(2) color: vec4<f32>,
    @location(4) blade: vec2<f32>,
) -> Vertex {
    let phase = dot(root.xz, wind.yz) * 0.22 + (9.0 * wind.w + blade.y) * 6.2831853;
    let lean = wind.yz * (1.0 + 0.1 * wind.x * sin(phase));
    let axis = normalize(vec3<f32>(lean.x, 1.0, lean.y));
    let position = root + blade.x * axis;
    return Vertex(view.clip_from_world * vec4<f32>(position, 1.0), normal, color);
}

struct GBuffer {
    @location(0) classification: vec2<f32>,
    @location(1) albedo: vec4<f32>,
    @location(3) normal: vec4<f32>,
}

@fragment
fn gbuffer_fragment(in: Vertex) -> GBuffer {
    let normal = (view.view_from_world * vec4<f32>(normalize(in.normal), 0.0)).xyz;
    return GBuffer(
        vec2<f32>(f32(#{BOTW_FIELD_CLASS}) / 255.0, 0.0),
        vec4<f32>(in.color.rgb, 0.0),
        vec4<f32>(normal * 0.5 + 0.5, 0.0),
    );
}
