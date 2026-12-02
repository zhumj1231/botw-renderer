#import bevy_core_pipeline::fullscreen_vertex_shader::FullscreenVertexOutput

@group(0) @binding(0) var source: texture_2d<f32>;
@group(0) @binding(1) var linear_sampler: sampler;
@group(0) @binding(2) var half_size_source: texture_2d<f32>;

fn read_source(uv: vec2<f32>) -> vec4<f32> {
    return textureSampleLevel(source, linear_sampler, uv, 0.0);
}

fn smooth_half(uv: vec2<f32>, axis: vec2<f32>, channel: u32) -> f32 {
    let offset = axis * 1.3636 / vec2<f32>(textureDimensions(source));
    let low = read_source(uv - offset)[channel];
    let center = read_source(uv)[channel];
    let high = read_source(uv + offset)[channel];
    return (6.0 * low + 5.0 * center + 6.0 * high) / 17.0;
}

fn smooth_quarter(uv: vec2<f32>, axis: vec2<f32>) -> f32 {
    let offset = axis / vec2<f32>(textureDimensions(half_size_source));
    return 0.5 * (read_source(uv - offset).r + read_source(uv + offset).r);
}

@fragment
fn half_x(in: FullscreenVertexOutput) -> @location(0) vec4<f32> {
    return vec4(smooth_half(in.uv, vec2(1.0, 0.0), 2u));
}

@fragment
fn half_y(in: FullscreenVertexOutput) -> @location(0) vec4<f32> {
    return vec4(smooth_half(in.uv, vec2(0.0, 1.0), 0u));
}

@fragment
fn downsample(in: FullscreenVertexOutput) -> @location(0) vec4<f32> {
    return vec4(read_source(in.uv).r);
}

@fragment
fn quarter_x(in: FullscreenVertexOutput) -> @location(0) vec4<f32> {
    return vec4(smooth_quarter(in.uv, vec2(1.0, 0.0)));
}

@fragment
fn quarter_y(in: FullscreenVertexOutput) -> @location(0) vec4<f32> {
    return vec4(smooth_quarter(in.uv, vec2(0.0, 1.0)));
}

@fragment
fn resolve(in: FullscreenVertexOutput) -> @location(0) vec4<f32> {
    let ao = read_source(in.uv).r;
    return vec4(0.0, 0.0, ao * ao, 0.0);
}
