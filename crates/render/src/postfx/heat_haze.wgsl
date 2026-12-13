// Native Wii U BotW Heat Haze Mirage (kagerou) post-process pass.
// Decoded from Gerudo Desert frame64666.rdc EID 7753 -> 7761 -> 7772 (v208):
// runs after half-res particles and immediately before 4-layer Bloom.
//
// - Distance ramp from linear depth (0..25000 m):
//     w = saturate(d * 87.716324 - 0.049658)   (14.15 m start -> 299.2 m full)
// - Aspect-corrected 8x8 tiled upward-scrolling 32x32 2-channel distortion map:
//     n = sample(distort, wave_uv).xy - 0.5
//     offset = vec2(n.x * aspect * 0.002, n.y * 0.002) * w
// - Distance-ramped soft optical blur via mip 0/1 trilinear blend:
//     lod = log2(1.0 + 0.624505 * w)           (0.0 -> +0.70 mip)

#import bevy_core_pipeline::fullscreen_vertex_shader::FullscreenVertexOutput

struct HeatHazeUniform {
    // x: strength (0..1), y: scroll_y, z: aspect (w/h), w: near_plane (m)
    params: vec4<f32>,
}

@group(0) @binding(0) var scene_tex: texture_2d<f32>;
@group(0) @binding(1) var scene_half: texture_2d<f32>;
@group(0) @binding(2) var depth_tex: texture_depth_2d;
@group(0) @binding(3) var distort_tex: texture_2d<f32>;
@group(0) @binding(4) var clamp_sampler: sampler;
@group(0) @binding(5) var repeat_sampler: sampler;
@group(0) @binding(6) var<uniform> hh: HeatHazeUniform;

const DEPTH_SCALE: f32 = 87.716324;
const DEPTH_BIAS: f32 = -0.049658;
const BLUR_FACTOR_MINUS_ONE: f32 = 0.624505;
const DISTORT_AMP: f32 = 0.002;
const FAR_PLANE: f32 = 25000.0;

@fragment
fn fragment(in: FullscreenVertexOutput) -> @location(0) vec4<f32> {
    let strength = hh.params.x;
    let scroll_y = hh.params.y;
    let aspect = hh.params.z;
    let near_m = hh.params.w;

    let dim = vec2<i32>(textureDimensions(depth_tex));
    let px = clamp(vec2<i32>(in.uv * vec2<f32>(dim)), vec2<i32>(0), dim - vec2<i32>(1));
    let z_rev = textureLoad(depth_tex, px, 0);
    // Reversed-Z perspective linear distance in metres (clamped to far plane).
    let d_m = select(FAR_PLANE, min(near_m / max(z_rev, 1e-6), FAR_PLANE), z_rev > 1e-6);
    let d_norm = d_m / FAR_PLANE;
    let w = saturate(d_norm * DEPTH_SCALE + DEPTH_BIAS) * strength;

    let centered = vec2<f32>((in.uv.x - 0.5) * aspect, in.uv.y - 0.5);
    let wave_uv = vec2<f32>(centered.x * 8.0, centered.y * 8.0 + scroll_y);
    let n = textureSample(distort_tex, repeat_sampler, wave_uv).xy - vec2<f32>(0.5);
    let offset = vec2<f32>(n.x * (aspect * DISTORT_AMP), n.y * DISTORT_AMP) * w;
    let uv_d = saturate(in.uv + offset);

    let lod = clamp(log2(max(1.0, 1.0 + BLUR_FACTOR_MINUS_ONE * w)), 0.0, 1.0);
    let c0 = textureSample(scene_tex, clamp_sampler, uv_d).rgb;
    let c1 = textureSample(scene_half, clamp_sampler, uv_d).rgb;
    return vec4<f32>(mix(c0, c1, lod), 1.0);
}
