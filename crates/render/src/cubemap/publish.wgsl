@group(0) @binding(0) var incoming: texture_2d<f32>;

@fragment
fn publish(@builtin(position) position: vec4<f32>) -> @location(0) vec4<f32> {
    return textureLoad(incoming, vec2<i32>(position.xy), 0);
}
