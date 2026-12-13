// The effect library's particle shaders (NintendoWare eft2 in BotW, Wii U
// v208) as one shader: what docs/research/eft-shaders.md reads from the
// game's programs. Each game program is the über-shader compiled for one
// emitter; here the switches are the emitter's bytes (`DrawParams`) and its
// static uniform block (`sysEmitterStaticUniformBlock`, the emitter's
// patched bytes 0…0x74F), read at the same offsets as the game's code.
//
// One draw per emitter: vertex `v` is corner `v % 4` (or vertex `v % n` of
// the particle's primitive) of particle `v / 4` (`/ n`).

#ifdef BOTW_LIVE_HAZE
#import bevy_render::view::View
@group(0) @binding(0) var<uniform> view: View;
@group(1) @binding(12) var haze_input: texture_2d<f32>;
@group(1) @binding(13) var haze_sampler: sampler;
@group(1) @binding(14) var<uniform> haze_palette: vec4<f32>;
#else
#import bevy_pbr::mesh_view_bindings::view
#import bevy_pbr::prepass_utils
#import botw::look::{read_look_at, apply_haze}
#import botw::deferred_light::{field_ambient, cube_at, cube, cube_mean, analyzed_light_share}
#endif
#import botw::look::{read_look, precipitation_cover}

struct Particle {
    local_pos: vec4<f32>,
    local_vec: vec4<f32>,
    local_diff: vec4<f32>,
    scale: vec4<f32>,
    random: vec4<f32>,
    init_rotate: vec4<f32>,
    color0: vec4<f32>,
    color1: vec4<f32>,
    emt_mat: array<vec4<f32>, 3>,
    emt_rt_mat: array<vec4<f32>, 3>,
}

// `sysEmitterDynamicUniformBlock`.
struct Dynamic {
    color0: vec4<f32>,
    color1: vec4<f32>,
    // Emitter frame, optional texture-scroll age, optional scale-wave age, frame step.
    // The optional ages use -1 when absent.
    frame: vec4<f32>,
    // Alpha, particle scale xyz.
    alpha_scale: vec4<f32>,
    srt: array<vec4<f32>, 4>,
    rt: array<vec4<f32>, 4>,
    // Ours: live particles (x), particles per copy (y), copies (z),
    // BotW's custom switches F1 (w).
    count: vec4<u32>,
    // The area loop's box (plugin block, as column matrices).
    area: mat4x4<f32>,
    area_inverse: mat4x4<f32>,
    step: vec4<f32>,
    fade: vec4<f32>,
    half_size: vec4<f32>,
    // Area-loop cut height (x) and cus2 wind UV accumulators (yz).
    cut: vec4<f32>,
    // `sysCustomShaderReservedUniformBlockParam` (the `CSDP` node).
    reserved: array<vec4<f32>, 8>,
}

// The emitter's bytes beyond the static block that pick code paths.
struct DrawParams {
    // calc type, follow type, billboard, rotation order (0x8ab).
    kind: vec4<u32>,
    // Colour sources: colour0, colour1, alpha0, alpha1 (0 constant, 2
    // animated, 3 random key).
    sources: vec4<u32>,
    // Combiner bytes 0x8f8…0x909 (18), four to a vector.
    combiner: array<vec4<u32>, 5>,
    // Texture slots present (x), distance-size mode (y), squared (bits of w).
    textures: vec4<u32>,
    // Vertices per particle (4: the quad), custom shader index, alpha
    // test on (1), the ported program family (0 standard, 1 clouds,
    // 2 volume mask add, 3 projected volume haze).
    shape: vec4<u32>,
    // Each slot's component selection (a byte per channel).
    swizzles: vec4<u32>,
}

