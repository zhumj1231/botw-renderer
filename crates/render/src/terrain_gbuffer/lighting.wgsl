#import bevy_pbr::{
    mesh_view_bindings::{view, lights},
    mesh_view_types::DIRECTIONAL_LIGHT_FLAGS_SHADOWS_ENABLED_BIT,
    shadows::{get_cascade_index, world_to_directional_light_local},
    shadow_sampling::sample_shadow_map_hardware,
    mesh_types::MESH_FLAGS_SHADOW_RECEIVER_BIT,
    pbr_functions::main_pass_post_lighting_processing,
    pbr_types::{PbrInput, pbr_input_new, STANDARD_MATERIAL_FLAGS_FOG_ENABLED_BIT},
    view_transformations::{direction_view_to_world, direction_world_to_view, position_ndc_to_view, position_ndc_to_world},
}
#import botw::clouds::{CloudParams, cloud_shadow}
#import botw::look::{read_look, read_look_at, sky_cover, field_wetness_at, haze_terms}
#ifdef FIELD_HEIGHT_FOG_MIP1
#import botw::look::authored_height_fog_look
#endif
#import botw::deferred_light::{
    FieldSurface, Frame, MainLight, field_footprint, field_ssao, ssao_sample_z, game_frame, scene_depth,
    main_light_source, receives_main_shadow, field_surface_shadow, field_shadow_depth, field_shadow_range, four_shadow_comparisons, four_shadow_comparisons_with_offset,
    wet_field, sky_visibility, field_ambient_at, field_ambient_radiance, field_ambient, field_compose, field_compose_component,
}
#import botw::normal_map::{expand_receiver_normal, expand_receiver_bits}

@group(2) @binding(0) var albedo: texture_2d<f32>;
@group(2) @binding(1) var normals: texture_2d<f32>;
@group(2) @binding(2) var look_texture: texture_2d<f32>;
@group(2) @binding(3) var ssao_noise: texture_2d<f32>;
@group(2) @binding(4) var cube_means: texture_2d<f32>;
@group(2) @binding(5) var cloud_shadow_map: texture_2d<f32>;
@group(2) @binding(6) var cloud_shadow_sampler: sampler;
@group(2) @binding(7) var<uniform> clouds: CloudParams;
@group(2) @binding(8) var half_shadow: texture_2d<f32>;
@group(2) @binding(9) var half_fog: texture_2d<f32>;
@group(2) @binding(10) var half_diffuse: texture_2d<f32>;
#ifdef FIELD_LOCAL_LIGHT_SECONDARY
@group(2) @binding(21) var half_local_light_secondary: texture_2d<f32>;
#endif
@group(2) @binding(11) var half_guides: texture_2d<f32>;
@group(2) @binding(13) var half_expand: texture_2d<f32>;
@group(2) @binding(14) var scene_normals: texture_2d<f32>;
@group(2) @binding(15) var solar_irradiation: texture_2d<f32>;
@group(2) @binding(16) var solar_sampler: sampler;

struct FieldPixel {
    pbr: PbrInput,
    frame: Frame,
    surface: FieldSurface,
    normal_guide: f32,
}

