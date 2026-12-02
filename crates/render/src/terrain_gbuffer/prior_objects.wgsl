#import bevy_render::view::View

@group(0) @binding(0) var<uniform> view: View;
@group(1) @binding(0) var albedo: texture_2d<f32>;
@group(1) @binding(1) var albedo_sampler: sampler;

struct VertexOut {
    @builtin(position) position: vec4<f32>,
    @location(0) uv: vec2<f32>,
    @location(1) normal: vec3<f32>,
    @location(2) eye_depth: f32,
    @location(3) tint: vec4<f32>,
    @location(4) gloss: f32,
};

@vertex
fn vertex(@location(0) position: vec3<f32>, @location(1) normal: vec3<f32>,
    @location(2) uv: vec2<f32>, @location(3) m0: vec4<f32>,
    @location(4) m1: vec4<f32>, @location(5) m2: vec4<f32>,
    @location(6) m3: vec4<f32>, @location(7) n0: vec4<f32>,
    @location(8) n1: vec4<f32>, @location(9) n2: vec4<f32>,
    @location(10) tint: vec4<f32>) -> VertexOut {
    let world = mat4x4<f32>(m0, m1, m2, m3) * vec4(position, 1.0);
    var out: VertexOut;
    out.position = view.clip_from_world * world;
    out.uv = uv;
    out.normal = (view.view_from_world * vec4(normalize(mat3x3<f32>(n0.xyz, n1.xyz, n2.xyz) * normal), 0.0)).xyz;
    out.eye_depth = -(view.view_from_world * world).z;
    out.tint = tint;
    out.gloss = n0.w;
    return out;
}

struct Output {
    @location(0) albedo: vec4<f32>,
    @location(1) normal: vec4<f32>,
    @location(2) eye_depth: f32,
};

@fragment
fn fragment(in: VertexOut) -> Output {
    let color = textureSample(albedo, albedo_sampler, in.uv).rgb * in.tint.rgb;
    let gloss = (4.0 * floor(in.gloss * 63.75) + 1.0) / 255.0;
    return Output(
        vec4(color, in.tint.a),
        vec4(normalize(in.normal) * 0.5 + vec3(0.5), gloss),
        max(in.eye_depth, 0.0),
    );
}
