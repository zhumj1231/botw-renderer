@group(0) @binding(0) var source: texture_cube<f32>;
@group(0) @binding(1) var linear_sampler: sampler;
@group(0) @binding(2) var output_image: texture_storage_2d_array<rgba16float, write>;

fn ray(face: u32, uv: vec2<f32>) -> vec3<f32> {
    let u = uv.x;
    let v = uv.y;
    switch face {
        case 0u: { return vec3(1.0, -v, -u); }
        case 1u: { return vec3(-1.0, -v, u); }
        case 2u: { return vec3(u, 1.0, v); }
        case 3u: { return vec3(u, -1.0, -v); }
        case 4u: { return vec3(u, -v, 1.0); }
        default: { return vec3(-u, -v, -1.0); }
    }
}
fn rotate(q: vec3<f32>, w: f32, v: vec3<f32>) -> vec3<f32> {
    let t = 2.0 * cross(q, v);
    return v + w * t + cross(q, t);
}

// Match the unsigned packed target used between the native filter
// passes. RGBA16F storage can represent these truncated values exactly.
fn stage_precision(rgb: vec3<f32>) -> vec3<f32> {
    let v = clamp(rgb, vec3(0.0), vec3(65024.0, 65024.0, 64512.0));
    let quantum = vec3(0.00000095367431640625, 0.00000095367431640625, 0.0000019073486328125);
    let subnormal = floor(v / quantum) * quantum;
    let mantissa_mask = vec3<u32>(0xfffe0000u, 0xfffe0000u, 0xfffc0000u);
    let normal = bitcast<vec3<f32>>(bitcast<vec3<u32>>(v) & mantissa_mask);
    return select(subnormal, normal, v >= vec3(0.00006103515625));
}
@compute @workgroup_size(8, 8, 1)
fn filter_cube_faces(@builtin(global_invocation_id) id: vec3<u32>) {
    let size = textureDimensions(output_image);
    if any(id.xy >= size) || id.z >= 6u {
        return;
    }
    let input_width = textureDimensions(source, 0).x;
    let uv = (vec2<f32>(id.xy) + vec2(0.5)) * (2.0 / f32(size.x)) - vec2(1.0);
    var value = vec4<f32>(0.0);
    if input_width == 4u * size.x {
        // The viewer captures 256-square faces. Seed the 64-square chain
        // with a box average of four 2x2 bilinear footprints per output.
        let delta = 0.5 / f32(size.x);
        for (var y = 0u; y < 2u; y++) {
            for (var x = 0u; x < 2u; x++) {
                let offset = vec2(select(-delta, delta, x == 1u), select(-delta, delta, y == 1u));
                value += 0.25 * textureSampleLevel(source, linear_sampler, ray(id.z, uv + offset), 0.0);
            }
        }
    } else {
        let a = ray(id.z, vec2(0.0));
        let b = normalize(ray(id.z, uv));
        let w = sqrt(max((1.0 + dot(a, b)) * 0.5, 1e-8));
        let q = cross(a, b) / (2.0 * w);
        let tangent = rotate(q, w, ray(id.z, vec2(0.0, 1.0)) - a);
        let angle = 1.5707963267948966 / f32(input_width);
        let d0 = tan(angle * 0.6);
        let d1 = tan(angle * 2.1428);
        value = (25.0 * textureSampleLevel(source, linear_sampler, b + d0 * tangent, 0.0)
            + 7.0 * textureSampleLevel(source, linear_sampler, b + d1 * tangent, 0.0)
            + 25.0 * textureSampleLevel(source, linear_sampler, b - d0 * tangent, 0.0)
            + 7.0 * textureSampleLevel(source, linear_sampler, b - d1 * tangent, 0.0)) / 64.0;
    }
    textureStore(output_image, vec2<i32>(id.xy), i32(id.z), vec4(stage_precision(value.rgb), value.a));
}