fn field_pixel(uv: vec2<f32>) -> FieldPixel {
    let size = vec2<f32>(textureDimensions(normals));
    let texel = clamp(vec2<i32>(uv * size), vec2(0), vec2<i32>(size) - vec2(1));
    let ndc = vec3(uv.x * 2.0 - 1.0, 1.0 - 2.0 * uv.y, max(scene_depth(uv), 1e-6));
    let normal = textureLoad(normals, texel, 0);
    let material = textureLoad(albedo, texel, 0);
    let bits = u32(round(normal.a * 255.0));
    var surface: FieldSurface;
    surface.albedo = material.rgb;
    surface.N = normalize(direction_view_to_world(normal.rgb * 2.0 - 1.0));
    surface.gloss = f32(bits >> 2u) / 63.75;
    surface.metal = f32(u32(round(material.a * 255.0)) >> 2u) / 63.0;
    surface.flag = f32(bits & 1u);

    var pbr = pbr_input_new();
    pbr.frag_coord = vec4(uv * size, ndc.z, 1.0);
    pbr.world_position = vec4(position_ndc_to_world(ndc), 1.0);
    pbr.V = normalize(view.world_position - pbr.world_position.xyz);
    // SI-GBUF-03: the G-buffer carries the mapped normal, which also biases Bevy's shadow query here.
    pbr.world_normal = surface.N;
    pbr.N = surface.N;
    pbr.flags = MESH_FLAGS_SHADOW_RECEIVER_BIT;
    pbr.material.flags |= STANDARD_MATERIAL_FLAGS_FOG_ENABLED_BIT;
    let guide = dot(normal.rgb, vec3(1.0 / 3.0));
    return FieldPixel(pbr, game_frame(position_ndc_to_view(ndc), uv), surface, guide);
}

fn object_pixel(uv: vec2<f32>) -> FieldPixel {
    let size = vec2<i32>(textureDimensions(scene_normals));
    let texel = clamp(vec2<i32>(uv * vec2<f32>(size)), vec2(0), size - vec2(1));
    let normal = normalize(textureLoad(scene_normals, texel, 0).rgb * 2.0 - 1.0);
    let ndc = vec3(uv.x * 2.0 - 1.0, 1.0 - 2.0 * uv.y, max(scene_depth(uv), 1e-6));
    var pbr = pbr_input_new();
    pbr.world_position = vec4(position_ndc_to_world(ndc), 1.0);
    pbr.V = normalize(view.world_position - pbr.world_position.xyz);
    pbr.world_normal = normal;
    pbr.flags = MESH_FLAGS_SHADOW_RECEIVER_BIT;
    var surface: FieldSurface;
    surface.N = normal;
    surface.flag = 1.0;
    let view_normal = direction_world_to_view(normal) * 0.5 + 0.5;
    return FieldPixel(pbr, game_frame(position_ndc_to_view(ndc), uv), surface, dot(view_normal, vec3(1.0 / 3.0)));
}

struct PreShading {
    @location(0) shadow: vec4<f32>,
    @location(1) fog: vec4<f32>,
    @location(2) diffuse: vec4<f32>,
#ifdef FIELD_AMBIENT_AUDIT
    @location(3) ambient_audit: vec4<f32>,
#endif
    @location(4) guides: vec2<f32>,
}

struct FieldVertexOutput {
    @invariant @builtin(position) position: vec4<f32>,
    @location(0) uv: vec2<f32>,
    @location(1) @interpolate(flat) code: u32,
}

@vertex
fn field_vertex(@builtin(vertex_index) vertex: u32, @builtin(instance_index) code: u32) -> FieldVertexOutput {
    let uv = vec2<f32>(f32(vertex >> 1u), f32(vertex & 1u)) * 2.0;
    let xy = uv * vec2(2.0, -2.0) + vec2(-1.0, 1.0);
    return FieldVertexOutput(vec4(xy, f32(code) / 255.0, 1.0), uv, code);
}

struct LocalLightTest {
    @location(0) layer0: vec4<f32>,
    @location(1) layer1: vec4<f32>,
}

@fragment
fn local_light_test(in: FieldVertexOutput) -> LocalLightTest {
    // SI-LGT-LPP-TEST: fixed additive inputs for attachment readback.
    return LocalLightTest(vec4(0.125, 0.0625, 0.03125, 0.0), vec4(0.0, 0.125, 0.25, 0.0));
}

struct LocalLightParams {
    light_world: vec4<f32>,
    gate_params: vec4<f32>,
    lower: vec4<f32>,
    upper: vec4<f32>,
    color_radius: vec4<f32>,
    lookup_transform: vec4<f32>,
    lookup_tail: vec4<f32>,
    screen_attenuation: vec4<f32>,
}