@group(#{MATERIAL_BIND_GROUP}) @binding(0) var<storage, read> st: array<vec4<u32>>;
@group(#{MATERIAL_BIND_GROUP}) @binding(1) var<storage, read> particles: array<Particle>;
@group(#{MATERIAL_BIND_GROUP}) @binding(2) var<storage, read> dyn: Dynamic;
@group(#{MATERIAL_BIND_GROUP}) @binding(3) var<uniform> draw: DrawParams;
@group(#{MATERIAL_BIND_GROUP}) @binding(4) var tex0: texture_2d<f32>;
@group(#{MATERIAL_BIND_GROUP}) @binding(5) var smp0: sampler;
@group(#{MATERIAL_BIND_GROUP}) @binding(6) var tex1: texture_2d<f32>;
@group(#{MATERIAL_BIND_GROUP}) @binding(7) var smp1: sampler;
@group(#{MATERIAL_BIND_GROUP}) @binding(8) var tex2: texture_2d<f32>;
@group(#{MATERIAL_BIND_GROUP}) @binding(9) var smp2: sampler;
@group(#{MATERIAL_BIND_GROUP}) @binding(10) var look_texture: texture_2d<f32>;
@group(#{MATERIAL_BIND_GROUP}) @binding(11) var cube_means: texture_2d<f32>;
#ifdef BOTW_FIELD_HAZE_REDUCED
@group(#{MATERIAL_BIND_GROUP}) @binding(12) var field_haze_depth: texture_2d<f32>;
@group(#{MATERIAL_BIND_GROUP}) @binding(13) var<uniform> field_haze_planes: vec4<f32>;
#endif

// --- The static block ---

fn su(off: u32) -> u32 {
    return st[off / 16u][(off / 4u) % 4u];
}
fn sf(off: u32) -> f32 {
    return bitcast<f32>(su(off));
}
fn si(off: u32) -> i32 {
    return bitcast<i32>(su(off));
}
fn sv2(off: u32) -> vec2<f32> {
    return vec2<f32>(sf(off), sf(off + 4u));
}
fn sv3(off: u32) -> vec3<f32> {
    return vec3<f32>(sf(off), sf(off + 4u), sf(off + 8u));
}
fn sv4(off: u32) -> vec4<f32> {
    return vec4<f32>(sf(off), sf(off + 4u), sf(off + 8u), sf(off + 12u));
}
fn flags_a() -> u32 {
    return su(0x50u);
}
fn combiner(i: u32) -> u32 {
    return draw.combiner[i / 4u][i % 4u];
}

// --- Animation tracks (§5.3) ---

// The time of track k (0 colour0, 1 alpha0, 2 colour1, 3 alpha1, 4 scale):
// its loop (period at 0x80 + 4k, random start at 0x94 + 4k) or life.
fn track_time(k: u32, age: f32, life: f32, r: f32) -> f32 {
    let period = sf(0x80u + 4u * k);
    if period > 0.0 {
        return fract(r * sf(0x94u + 4u * k) + age / period);
    }
    return age / life;
}

// Eight keys (xyz, time) at `table`, `count` of them (count 0: 1).
fn keys(table: u32, count: i32, t: f32) -> vec3<f32> {
    if count <= 0 {
        return vec3<f32>(1.0);
    }
    var value = sv3(table);
    for (var i = 0; i < 7; i += 1) {
        if i + 1 >= count {
            break;
        }
        let a = sv4(table + 16u * u32(i));
        let b = sv4(table + 16u * u32(i + 1));
        if t >= a.w {
            let span = b.w - a.w;
            let f = select(1.0, saturate((t - a.w) / span), span > 0.0);
            value = mix(a.xyz, b.xyz, f);
        }
    }
    return value;
}

// A colour track by its source: 0 constant (key 0), 2 animated, 3 a
// random key per particle.
fn color_track(source: u32, table: u32, count_off: u32, k: u32, age: f32, life: f32, r: vec4<f32>) -> vec3<f32> {
    let count = si(count_off);
    if source == 3u {
        let n = max(count, 1);
        let i = min(i32(min(r.x, 0.999999) * f32(n)), n - 1);
        return sv3(table + 16u * u32(i));
    }
    if source == 2u {
        return keys(table, count, track_time(k, age, life, r.x));
    }
    return sv3(table);
}

// --- Rotation (§5.5) ---

fn rot_x(a: f32) -> mat3x3<f32> {
    let c = cos(a);
    let s = sin(a);
    return mat3x3<f32>(vec3<f32>(1.0, 0.0, 0.0), vec3<f32>(0.0, c, s), vec3<f32>(0.0, -s, c));
}
fn rot_y(a: f32) -> mat3x3<f32> {
    let c = cos(a);
    let s = sin(a);
    return mat3x3<f32>(vec3<f32>(c, 0.0, -s), vec3<f32>(0.0, 1.0, 0.0), vec3<f32>(s, 0.0, c));
}
fn rot_z(a: f32) -> mat3x3<f32> {
    let c = cos(a);
    let s = sin(a);
    return mat3x3<f32>(vec3<f32>(c, s, 0.0), vec3<f32>(-s, c, 0.0), vec3<f32>(0.0, 0.0, 1.0));
}

fn wrap_pi(a: f32) -> f32 {
    let two_pi = 6.2831853;
    return a - two_pi * floor((a + 3.14159265) / two_pi);
}

fn rotation_angles(p: Particle, age: f32) -> vec3<f32> {
    let r = p.random;
    let flags = flags_a();
    let flip_rand = vec3<f32>(r.y, r.z, r.x);
    let own = vec3<f32>(r.x, r.y, r.z);
    let spread = vec3<f32>((r.x + r.y) * 0.5, (r.y + r.z) * 0.5, (r.x + r.z) * 0.5);
    let rr = sf(0x72cu);
    var h = age;
    if rr != 1.0 {
        h = (1.0 - pow(rr, age)) / (1.0 - rr);
    }
    var angles = vec3<f32>(0.0);
    for (var a = 0u; a < 3u; a += 1u) {
        var s = 1.0;
        if (flags & (0x10000u << a)) != 0u && floor(flip_rand[a] * 2.0) > 0.0 {
            s = -1.0;
        }
        let w = (sf(0x720u + 4u * a) + (2.0 * spread[a] - 1.0) * sf(0x730u + 4u * a)) * s;
        let theta = p.init_rotate[a] * s + (own[a] - 0.5) * sf(0x710u + 4u * a) + w * h;
        angles[a] = wrap_pi(theta);
    }
    return angles;
}

fn rotation_matrix(order: u32, a: vec3<f32>) -> mat3x3<f32> {
    if order == 5u {
        return rot_z(a.z) * rot_y(a.y) * rot_x(a.x);
    }
    if order == 6u {
        return rot_y(a.y) * rot_x(a.x) * rot_z(a.z);
    }
    return rot_x(a.x) * rot_z(a.z) * rot_y(a.y);
}

// --- The emitter's matrices ---

fn mat_point(m: array<vec4<f32>, 3>, p: vec3<f32>) -> vec3<f32> {
    let h = vec4<f32>(p, 1.0);
    return vec3<f32>(dot(m[0], h), dot(m[1], h), dot(m[2], h));
}
fn mat_dir(m: array<vec4<f32>, 3>, v: vec3<f32>) -> vec3<f32> {
    return vec3<f32>(dot(m[0].xyz, v), dot(m[1].xyz, v), dot(m[2].xyz, v));
}
fn dyn_srt() -> array<vec4<f32>, 3> {
    return array<vec4<f32>, 3>(dyn.srt[0], dyn.srt[1], dyn.srt[2]);
}
fn dyn_rt() -> array<vec4<f32>, 3> {
    return array<vec4<f32>, 3>(dyn.rt[0], dyn.rt[1], dyn.rt[2]);
}

// --- UV (§5.8) ---

fn pattern_cell(s: u32, age: f32, life: f32, r: f32) -> i32 {
    let base = 0x110u + 0x90u * s;
    let n = max(si(base), 1);
    let frames = max(si(base + 4u), 1);
    let mode = (flags_a() >> (4u + 4u * s)) & 0xfu;
    let i = i32(age / f32(frames));
    var cell = 0;
    if (mode & 1u) != 0u {
        cell = i32(age / life * f32(n));
    } else if (mode & 2u) != 0u {
        cell = select(i % n, n - 1, i >= n);
    } else if (mode & 4u) != 0u {
        var start = 0;
        if (flags_a() & (0x2000000u << s)) != 0u {
            start = i32(r * f32(n));
        }
        cell = i + start;
    } else if (mode & 8u) != 0u {
        cell = i32(r * f32(n));
    } else {
        return 0;
    }
    cell = ((cell % n) + n) % n;
    return si(base + 0x10u + 4u * u32(cell));
}

fn slot_uv(s: u32, corner: vec2<f32>, age: f32, life: f32, r: vec4<f32>) -> vec2<f32> {
    let base = 0x2c0u + 0x50u * s;
    let flags = flags_a();
    var x = corner.x;
    var y = corner.y;
    // Random flips of U and V.
    let flip_bits = select(select(0x800000u, 0x200000u, s == 1u), 0x80000u, s == 0u);
    if (flags & flip_bits) != 0u && r.y > 0.5 {
        x = -x;
    }
    if (flags & (flip_bits << 1u)) != 0u && r.z > 0.5 {
        y = -y;
    }
    let div = max(sv2(base + 0x48u), vec2<f32>(1.0));
    var cell = 0;
    if s < 2u {
        cell = pattern_cell(s, age, life, r.w);
    }
    let col = f32(cell % i32(div.x));
    let row = f32(cell / i32(div.x));
    let rep = sv2(base + 0x40u) / div;
    // SI-EFX-20: which random component each slot's animation takes (the
    // game switches it by `0x54 & 1`) is taken as x.
    let separate_random_axes = s == 0u && (draw.swizzles.w == 2u || draw.shape.w == 4u);
    let rnd = select(vec2<f32>(r.x), r.xy, separate_random_axes);
    let scale = age * sv2(base + 0x18u) + rnd * sv2(base + 0x28u) + sv2(base + 0x20u) + sv2(base + 0x28u);
    let scroll_age = select(age, dyn.frame.y, s == 0u && draw.shape.w == 4u && dyn.frame.y >= 0.0);
    let scroll = scroll_age * sv2(base + 0x00u) + sv2(base + 0x08u) + sv2(base + 0x10u) * (1.0 - 2.0 * rnd);
    let u = x * (scale.x - 1.0) + rep.x * (x + 0.5 + col) - scroll.x;
    let v = y * (1.0 - scale.y) - rep.y * (y - 0.5 - row) - scroll.y;
    return vec2<f32>(u, v);
}

fn field_haze_uv1(uv: vec2<f32>, random: f32) -> vec2<f32> {
    let angle = -sf(0x348u) * random;
    let c = cos(angle);
    let s = sin(angle);
    let q = uv - 0.5;
    return vec2<f32>(c * q.x - s * q.y, s * q.x + c * q.y) * sv2(0x330u) + 0.5;
}

// `vs_6681f1af414d` emits the primitive's texture coordinates in Sem8.
// The two axes take separate components of sysRandomAttr.
fn volume_mask_uv(uv: vec2<f32>, age: f32, random: vec2<f32>) -> vec2<f32> {
    let scroll = age * sv2(0x2c0u) + (sv2(0x2c8u) + sv2(0x2d0u) * (1.0 - 2.0 * random));
    return (uv - 0.5) * sv2(0x2e0u) - scroll + 0.5;
}

struct Vertex {
    @builtin(vertex_index) index: u32,
    // The primitive's vertex (or the quad corner).
    @location(0) position: vec3<f32>,
    @location(1) normal: vec3<f32>,
    @location(2) uv: vec2<f32>,
    @location(3) color: vec4<f32>,
    // The particle (x) and the vertex in its shape (y).
    @location(4) owner: vec2<f32>,
}

struct Varyings {
    @builtin(position) clip: vec4<f32>,
    @location(0) color0: vec4<f32>,
    @location(1) color1: vec4<f32>,
    @location(2) uv01: vec4<f32>,
    @location(3) uv2: vec2<f32>,
    // Alpha factor, param track, view depth.
    @location(4) factors: vec4<f32>,
    @location(5) world: vec3<f32>,
    @location(6) vertex_color: vec4<f32>,
    // The shape's normal, turned with the particle (custom shader 3's cube
    // light).
    @location(7) normal: vec3<f32>,
#ifdef BOTW_FIELD_HAZE_SHADOW_TARGET
    @location(9) @interpolate(flat) particle_center: vec3<f32>,
#endif
#ifdef BOTW_LIVE_HAZE
    @location(8) projected: vec3<f32>,
#endif
#ifdef BOTW_NEAR_HAZE_VERTEX_ANALYZER
    @location(10) analyzer_height_mix: f32,
#endif
}

fn dead() -> Varyings {
    var out: Varyings;
    out.clip = vec4<f32>(0.0, 0.0, 2.0, 1.0);
    return out;
}

// The emitter's RT as the polygon billboards use it: column j over the
// length of row j (zero when that row is; `vs_c3ba42e73198`,
// `vs_032ddc41a257`).
fn rt_columns(m: array<vec4<f32>, 3>) -> mat3x3<f32> {
    let l = vec3<f32>(length(m[0].xyz), length(m[1].xyz), length(m[2].xyz));
    let k = select(vec3<f32>(0.0), 1.0 / l, l > vec3<f32>(0.0));
    return mat3x3<f32>(
        vec3<f32>(m[0].x, m[1].x, m[2].x) * k.x,
        vec3<f32>(m[0].y, m[1].y, m[2].y) * k.y,
        vec3<f32>(m[0].z, m[1].z, m[2].z) * k.z,
    );
}

#ifdef BOTW_FIELD_HAZE_SHADOW_TARGET
#import bevy_pbr::{mesh_view_bindings as fcsf_view, shadows as fcsf_shadows}
#import bevy_pbr::mesh_view_types::DIRECTIONAL_LIGHT_FLAGS_SHADOWS_ENABLED_BIT
#import bevy_pbr::shadow_sampling::sample_shadow_map_hardware
#import botw::deferred_light::main_light_source

struct FieldHazeProjector {
    u: vec4<f32>,
    v: vec4<f32>,
    w: vec4<f32>,
    drift: vec4<f32>,
}

@group(#{MATERIAL_BIND_GROUP}) @binding(14) var field_haze_cloud_shadow: texture_2d<f32>;
@group(#{MATERIAL_BIND_GROUP}) @binding(15) var field_haze_cloud_sampler: sampler;
@group(#{MATERIAL_BIND_GROUP}) @binding(16) var<uniform> field_haze_projector: FieldHazeProjector;

// Current-frame target for an isolated A/B. Native FCSF updates the stored
// fraction per simulation tick and smooths it toward this target.
fn field_haze_shadow_target(center: vec3<f32>, prior_shadow: f32) -> f32 {
    if fcsf_view::lights.n_directional_lights == 0u {
        return prior_shadow;
    }
    let index = main_light_source().index;
    let light = &fcsf_view::lights.directional_lights[index];
    if ((*light).flags & DIRECTIONAL_LIGHT_FLAGS_SHADOWS_ENABLED_BIT) == 0u {
        return prior_shadow;
    }
    let p = vec4(center, 1.0);
    let view_z = (view.view_from_world * p).z;
    let c = fcsf_shadows::get_cascade_index(index, view_z);
    var visible = 1.0;
    if c < (*light).num_cascades {
        let q = fcsf_shadows::world_to_directional_light_local(index, c, p);
        if q.w > 0.0 {
            visible = sample_shadow_map_hardware(q.xy, q.z, i32((*light).depth_texture_base_index + c));
        }
    }
    let w = dot(field_haze_projector.w, p);
    if w == 0.0 {
        return prior_shadow;
    }
    let uv = vec2(dot(field_haze_projector.u, p), dot(field_haze_projector.v, p)) / w
        + field_haze_projector.drift.xy * fcsf_view::globals.time;
    let cloud = textureSampleLevel(field_haze_cloud_shadow, field_haze_cloud_sampler, uv, 0.0).r;
    // U[28].y was 1 for the audited native writer. Keep the original sum order.
    return 0.8 * clamp(1.0 + (1.0 - visible) * cloud - cloud, 0.0, 0.999);
}
#endif

@vertex
fn vertex(in: Vertex) -> Varyings {
    let owner = u32(in.owner.x + 0.5);
    let per_copy = max(dyn.count.y, 1u);
    let copy = owner / per_copy;
    let index = owner % per_copy;
    if index >= dyn.count.x {
        return dead();
    }
    let p = particles[index];
    let frame = dyn.frame.x;
    let age = frame - p.local_vec.w;
    let life = p.local_pos.w;
    if age < 0.0 || age >= f32(i32(life)) {
        return dead();
    }
    let r = p.random;
    let calc = draw.kind.x;
    let follow = draw.kind.y;
    let billboard = draw.kind.z;

    // Position (§5.4).
    var local = p.local_pos.xyz;
    var velocity = p.local_vec.xyz;
    // Calc 2 (stream-out): the attributes hold the program's output
    // (`sysInPos`/`sysInVec`), run on the CPU each frame (effects/stream_out.rs).
    if calc == 1u {
        let t = age + dyn.frame.w;
        let g = sv3(0xb0u) * sf(0xbcu);
        let rr = sf(0xc0u);
        var gt = g * t * t * 0.5;
        var vt = t;
        if rr != 1.0 {
            let rt = pow(rr, t);
            gt = g * (t - (rt - 1.0) / log(rr)) / (1.0 - rr);
            vt = (1.0 - rt) / (1.0 - rr);
        }
        local = p.local_pos.xyz + p.scale.w * (gt + p.local_vec.xyz * vt);
        velocity = p.local_vec.xyz * pow(max(rr, 1e-6), t) + g * t;
    }
    var mat = dyn_srt();
    var rt_mat = dyn_rt();
    if follow != 0u {
        mat = p.emt_mat;
        rt_mat = p.emt_rt_mat;
        if follow == 2u {
            mat[0].w = dyn.srt[0].w;
            mat[1].w = dyn.srt[1].w;
            mat[2].w = dyn.srt[2].w;
        }
    }
    var center = mat_point(mat, local);
#ifdef BOTW_FIELD_HAZE_SHADOW_TARGET
    let particle_center = center;
#endif

    // The area loop (plugin 4, eft-shaders §5.10, eft-custom-blocks §2):
    // copy k shifted by k·step, wrapped into the box, faded at its edges,
    // cut above or below a height.
    var area_fade = 1.0;
    if dyn.count.z > 0u && dyn.half_size.x > 0.0 {
        let s = dyn.half_size.xyz;
        let box_local = (dyn.area_inverse * vec4<f32>(center + dyn.step.xyz * f32(copy), 1.0)).xyz;
        let f = fract(box_local / s / 2.0 + 0.5);
        center = (dyn.area * vec4<f32>(s * (2.0 * f - 1.0), 1.0)).xyz;
        for (var i = 0; i < 3; i += 1) {
            if dyn.fade[i] > 0.0 {
                area_fade *= saturate((1.0 - abs(2.0 * f[i] - 1.0)) / dyn.fade[i]);
            }
        }
        let mode = i32(dyn.half_size.w + 0.5);
        if (mode == 1 && center.y > dyn.cut.x) || (mode == 2 && center.y < dyn.cut.x) {
            return dead();
        }
    }
    // Custom shader 3 with the sky's cover map (F1 & 0x400): no particle
    // under a roof (`cus1[0x20C]·(1 − depth) > y`).
    if draw.shape.y == 3u && (dyn.count.w & 0x400u) != 0u {
        let look = read_look(look_texture);
        if precipitation_cover(look_texture, look, center) > center.y {
            return dead();
        }
    }

    // Tracks.
    let c0 = color_track(draw.sources.x, 0x3c0u, 0x60u, 0u, age, life, r);
    let a0 = color_track(draw.sources.z, 0x440u, 0x64u, 1u, age, life, r).x;
    let c1 = color_track(draw.sources.y, 0x4c0u, 0x68u, 2u, age, life, r);
    let a1 = color_track(draw.sources.w, 0x540u, 0x6cu, 3u, age, life, r).x;
    let scale_keys = keys(0x600u, si(0x70u), track_time(4u, age, life, r.x));
    let param = keys(0x680u, si(0x74u), age / life);
    let color_scale = sf(0x3b0u);

    // The local vertex, sized and rotated.
    var size = p.scale.xy * scale_keys.xy * dyn.alpha_scale.yz;
    if draw.shape.w == 4u && dyn.frame.z >= 0.0 && (flags_a() & 7u) == 1u {
        let periods = sv2(0xe8u);
        if all(periods > vec2<f32>(0.0)) {
            let phase = sv2(0xf0u) * r.x + (dyn.frame.z + sv2(0xf8u)) / periods;
            size *= 1.0 - sv2(0xe0u) * (0.5 + 0.5 * cos(6.283185307 * fract(phase)));
        }
    }
    let eye = view.world_position;
    var eye_scale = 1.0;
    if draw.swizzles.w == 2u {
        // Localized haze pulls the whole primitive toward the eye using
        // one fraction derived from its center and animated X size.
        let to_eye = eye - center;
        let eye_distance = length(to_eye);
        if eye_distance > 0.0 {
            let pull = size.x * sf(0xd8u) / eye_distance;
            center += to_eye * pull;
            eye_scale -= pull;
        }
    }
    let corner = in.position.xy;
    var v = eye_scale * vec3<f32>(
        size.x * (corner.x + sf(0xd0u) * 0.5),
        size.y * (corner.y + sf(0xd4u) * 0.5),
        // Meshes: z sized too (every mesh program: Pos.z·Scale.z·keys.z·dyn 0x03C).
        in.position.z * p.scale.z * scale_keys.z * dyn.alpha_scale.w,
    );

    var angles = rotation_angles(p, age);
    if billboard == 2u {
        // Y billboard (`vs_e6cc513b8fef`): the angle atan2(c.x − eye.x,
        // eye.z − c.z) taken off the Y angle, i.e. the yaw to the eye added.
        let to_eye = eye - center;
        angles.y = angles.y + atan2(to_eye.x, to_eye.z);
    } else if billboard == 7u {
        // Y billboard by the camera's direction (`vs_558bccd44820`): the
        // yaw of the view block's 0x100 (the view matrix's row 2, which
        // points to the eye side) added to the Y angle.
        let back = view.world_from_view[2].xyz;
        angles.y = angles.y + atan2(back.x, back.z);
    }
    let rot = rotation_matrix(draw.kind.w, angles);
    v = rot * v;
    var n = rot * in.normal;

    var world: vec3<f32>;
    if billboard == 0u {
        // Camera-aligned: the view block's billboard matrix, the camera's
        // rotation.
        let b = mat3x3<f32>(view.world_from_view[0].xyz, view.world_from_view[1].xyz, view.world_from_view[2].xyz);
        world = center + b * v;
        n = b * n;
    } else if billboard == 1u {
        let f = normalize(eye - center);
        let up = view.world_from_view[1].xyz;
        let x = normalize(cross(up, f));
        let y = cross(f, x);
        world = center + x * v.x + y * v.y + f * v.z;
    } else if billboard == 2u || billboard == 7u {
        world = center + v;
    } else if billboard == 4u {
        // A polygon in the emitter's XZ plane (`vs_c3ba42e73198`): the
        // vertex's (x, y, z) goes to (x, z, −y).
        // SI-EFX-22: that program has no rotation; the rotation is taken
        // to come before the swap, as in the other billboards.
        let basis = rt_columns(rt_mat);
        world = center + basis * vec3<f32>(v.x, v.z, -v.y);
        n = basis * vec3<f32>(n.x, n.z, -n.y);
    } else if billboard == 6u {
        // Along the motion in the emitter's frame (`vs_032ddc41a257`):
        // y = the motion, x = normalize(y × RT column 1) (nudged by
        // 0.001·column 2 when the cross's x is exactly 0), z = x × y.
        // SI-EFX-22: the program's motion is p(age + Δ) − p(age) (calc 1);
        // the velocity stands for it, the shift since birth when it is
        // under 0.001.
        var d = mat_dir(mat, velocity);
        if length(d) < 0.001 {
            d = mat_dir(mat, local - p.local_pos.xyz);
        }
        if length(d) == 0.0 {
            d = vec3<f32>(0.0, 1.0, 0.0);
        }
        d = normalize(d);
        let c = rt_columns(rt_mat);
        var c1 = c[1];
        if -d.y * c1.z + c1.y * d.z == 0.0 {
            c1 = c1 + c[2] * 0.001;
        }
        let x = normalize(cross(d, c1));
        let basis = mat3x3<f32>(x, d, cross(x, d));
        world = center + basis * v;
        n = basis * n;
    } else if billboard == 3u {
        // A polygon in the emitter's plane.
        let m = array<vec4<f32>, 3>(
            vec4<f32>(normalize(vec3<f32>(rt_mat[0].x, rt_mat[1].x, rt_mat[2].x)), 0.0),
            vec4<f32>(normalize(vec3<f32>(rt_mat[0].y, rt_mat[1].y, rt_mat[2].y)), 0.0),
            vec4<f32>(normalize(vec3<f32>(rt_mat[0].z, rt_mat[1].z, rt_mat[2].z)), 0.0),
        );
        let basis = mat3x3<f32>(m[0].xyz, m[1].xyz, m[2].xyz);
        world = center + basis * v;
        n = basis * n;
    } else {
        // 5: along the motion.
        var d = mat_dir(mat, velocity);
        if length(d) < 0.001 {
            d = vec3<f32>(0.0, 1.0, 0.0);
        }
        d = normalize(d);
        let look_dir = normalize(center - eye);
        var x = cross(d, look_dir);
        if length(x) < 1e-5 {
            x = vec3<f32>(1.0, 0.0, 0.0);
        }
        x = normalize(x);
        world = center + x * v.x + d * v.y + cross(x, d) * v.z;
    }

    // Stretched along the motion (`0x5F0`): the side of the shape facing
    // the motion moves with the velocity.
    let stretch = sf(0x5f0u);
    if stretch != 0.0 {
        let off = world - center;
        let vel = mat_dir(mat, velocity);
        if length(off) > 0.0 && length(vel) > 0.0 {
            world += dot(normalize(vel), normalize(off)) * vel * stretch;
        }
    }

    // Size by camera distance (§5.7): only programs compiled with this
    // operation read these uniforms. Other programs retain 50/50 defaults
    // without using them (e.g. lava haze and the volcano's clouds).
    let size_mode = draw.textures.y;
    let near_size = sf(0x740u);
    let far_size = sf(0x744u);
    if size_mode != 0u {
        let dist = length(center - eye);
        var k = 1.0;
        if (size_mode & 1u) != 0u && near_size > 0.0 {
            k = min(dist, near_size) / near_size;
        }
        if (size_mode & 2u) != 0u && far_size > 0.0 {
            if size_mode == 2u || dist > near_size {
                k = max(dist, far_size) / far_size;
            }
        }
        world = center + (world - center) * k;
    }

    var out: Varyings;
    out.clip = view.clip_from_world * vec4<f32>(world, 1.0);
#ifdef BOTW_LIVE_HAZE
    out.projected = vec3<f32>((out.clip.w + out.clip.x) * 0.5,
                             (out.clip.w - out.clip.y) * 0.5, out.clip.w);
#endif
    out.world = world;
    let z = -(view.view_from_world * vec4<f32>(world, 1.0)).z;

    // Alpha factors (§5.9).
    var factor = dyn.alpha_scale.x;
#ifdef BOTW_NEAR_FIELD_HAZE_VERTEX
    // Camera FieldHaze_Lv01 uses a grazing-angle ramp per expanded vertex
    // and distance ramps at the particle centre. The fragment's scene-depth
    // fade is separate from both terms.
    let ray = world - eye;
    let facing = abs(dot(n, ray)) * inverseSqrt(max(dot(ray, ray), 1e-12));
    let angular = sv2(0x5c8u);
    if angular.y > angular.x {
        factor *= smoothstep(angular.x, angular.y, facing);
    }
    let center_z = -(view.view_from_world * vec4<f32>(center, 1.0)).z;
    let near = sv2(0x5d0u);
    let far = sv2(0x5d8u);
    if near.y > near.x {
        factor *= saturate((center_z - near.x) / (near.y - near.x));
    }
    if far.y > far.x {
        factor *= 1.0 - saturate((center_z - far.x) / (far.y - far.x));
    }
    let period = sf(0xe8u);
    if (flags_a() & 7u) == 1u && period > 0.0 {
        let phase = r.x * sf(0xf0u) + (age + sf(0xf8u)) / period;
        factor *= 1.0 - sf(0xe0u) * (0.5 + 0.5 * cos(6.283185307 * phase));
    }
#else
    // The projected haze and distorted-material vertex programs export
    // the emitter alpha directly.
    if draw.shape.w != 3u
#ifdef DEPTH_PREPASS
        && draw.shape.w != 4u
#endif
    {
        // FieldHaze_Plus fades the whole primitive using its center depth.
        // The expanded vertex depth still drives the fragment's soft fade.
        var fade_z = z;
        if draw.swizzles.w == 2u {
            fade_z = -(view.view_from_world * vec4<f32>(center, 1.0)).z;
            let period = sf(0xe8u);
            if (flags_a() & 7u) == 1u && period > 0.0 {
                let phase = r.x * sf(0xf0u) + (age + sf(0xf8u)) / period;
                factor *= 1.0 - sf(0xe0u) * (0.5 + 0.5 * cos(6.283185307 * phase));
            }
        }
        let na = sv2(0x5d0u);
        let fa = sv2(0x5d8u);
        // FieldHaze_Plus clips the primitive when the centre-depth fade is
        // zero. This skips rasterization even when a vertex is in range.
        if draw.swizzles.w == 2u
            && ((na.y > na.x && fade_z <= na.x) || (fa.y > fa.x && fade_z >= fa.y)) {
            return dead();
        }
        if na.y > na.x {
            factor *= saturate((fade_z - na.x) / (na.y - na.x));
        }
        // Both rain vertex programs read only the near pair at 0x5d0.
        // The authored 80–100 m far pair is unused by those programs.
        if draw.swizzles.w != 1u && fa.y > fa.x {
            factor *= 1.0 - saturate((fade_z - fa.x) / (fa.y - fa.x));
        }
        factor *= area_fade;
    }
#endif
    // The localized mesh variant exports the stream-out shadow fraction
    // separately from the depth fade. Only its cubemap lobe uses it.
    let cube_shadow = select(0.0, 0.8 * fract(p.local_diff.w), draw.swizzles.w == 2u);
#ifdef BOTW_FIELD_HAZE_SHADOW_TARGET
    out.particle_center = particle_center;
#endif
    out.factors = vec4<f32>(factor, param.x, z, cube_shadow);
    out.color0 = vec4<f32>(c0 * dyn.color0.rgb * color_scale * p.color0.rgb, a0 * dyn.color0.a * p.color0.a);
    out.color1 = vec4<f32>(c1 * dyn.color1.rgb * color_scale * p.color1.rgb, a1 * dyn.color1.a * p.color1.a);
    let texture_corner = select(corner, vec2<f32>(in.uv.x - 0.5, 0.5 - in.uv.y), draw.textures.z != 0u);
    var uv0 = slot_uv(0u, texture_corner, age, life, r);
    if draw.shape.w == 2u {
        uv0 = volume_mask_uv(in.uv, age, r.xy);
    }
    var uv1 = slot_uv(1u, texture_corner, age, life, r);
    if draw.swizzles.w == 2u {
        let uv_wind = sf(0x2c4u) * dyn.reserved[2].w * dyn.cut.yz;
        uv0 += uv_wind * vec2<f32>(1.0, dyn.reserved[3].w);
        uv1 = field_haze_uv1(in.uv, r.x);
    }
    out.uv01 = vec4<f32>(uv0, uv1);
    out.uv2 = slot_uv(2u, texture_corner, age, life, r);
    out.vertex_color = in.color;
    out.normal = n;
#ifdef BOTW_NEAR_HAZE_VERTEX_ANALYZER
    // Perspective interpolation of the weight is equivalent to
    // interpolating the linear mix of the two analyzer colors.
    var screen_v = 0.5;
    if abs(out.clip.w) > 1e-6 {
        screen_v -= 0.5 * out.clip.y / out.clip.w;
    }
    out.analyzer_height_mix = 1.0 - saturate((1.0 - screen_v) * 0.7 + 0.15);
#endif

    return out;
}

#ifdef BOTW_LIVE_HAZE
@fragment
fn live_haze_mask(in: Varyings) -> @location(0) vec4<f32> {
    let mask = textureSample(tex0, smp0, in.uv01.xy).r;
    let alpha = in.factors.x * saturate(in.color0.a * (in.vertex_color.a * mask));
    if !(alpha > bitcast<f32>(draw.combiner[4].w)) { discard; }
    let rgb = (in.color1.rgb + (in.color0.rgb - in.color1.rgb) * (mask * mask)) * in.vertex_color.rgb;
    return vec4<f32>(rgb, alpha);
}

@fragment
fn live_haze_effect(in: Varyings) -> @location(0) vec4<f32> {
    let mask = textureSample(haze_input, haze_sampler, in.projected.xy / in.projected.z).r;
    let alpha = (in.factors.x * saturate(in.color0.a * in.vertex_color.a)) * saturate(0.5 * mask);
    if !(alpha > bitcast<f32>(draw.combiner[4].w)) { discard; }
    let rgb = (in.color0.rgb * in.vertex_color.a) * (haze_palette.rgb * haze_palette.a);
    return vec4<f32>(rgb, alpha);
}
#endif

// --- Pixel shader (§8) ---
#ifndef BOTW_LIVE_HAZE

fn sample_slot(s: u32, uv: vec2<f32>) -> vec4<f32> {
    if ((draw.textures.x >> s) & 1u) == 0u {
        return vec4<f32>(1.0);
    }
    var t: vec4<f32>;
    if s == 0u {
        t = textureSample(tex0, smp0, uv);
    } else if s == 1u {
        t = textureSample(tex1, smp1, uv);
    } else {
        t = textureSample(tex2, smp2, uv);
    }
    // The game's component selection (GX2 `compSel`).
    let sw = draw.swizzles[s];
    var o: vec4<f32>;
    for (var c = 0u; c < 4u; c += 1u) {
        let src = (sw >> (8u * c)) & 0xffu;
        if src < 4u {
            o[c] = t[src];
        } else {
            o[c] = select(0.0, 1.0, src == 5u);
        }
    }
    t = o;
    if ((draw.textures.w >> s) & 1u) != 0u {
        t = vec4<f32>(t.rgb * t.rgb, t.a);
    }
    return t;
}

// A slot's texel with the component selection, not squared.
fn sample_raw(s: u32, uv: vec2<f32>) -> vec4<f32> {
    var t: vec4<f32>;
    if s == 0u {
        t = textureSample(tex0, smp0, uv);
    } else if s == 1u {
        t = textureSample(tex1, smp1, uv);
    } else {
        t = textureSample(tex2, smp2, uv);
    }
    let sw = draw.swizzles[s];
    var o: vec4<f32>;
    for (var c = 0u; c < 4u; c += 1u) {
        let src = (sw >> (8u * c)) & 0xffu;
        if src < 4u {
            o[c] = t[src];
        } else {
            o[c] = select(0.0, 1.0, src == 5u);
        }
    }
    return o;
}

// The analyzer's effect texels 8 and 9 (`light_analyzer` step 4,
// docs/research/eft-custom-blocks.md §9): the cube map ahead and up or
// down, through the effect saturation curve, times the field's ambient
// scale.
const EFFECT_SAT: f32 = 2.0;
const FIELD_OFFSET_MIN: f32 = 0.1;
const FIELD_OFFSET_MAX: f32 = 0.5;
const FIELD_SCALE: f32 = 1.0;
fn effect_texel(dir: vec3<f32>) -> vec3<f32> {
    let c = cube(normalize(dir));
    let m = max(c.r, max(c.g, c.b));
    let s = 1.0 - min(c.r, min(c.g, c.b)) / (m + 1e-10);
    let f = pow(s + 1e-4, EFFECT_SAT - 1.0);
    let x = analyzed_light_share(cube_means);
    let e = x * x * x;
    let mean = cube_mean(cube_means);
    return (m + (c - m) * f) * FIELD_SCALE / (mean + mix(FIELD_OFFSET_MIN, FIELD_OFFSET_MAX, e));
}

fn effect_light(height_mix: f32) -> vec3<f32> {
    let forward = -view.world_from_view[2].xyz;
    let ahead = vec3<f32>(forward.x, 0.0, forward.z);
    return mix(effect_texel(ahead + vec3<f32>(0.0, 1.0, 0.0)),
               effect_texel(ahead - vec3<f32>(0.0, 1.0, 0.0)), height_mix);
}

// The custom shader 3 ambient from the analyzer's table: the clouds'
// programs between sky up and down (texels 2 and 3) by screen height.
// Rain and localized haze use effect texels 8 and 9. Rain interpolates
// by its param track and the localized mesh interpolates by screen height.
fn custom_light(in: Varyings) -> vec3<f32> {
#ifdef BOTW_FIELD_HAZE_REDUCED
    let screen_v = in.clip.y / f32(textureDimensions(field_haze_depth).y);
#else
    let screen_v = in.clip.y / view.viewport.w;
#endif
    let height_mix = 1.0 - saturate((1.0 - screen_v) * 0.7 + 0.15);
    if draw.swizzles.w != 0u {
        var t = height_mix;
        if draw.swizzles.w == 1u {
            t = 1.0 - saturate(in.factors.y * dyn.reserved[3].x * 0.25 + 0.5);
        }
        return effect_light(t);
    }
    let amb = field_ambient(cube_means);
    return mix(amb.up, amb.down, height_mix);
}

// The cloud program (`ps_991ea4f8496e`): texture 0's red and alpha,
// weighted by texture 2's alpha and the param track, move texture 1 and a
// second read of texture 0; colour c1 + (c0 − c1)·t1²; alpha
// a1·t1.a·sat(t0′.a + 2·a0 − 1); light the analyzer's plus the cube map's
// along the normal; soft against the scene over 100 m, nearer for faces
// seen edge on.
fn cloud_program(in: Varyings) -> vec4<f32> {
    let t0 = sample_raw(0u, in.uv01.xy);
    let t2a = sample_raw(2u, in.uv2).a;
    let param = in.factors.y;
    let shift = vec2<f32>(param * (t0.r * 2.0 - 1.0) * t2a, param * (t0.a * 2.0 - 1.0) * t2a);
    let t1 = sample_raw(1u, in.uv01.zw + shift);
    let t0b = sample_raw(0u, in.uv2 + shift).a;
    var light = custom_light(in);
    // SI-EFX-26: the scene's cube map stands for drawCtx+0x18[CSDP[0x28]].
    light += dyn.reserved[0].y * cube_at(normalize(in.normal), 0.0);
    let c0 = in.color0;
    let c1 = in.color1;
    var color = ((c0.rgb - c1.rgb) * t1.rgb * t1.rgb + c1.rgb) * light;
    let a = c1.a * t1.a * saturate(t0b + c0.a * 2.0 - 1.0);
    var soft = 1.0;
#ifdef DEPTH_PREPASS
    let depth = prepass_utils::prepass_depth(in.clip, 0u);
    let scene_z = view.clip_from_view[3][2] / max(depth, 1e-7);
    let n_view = (view.view_from_world * vec4<f32>(in.normal, 0.0)).xyz;
    let facing = n_view.z / max(length(n_view), 1e-6);
    let edge = 1.0 - (clamp(abs(facing), 0.3, 1.0) - 0.3) * 1.428571;
    let near_z = in.factors.z + 100.0 * edge * edge;
    soft = saturate(clamp(scene_z - near_z, 0.0, 100.0) * 0.01);
#endif
    let alpha = in.factors.x * saturate(a * soft);
    let look = read_look_at(look_texture, in.world);
    let view_dir = normalize(in.world - view.world_position);
    color = apply_haze(look, color, in.world, view_dir);
    return vec4<f32>(color, alpha);
}

#ifdef BOTW_CAMERA_FIELD_HAZE
fn camera_field_haze(in: Varyings) -> vec4<f32> {
    let noise = sample_raw(0u, in.uv01.xy).ra;
    let warp = (2.0 * noise - 1.0) * sv2(0x100u) * in.factors.y;
    let detail = sample_raw(1u, in.uv01.zw + warp);
    let mask = sample_raw(2u, in.uv2).a;
    let coverage = saturate(4.0 * (in.vertex_color.a * detail.a * mask - in.color0.a));
    let depth = textureLoad(field_haze_depth, vec2<i32>(in.clip.xy), 0).r;
    let scene_z = mix(field_haze_planes.x, field_haze_planes.y, depth);
    let soft = saturate((scene_z - in.factors.z) / sf(0x5f4u));
    let alpha = in.factors.x * saturate(in.color1.a * coverage) * soft;
    if !(alpha > bitcast<f32>(draw.combiner[4].w)) {
        discard;
    }
    let color = in.vertex_color.rgb * mix(in.color1.rgb, in.color0.rgb, detail.rgb * detail.rgb);
    let look = read_look_at(look_texture, in.world);
#ifdef BOTW_NEAR_HAZE_VERTEX_ANALYZER
    let height_mix = in.analyzer_height_mix;
#else
    let screen_v = in.clip.y / f32(textureDimensions(field_haze_depth).y);
    let height_mix = 1.0 - saturate((1.0 - screen_v) * 0.7 + 0.15);
#endif
#ifdef BOTW_DISTANT_FIELD_HAZE
    // The distant shader combines analyzer lighting with a directional
    // cube lobe. Approximate the three native fog blends with the shared
    // atmosphere until their vertex varyings have been reproduced.
    let amb = field_ambient(cube_means);
    let light = mix(amb.up, amb.down, height_mix) + dyn.reserved[0].y * cube_at(normalize(in.normal), 0.0);
#else
#ifdef BOTW_NEAR_HAZE_CUBE_MIP16
    // Native PS samples the top level of a 16×16 cube. Logical mip 2
    // selects that footprint in the viewer's published chain.
    var cube_light = cube_at(normalize(in.normal), 2.0);
#else
    var cube_light = cube_at(normalize(in.normal), 0.0);
#endif
#ifdef BOTW_NEAR_HAZE_EFFECT_FLAT
    // The native NearFieldHaze effect cube is separate from the scene cube.
    if look.light[1].w > 0.5 {
        cube_light = look.light[1].rgb;
    }
#endif
    let light = effect_light(height_mix) + dyn.reserved[0].y * cube_light;
#endif
    let haze = apply_haze(look, color * light, in.world, normalize(in.world - view.world_position));
    return vec4<f32>(haze, alpha);
}
#endif

fn input_color(kind: u32, t: vec3<f32>) -> vec3<f32> {
    if kind == 1u {
        return vec3<f32>(1.0);
    }
    if kind == 2u {
        return 1.0 - t;
    }
    return t;
}

fn input_alpha(kind: u32, a: f32) -> f32 {
    if kind == 2u {
        return 1.0;
    }
    if kind == 3u {
        return 1.0 - a;
    }
    return a;
}

fn blend_color(mode: u32, a: vec3<f32>, b: vec3<f32>) -> vec3<f32> {
    if mode == 1u {
        return a + b;
    }
    if mode == 2u {
        return a - b;
    }
    return a * b;
}

fn blend_alpha(mode: u32, a: f32, b: f32) -> f32 {
    if mode == 1u {
        return a + b;
    }
    if mode == 2u {
        return a - b;
    }
    return a * b;
}

#ifdef DEPTH_PREPASS
// Distorted two-texture material. The color and distortion amount are
// interpolated particle tracks. The falloff reads the opaque view depth.
fn distorted_alpha_program(in: Varyings) -> vec4<f32> {
    let noise = sample_raw(0u, in.uv01.xy).g;
    let mask = sample_raw(1u, in.uv01.zw).b;
    let offset = in.factors.y * (2.0 * noise - 1.0) * mask;
    let detail = sample_raw(1u, in.uv01.zw + vec2<f32>(0.0, offset));

    let color = mix(in.color1.rgb, in.color0.rgb, detail.r + detail.a * detail.a);
    let coverage = saturate(in.color1.a * detail.g * (detail.g + 2.0 * in.color0.a - 1.0) - 0.05);
    let depth = prepass_utils::prepass_depth(in.clip, 0u);
    let scene_z = view.clip_from_view[3][2] / max(depth, 1e-7);
    let soft_range = sf(0x5f4u);
    let soft = saturate((scene_z - in.factors.z) / max(soft_range, 1e-6));
    let ray = in.world - view.world_position;
    let facing = abs(dot(in.normal, ray) / max(length(ray), 1e-6));
    let alpha = in.factors.x * coverage * soft * smoothstep(0.3, 0.6, facing);
    return vec4<f32>(color, alpha);
}
#endif

@fragment
fn fragment(in: Varyings) -> @location(0) vec4<f32> {
#ifdef BOTW_CAMERA_FIELD_HAZE
    return camera_field_haze(in);
#else
#ifdef DEPTH_PREPASS
    if draw.shape.w == 4u {
        let out = distorted_alpha_program(in);
        if draw.shape.z != 0u && !(out.a > bitcast<f32>(draw.combiner[4].w)) {
            discard;
        }
        return out;
    }
#endif
    if draw.shape.w == 1u {
        let out = cloud_program(in);
        if draw.shape.z != 0u && out.a <= bitcast<f32>(draw.combiner[4].w) {
            discard;
        }
        return out;
    }
    var uv1 = in.uv01.zw;
    var uv2 = in.uv2;
    let t0 = sample_slot(0u, in.uv01.xy);
    // Shader type 2: texture 0's red and green move the other two.
    if combiner(16u) == 2u {
        let offset = (2.0 * t0.rg - 1.0) * sv2(0x100u);
        uv1 += offset;
        uv2 += offset;
    }
    let t1 = sample_slot(1u, uv1);
    let t2 = sample_slot(2u, uv2);

    // Textures combined (inputs 8–13, blends 2, 3, 5, 6).
    var tc = input_color(combiner(8u), t0.rgb);
    var ta = input_alpha(combiner(11u), t0.a);
    if ((draw.textures.x >> 1u) & 1u) != 0u {
        tc = blend_color(combiner(2u), tc, input_color(combiner(9u), t1.rgb));
        ta = blend_alpha(combiner(5u), ta, input_alpha(combiner(12u), t1.a));
    }
    if ((draw.textures.x >> 2u) & 1u) != 0u {
        tc = blend_color(combiner(3u), tc, input_color(combiner(10u), t2.rgb));
        ta = blend_alpha(combiner(6u), ta, input_alpha(combiner(13u), t2.a));
    }
    // The primitive's vertex colour (blends 4, 7; inputs 14, 15).
    if draw.shape.x != 4u {
        tc = blend_color(combiner(4u), tc, input_color(combiner(14u), in.vertex_color.rgb));
        ta = blend_alpha(combiner(7u), ta, input_alpha(combiner(15u), in.vertex_color.a));
    }

    let c0 = in.color0;
    let c1 = in.color1;
    var color: vec3<f32>;
    switch combiner(0u) {
        case 0u: { color = c0.rgb; }
        case 1u: { color = c0.rgb * tc; }
        case 2u: { color = c1.rgb + (c0.rgb - c1.rgb) * tc; }
        default: { color = c0.rgb * tc + c1.rgb; }
    }
    var a: f32;
    switch combiner(1u) {
        case 1u: { a = c0.a * c1.a * ta; }
        case 3u: { a = c1.a * (ta - c0.a); }
        case 4u: { a = c1.a * saturate((ta - c0.a) * 4.0); }
        default: { a = c0.a * ta; }
    }

    // Soft particles: the scene's depth behind (§8).
    var soft = 1.0;
    let soft_range = sf(0x5f4u);
#ifdef BOTW_FIELD_HAZE_REDUCED
    let depth = textureLoad(field_haze_depth, vec2<i32>(in.clip.xy), 0).r;
    let scene_z = mix(field_haze_planes.x, field_haze_planes.y, depth);
    if in.factors.z > scene_z { discard; }
    if soft_range > 0.0 {
        soft = saturate((scene_z - in.factors.z) / soft_range);
    }
#else
#ifdef DEPTH_PREPASS
    if soft_range > 0.0 {
        let depth = prepass_utils::prepass_depth(in.clip, 0u);
        let scene_z = view.clip_from_view[3][2] / max(depth, 1e-7);
        soft = saturate((scene_z - in.factors.z) / soft_range);
    }
#endif
#endif
    var alpha = in.factors.x * saturate(a) * soft;
    if draw.shape.z != 0u && alpha <= bitcast<f32>(draw.combiner[4].w) {
        discard;
    }

    if draw.swizzles.w == 2u {
#ifdef BOTW_FIELD_HAZE_UV_SLOT0
        return vec4<f32>(fract(in.uv01.xy), t0.a, 1.0);
#endif
#ifdef BOTW_FIELD_HAZE_UV_SLOT1
        return vec4<f32>(fract(uv1), t1.a, 1.0);
#endif
#ifdef BOTW_FIELD_HAZE_MATERIAL_FACTORS
        return vec4<f32>(c0.a * c1.a, ta, saturate(a), 1.0);
#else
#ifdef BOTW_FIELD_HAZE_ALPHA_FACTORS
        let material_alpha = saturate(a);
        return vec4<f32>(in.factors.x, material_alpha, in.factors.x * material_alpha, 1.0);
#else
#ifdef BOTW_FIELD_HAZE_FRAGMENT_COUNT
        // Count the fragments that survive the normal depth and alpha tests.
        return vec4<f32>(1.0);
#else
#ifdef BOTW_FIELD_HAZE_MATERIAL_ALPHA_PROBE
        // Use the stock discard and export opacity before the soft-depth falloff.
        return vec4<f32>(vec3<f32>(1.0), in.factors.x * saturate(a));
#else
#ifdef BOTW_FIELD_HAZE_ALPHA_PROBE
        // SrcAlpha/One blending turns unit RGB into the accumulated opacity probe.
        return vec4<f32>(vec3<f32>(1.0), alpha);
#else
        // PS302 multiplies the material by the authored vertex color, then
        // uses analyzer light plus a shadow-weighted cubemap lobe.
        let look = read_look(look_texture);
        var cube_shadow = in.factors.w;
#ifdef BOTW_FIELD_HAZE_SHADOW_TARGET
        cube_shadow = field_haze_shadow_target(in.particle_center, cube_shadow);
#endif
        let cube_weight = look.light[0].z * dyn.reserved[0].y * (1.0 - cube_shadow);
        var cube_light: vec3<f32>;
        if look.light[1].w > 0.5 {
            cube_light = look.light[1].rgb;
        } else {
            cube_light = cube_at(normalize(in.normal), 0.0);
        }
        let light = custom_light(in) + cube_weight * cube_light;
        return vec4<f32>(c0.rgb * in.vertex_color.rgb * light, alpha);
#endif
#endif
#endif
#endif
#endif
    }

    // Custom shader 3: ambient light from the analyzer's table, between
    // its sky up and down by the height on screen (the game takes it per
    // vertex), then the scene's fog.
    // Emitters with F1 & 0x40 (Chemical_Fire, Chemical_Fire_Grass, Fire_Loop, ...)
    // or F1 & 0x200 (EnvFireArea_Lv1/Lv2 volcanic sparks, CylinderLight, Star)
    // are self-illuminated HDR emissive emitters and skip scene diffuse lighting.
    if draw.shape.y == 3u {
        if (dyn.count.w & 0x240u) == 0u {
            var light = custom_light(in);
            // F1 & 0x1: plus the cube map's light along the normal,
            // `cus1[0x01C]·reserved[0x004]·cube(N, cus1[0x010])` (both cus1
            // terms 1 and 0 in ordinary play).
            // SI-EFX-26: the scene's cube map stands for drawCtx+0x18[CSDP[0x28]].
            if (dyn.count.w & 1u) != 0u {
                light += dyn.reserved[0].y * cube_at(normalize(in.normal), 0.0);
            }
            color *= light;
        }
        let look = read_look_at(look_texture, in.world);
        let view_dir = normalize(in.world - view.world_position);
        color = apply_haze(look, color, in.world, view_dir);
    }
    return vec4<f32>(color, alpha);
#endif
}
#endif