@group(2) @binding(17) var<uniform> local_light: LocalLightParams;
@group(2) @binding(18) var ray_cube: texture_cube<f32>;
@group(2) @binding(19) var sphere_lut: texture_2d<f32>;
@group(2) @binding(20) var local_light_sampler: sampler;

fn sphere_specular(view_position: vec3<f32>, N: vec3<f32>, delta: vec3<f32>,
                  inv_distance: f32, ratio: f32, rough: f32, falloff: f32) -> f32 {
    let V = normalize(-view_position);
    let reflected = reflect(-V, N);
    let offset = delta - dot(delta, reflected) * reflected;
    let radius = local_light.color_radius.w;
    let L = normalize(offset * (radius / max(radius, length(offset))) - delta);
    let H = normalize(V + L);
    let nv = saturate(dot(N, V));
    let nl = saturate(dot(N, L));
    let nh = saturate(dot(N, H));
    let vh = saturate(dot(V, H));
    let redistributed = rough / saturate(rough + ratio / 3.0);
    let visibility_roughness = 0.5 + 0.5 * rough;
    let k = 0.5 * visibility_roughness * visibility_roughness;
    let visibility = 1.0 / ((nv * (1.0 - k) + k) * (nl * (1.0 - k) + k));
    let alpha = saturate(rough * rough + 0.05);
    let alpha2 = alpha * alpha;
    let denom = 1.0 + (alpha2 - 1.0) * nh * nh;
    let distribution = (alpha2 * 0.31830987334251404) / (denom * denom);
    let fresnel = 0.04 + 0.96 * pow(1.0 - vh, 5.0);
    let ray = view_position.xy / view_position.z;
    let screen_delta = ray - local_light.screen_attenuation.xy;
    let screen_fade = saturate(1.0 - local_light.screen_attenuation.z * dot(screen_delta, screen_delta));
    let vertical = mix(falloff, 1.0, saturate(delta.z * inv_distance));
    return redistributed * redistributed * ratio * ratio * nl * 0.25 *
           visibility * distribution * fresnel * screen_fade * vertical;
}

@fragment
fn local_light_fixture(in: FieldVertexOutput) -> LocalLightTest {
    let uv = field_half_uv(in.position.xy);
    // The viewer keeps opaque object materials in the forward pass. Their
    // normal prepass supplies the receiver used by the shared Diffuse target.
    let object_receiver = in.code == 5u;
    var pixel: FieldPixel;
    if object_receiver {
        pixel = object_pixel(uv);
    } else {
        pixel = field_pixel(uv);
    }
    let receiver = pixel.pbr.world_position.xyz;
    let world_delta = receiver - local_light.light_world.xyz;
    let delta = direction_world_to_view(world_delta);
    let N = direction_world_to_view(pixel.surface.N);
    let dsq = max(dot(delta, delta), 0.001);
    let inv_distance = inverseSqrt(dsq);
    let ratio = min(local_light.color_radius.w * inv_distance, 1.0);

    let size = vec2<i32>(textureDimensions(normals));
    let texel = clamp(vec2<i32>(uv * vec2<f32>(size)), vec2(0), size - vec2(1));
    let encoded_normal = textureLoad(normals, texel, 0);
    let flags = select(u32(round(encoded_normal.a * 255.0)), 1u, object_receiver);
    let lookup = local_light.lookup_transform;
    let cosine = clamp(dot(N, -delta * inv_distance), -1.0, 1.0);
    let mapped = cosine * lookup.z + lookup.w;
    let lookup_uv = vec2(
        lookup.x / ratio + lookup.y,
        select(mapped, max(mapped, 0.0) * mapped * mapped, (flags & 2u) != 0u),
    );
    var weight = textureSampleLevel(sphere_lut, local_light_sampler, lookup_uv, 0.0).r;
    if lookup_uv.x > local_light.lookup_tail.x {
        weight *= (ratio * ratio) * local_light.lookup_tail.y;
    }

    let bounds = vec3(1.0) - max(
        clamp(local_light.lower.xyz - receiver, vec3(0.0), vec3(1.0)),
        clamp(receiver - local_light.upper.xyz, vec3(0.0), vec3(1.0)),
    );
    let cube_dir = select(world_delta, vec3(1.0, 0.0, 0.0), all(world_delta == vec3(0.0)));
    let cube = textureSampleLevel(ray_cube, local_light_sampler, cube_dir, 0.0).r;
    let raycheck = select(cube, 100.0, cube > 0.98);
    let parameters = local_light.gate_params;
    let ray_gate = clamp((parameters.z * raycheck + 4.0) * 0.5 - sqrt(dsq) * 0.5, 0.0, 1.0);
    let gate = 1.0 + parameters.w * (((ray_gate * bounds.x) * bounds.y) * bounds.z - 1.0);
    let radial = clamp(dsq * parameters.y, 0.0, 1.0);
    let fade = 1.0 - radial * radial;
    let falloff = fade * fade;
    let primary = local_light.color_radius.rgb * weight;
    let rgb = gate * (falloff * (primary * 0.31830987334251404));
    // Normal prepass does not carry the forward material's gloss.
    var secondary = vec3(0.0);
    if !object_receiver {
        let specular = sphere_specular(pixel.frame.p, N, delta, inv_distance, ratio,
                                       1.0 - encoded_normal.a, falloff);
        secondary = local_light.color_radius.rgb * (gate * specular);
    }
    return LocalLightTest(vec4(min(rgb, vec3(32.0)), 0.0),
                          vec4(min(secondary, vec3(32.0)), 0.0));
}

fn weather_scaled_visibility(visibility: f32) -> f32 {
    // Wii U PS 128 applies depth_shadow_scale after the dynamic/baked blend.
    // The outdoor weather update feeds the same ratio to LightAnalyzer.
    return saturate(visibility * read_look(look_texture).light[0].z);
}

fn field_visibility(pixel: FieldPixel, light: MainLight) -> vec4<f32> {
    let pbr = pixel.pbr;
    let ao = field_ssao(pixel.frame, ssao_noise, light.index);
    let sun = field_surface_shadow(light, pbr, pixel.frame.p.z);
    // Expand.x is sun visibility, .z is SSAO, and .w is neutral for terrain.
    return vec4(weather_scaled_visibility(sun), 0.0, ao, 1.0);
}

fn shade_field(pixel: FieldPixel, visibility: vec4<f32>) -> PreShading {
    let pbr = pixel.pbr;
    let point = pbr.world_position.xyz;
    let z = -pixel.frame.p.z;
    let look = read_look_at(look_texture, point);
    let cover = sky_cover(look_texture, look, point);
    let surface = pixel.surface;
    // The rainy pre-shading variant writes wetness to Shadow.y. Only
    // composition changes the normal and gloss.
    let wetness = field_wetness_at(look_texture, look, point, cover, surface.N.y, surface.flag);
    let open = sky_visibility(cover, point.y, surface.N.y, surface.flag, z);
    let shade = 1.0 - cloud_shadow(cloud_shadow_map, cloud_shadow_sampler, clouds, point);
    let sun = shade * visibility.x;
    let ambient = field_ambient_at(surface, z, visibility.z, open, cube_means);
    var surface_look = look;
#ifdef FIELD_ADHOC_CAPTURE_4188
    // The reduced-cloud pass also reads Look. Use the measured terms only
    // for the deferred surface.
    surface_look.adhoc[0].w = 0.1620297;
    surface_look.adhoc[2].x = 0.7777424;
#endif
#ifdef FIELD_HEIGHT_FOG_MIP1
    surface_look = authored_height_fog_look(look_texture, surface_look, point);
#endif
#ifdef FIELD_NATIVE_HEIGHT_FOG_RANGE
    // The measured Tarrey field records use 20 to 160 metres of drop.
    surface_look.spare[1].x = 1.0 / 140.0;
    surface_look.spare[1].y = 20.0;
#endif
    let haze = haze_terms(surface_look, point, -pbr.V);
    return PreShading(vec4(sun, wetness, haze.transmission, open), vec4(haze.scattering, 0.0),
        vec4(ambient, 0.0),
#ifdef FIELD_AMBIENT_AUDIT
        vec4(field_ambient_radiance(surface), field_ambient(cube_means).scale),
#endif
        vec2(z, round(clamp(pixel.normal_guide, 0.0, 1.0) * 255.0) / 255.0));
}

fn field_half_size() -> vec2<f32> {
    return vec2<f32>(max(textureDimensions(normals) / 2u, vec2(1u)));
}

fn field_half_uv(position: vec2<f32>) -> vec2<f32> {
#ifdef FIELD_UPPER_LEFT
    // The Wii U field depth and R8 normal guide select the upper-left full-resolution texel.
    return (2.0 * floor(position) + 0.5) / vec2<f32>(textureDimensions(normals));
#else
    return position / field_half_size();
#endif
}

// Follow the full-resolution depth tap selected for this half-resolution pixel.
fn expand_view_position(uv: vec2<f32>, size: vec2<i32>) -> vec3<f32> {
    let texel = clamp(vec2<i32>(uv * vec2<f32>(size)), vec2(0), size - vec2(1));
    let center = (vec2<f32>(texel) + 0.5) / vec2<f32>(size);
    let ndc = vec3(center.x * 2.0 - 1.0, 1.0 - 2.0 * center.y, max(scene_depth(uv), 1e-6));
    return position_ndc_to_view(ndc);
}

fn expand_shadow(light: MainLight, uv: vec2<f32>, step: vec2<f32>, leaf: bool) -> f32 {
    let size = vec2<i32>(textureDimensions(scene_normals));
    let texel = clamp(vec2<i32>(uv * vec2<f32>(size)), vec2(0), size - vec2(1));
    let receiver = textureLoad(scene_normals, texel, 0);
    let bits = expand_receiver_bits(receiver);
    let N = direction_world_to_view(expand_receiver_normal(receiver));
    let P = expand_view_position(uv, size);
    let z = -P.z;
    let range = field_shadow_range(light.index);
    let fade_near = saturate(0.05 * (z - (range - 20.0)));
    var dynamic = 1.0;

    if fade_near < 1.0 && light.index < lights.n_directional_lights {
        let state = &lights.directional_lights[light.index];
        let cascade = get_cascade_index(light.index, P.z);
        if ((*state).flags & DIRECTIONAL_LIGHT_FLAGS_SHADOWS_ENABLED_BIT) != 0u &&
            cascade < (*state).num_cascades {
            let right = expand_view_position(uv + vec2(step.x, 0.0), size);
            let down = expand_view_position(uv + vec2(0.0, step.y), size);
            let cross_depth = cross(right - P, down - P);
            let G = cross_depth * inverseSqrt(max(dot(cross_depth, cross_depth), 1e-20));
            let M = normalize(1.5 * N - G);
            let D = direction_world_to_view(-light.to_light) * textureLoad(look_texture, vec2(0, 0), 0).y;
            let d = dot(M, D);
            let Q = (1.0 - d * d) * (M - d * D);
            let facing = -dot(N, D);
            var point = P;
            if leaf {
                point += f32(bits & 1u) * N;
                point += (0.0791 * f32((bits >> 1u) & 1u) * saturate(facing)) * Q;
            } else if facing >= 0.35 {
                point += (0.003 * (1.0 + z / view.clip_from_view[1][1])) * Q;
            }
            let world = view.world_from_view * vec4(point, 1.0);
            let coord = world_to_directional_light_local(light.index, cascade, world);
            if coord.w > 0.0 {
                let T = (f32(bits & 0x1cu) / 28.0) * (1.0 - f32((bits & 2u) >> 1u));
                let char_depth = min(1.0 - 0.00001, saturate(coord.z + 0.0015 + 0.05 * T));
                let depth = select(char_depth, field_shadow_depth(coord.z, cascade), leaf);
                let layer = i32((*state).depth_texture_base_index + cascade);
#ifdef FIELD_NATIVE_SHADOW_PCF
                var visibility = four_shadow_comparisons_with_offset(coord.xy, depth, layer, vec2(0.5 / 720.0));
#else
                var visibility = four_shadow_comparisons(coord.xy, depth, layer);
#endif
                if leaf && cascade > 0u && visibility < 1.0 {
                    let previous = world_to_directional_light_local(light.index, cascade - 1u, world);
                    if previous.w > 0.0 {
                        visibility *= sample_shadow_map_hardware(
                            previous.xy, field_shadow_depth(previous.z, cascade - 1u), layer - 1);
                    }
                }
                dynamic = mix(visibility, 1.0, fade_near);
            }
        }
    }

    if leaf {
        return dynamic;
    }
    let world = (view.world_from_view * vec4(P, 1.0)).xyz;
    return blend_baked_shadow(dynamic, world, z, range);
}

fn blend_baked_shadow(dynamic: f32, world: vec3<f32>, z: f32, range: f32) -> f32 {
    // The renderer uses scene material defaults: depth scale 1 and depth/world offsets 0.
    let fade_far = saturate(0.05 * (z - (range - 40.0)));
    if fade_far == 0.0 {
        return dynamic;
    }
    let map_uv = world.xz * vec2(0.0001, 0.000125) + 0.5;
    let weights = textureLoad(look_texture, vec2(28, 0), 0).rgb;
    let irradiance = textureSampleLevel(solar_irradiation, solar_sampler, map_uv, 0.0).rgb;
    let baked = dot(irradiance, weights);
    return mix(dynamic, baked * baked * baked * baked, fade_far);
}

// PS 128 reconstructs the geometry normal from the center, right and
// down samples of the half NLD. Its camera rays still use the half UVs.
fn field_expand_position(uv: vec2<f32>, half_size: vec2<f32>) -> vec3<f32> {
    let ray = vec2(2.0 * uv.x - 1.0, 1.0 - 2.0 * uv.y);
    let d = -ssao_sample_z(uv, half_size);
    return vec3(d * ray / vec2(view.clip_from_view[0][0], view.clip_from_view[1][1]), -d);
}

fn field_expand_visibility(pixel: FieldPixel, light: MainLight, half_size: vec2<f32>) -> vec4<f32> {
    let uv = pixel.frame.uv;
    let P = field_expand_position(uv, half_size);
    let z = -P.z;
    let range = field_shadow_range(light.index);
    var receiver = pixel.pbr;
    var point = P;
    if pixel.surface.flag != 0.0 && z < range && receives_main_shadow(light, receiver) {
        let step = 1.0 / half_size;
        let right = field_expand_position(uv + vec2(step.x, 0.0), half_size);
        let down = field_expand_position(uv + vec2(0.0, step.y), half_size);
        let geometric = cross(right - P, down - P);
        let G = geometric * inverseSqrt(max(dot(geometric, geometric), 1e-20));
        let N = direction_world_to_view(pixel.surface.N);
        let M = normalize(1.5 * N - G);
        let D = direction_world_to_view(-light.to_light) * textureLoad(look_texture, vec2(0, 0), 0).y;
        let d = dot(M, D);
        let facing = saturate(-dot(N, D));
        let scale = 0.0791 * (1.0 + 0.25 * z / view.clip_from_view[1][1]);
        point += scale * facing * (1.0 - d * d) * (M - d * D);
    }
    receiver.world_position = view.world_from_view * vec4(point, 1.0);
    // The point already includes the receiver displacement from PS 128.
    receiver.world_normal = vec3(0.0);
    let sun = field_surface_shadow(light, receiver, P.z);
    let world = (view.world_from_view * vec4(P, 1.0)).xyz;
    let visibility = blend_baked_shadow(sun, world, z, range);
    return vec4(weather_scaled_visibility(visibility), 0.0, field_ssao(pixel.frame, ssao_noise, light.index), 1.0);
}

@fragment
fn expand(in: FieldVertexOutput) -> @location(0) vec4<f32> {
    let half_size = field_half_size();
    let uv = field_half_uv(in.position.xy);
    if in.code == 0u {
        // Opaque materials without a supported class leave no visibility sample.
        return vec4(select(0.0, 1.0, scene_depth(uv) == 0.0));
    }
    let light = main_light_source();
    if in.code == 4u {
        return field_expand_visibility(field_pixel(uv), light, half_size);
    }
    if in.code == 5u {
        return field_expand_visibility(object_pixel(uv), light, half_size);
    }

    let leaf = in.code == 6u;
    let sun = expand_shadow(light, uv, 1.0 / half_size, leaf);
    let visibility = select(sun, weather_scaled_visibility(sun), leaf);
    // The independent forward foliage lane uses G as the leaf class marker.
#ifdef FIELD_FOLIAGE_EXPAND
    return vec4(visibility, select(0.0, 1.0, leaf), 1.0, 1.0);
#else
    return vec4(visibility, 0.0, 1.0, 1.0);
#endif
}

@fragment
fn preshade(in: FieldVertexOutput) -> PreShading {
    let xy = in.position.xy;
    let uv = field_half_uv(xy);
    let visibility = textureLoad(half_expand, vec2<i32>(xy), 0);
    if in.code == 5u {
        return shade_field(object_pixel(uv), visibility);
    }
    return shade_field(field_pixel(uv), visibility);
}

@fragment
fn compose(in: FieldVertexOutput) -> @location(0) vec4<f32> {
    let pixel = field_pixel(in.uv);
    let light = main_light_source();
    let footprint = field_footprint(pixel.frame, pixel.normal_guide, half_guides);
    let weights = footprint.weights;
    var shadow = vec4(0.0);
    var fog = vec3(0.0);
    var diffuse = vec3(0.0);
    var local_light_secondary = vec3(0.0);
    if any(weights > vec4(0.0)) {
        for (var i = 0u; i < 4u; i += 1u) {
            let at = footprint.taps[i];
            shadow += weights[i] * textureLoad(half_shadow, at, 0);
            fog += weights[i] * textureLoad(half_fog, at, 0).rgb;
            diffuse += weights[i] * textureLoad(half_diffuse, at, 0).rgb;
#ifdef FIELD_LOCAL_LIGHT_SECONDARY
            local_light_secondary += weights[i] * textureLoad(half_local_light_secondary, at, 0).rgb;
#endif
        }
    } else {
        let full = shade_field(pixel, field_visibility(pixel, light));
        shadow = full.shadow;
        fog = full.fog.rgb;
        diffuse = full.diffuse.rgb;
    }
    let look = read_look_at(look_texture, pixel.pbr.world_position.xyz);
    let surface = wet_field(pixel.surface, -pixel.pbr.V, vec2(shadow.y, look.weather[0].y));
#ifdef FIELD_DIRECT_ONLY
    let direct = field_compose_component(pixel.pbr, surface, pixel.frame, light, shadow.x, diffuse, shadow.w, look.weather[0].w, 2u);
    return vec4(direct * shadow.z, 1.0);
#else
    var lit = field_compose(pixel.pbr, surface, pixel.frame, light, shadow.x, diffuse, shadow.w, look.weather[0].w);
#ifdef FIELD_OMIT_DIRECT
    lit -= field_compose_component(pixel.pbr, surface, pixel.frame, light, shadow.x, diffuse, shadow.w, look.weather[0].w, 2u);
#endif
    return main_pass_post_lighting_processing(pixel.pbr, vec4((lit + local_light_secondary) * shadow.z + fog, 1.0));
#endif
}
