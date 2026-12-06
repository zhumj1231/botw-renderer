//! Playing [`EffectSet`]s: each gets the library's simulation of its
//! emitter set ([`EmitterSetSim`]) once its effect file is read, steps it
//! every frame (30 steps a second, as the game's frame-rate scale) and
//! draws each visible emitter with live particles as a child mesh entity
//! (`draw.rs`).

use std::collections::HashMap;
use std::path::PathBuf;
use std::sync::Arc;

use asset_format::effects::{self as fx, EffectTables};
use bevy::asset::RenderAssetUsages;
use bevy::camera::visibility::NoFrustumCulling;
use bevy::light::{NotShadowCaster, NotShadowReceiver};
use bevy::prelude::*;
use bevy::render::storage::ShaderBuffer;
use bevy::tasks::{AsyncComputeTaskPool, Task, block_on, poll_once};
use bevy::time::Virtual;

use super::draw::Extra;
use super::draw::{
    DYNAMIC_BYTES, DrawParams, ParticleKey, ParticleMaterial, dynamic_bytes, particle_bytes,
    particles_mesh, sampler,
};
use super::gpu::{EmitterDynamic, ParticleAttr};
use super::random::SeadRandom;
use super::sim::{EmitterSetSim, EmitterView, SetParams, StreamOutEnv};
use super::{CameraWeatherEffect, EffectData, EffectLibrary, EffectSet};
use crate::camera::MainView;
use crate::deferred_light::CubeMean;
use crate::look::LookTexture;

/// What every set shares: the library's tables and the game's random.
#[derive(Resource)]
pub struct EffectRuntime {
    tables: Option<Arc<EffectTables>>,
    task: Option<Task<Option<EffectTables>>>,
    /// The game's random for emitter seeds (`DAT_10597bf4`).
    random: SeadRandom,
    /// Per baked emitter: its static block and draw switches on the GPU.
    gpu: HashMap<usize, Arc<EmitterGpu>>,
    /// Images by (file, texture id, sampler).
    images: HashMap<(usize, u32, [u8; 4]), Handle<Image>>,
    white: Option<Handle<Image>>,
    /// Running emitters and live particles (the overlay).
    pub emitters: usize,
    pub particles: usize,
    heights: crate::heights::HeightSampler,
    /// The particle manager's smoothed wind speed (`PtclMgr+0x6f7c`) and
    /// its sheltered one (`+0x6f78`).
    wind: [f32; 2],
    near_rain_last_calc: bool,
    hide_field_snow_draw: bool,
}

impl EffectRuntime {
    pub fn new(assets: PathBuf, seed: u32, heights: crate::heights::HeightSampler) -> Self {
        let path = assets.join(fx::TABLES);
        let task = path.exists().then(|| {
            AsyncComputeTaskPool::get().spawn(async move {
                asset_format::read_ron::<EffectTables>(&path)
                    .inspect_err(|e| warn!("effect tables: {e}"))
                    .ok()
            })
        });
        Self {
            tables: None,
            task,
            random: SeadRandom::new(seed),
            gpu: HashMap::new(),
            images: HashMap::new(),
            white: None,
            emitters: 0,
            particles: 0,
            heights,
            wind: [0.0; 2],
            near_rain_last_calc: std::env::var_os("BOTW_NEAR_RAIN_WARM_LAST_CALC")
                .is_some_and(|value| value == "1"),
            hide_field_snow_draw: std::env::var_os("BOTW_HIDE_FIELD_SNOW_DRAW")
                .is_some_and(|value| value == "1"),
        }
    }

    pub fn is_loading(&self) -> bool {
        self.task.is_some()
    }
}

struct EmitterGpu {
    statics: Handle<ShaderBuffer>,
    textures: [Handle<Image>; 3],
    draw: DrawParams,
    key: ParticleKey,
    /// The particle's shape (the primitive), if not the quad.
    shape: Option<fx::Primitive>,
}

/// A set's simulation and its emitters' draw entities (children).
#[derive(Component)]
pub struct SetRun {
    sim: EmitterSetSim,
    draws: Vec<Entity>,
    faded: bool,
    mask_frame_remainder: f32,
    tracks_wind_uv: bool,
    wind_uv: Vec2,
    near_haze_last_calc: bool,
    warm_report: Option<PathBuf>,
}

/// One emitter's draw entity.
#[derive(Component)]
pub struct EmitterDraw {
    particles: Handle<ShaderBuffer>,
    dynamic: Handle<ShaderBuffer>,
    /// The mesh holds this many particles of this emitter's shape.
    capacity: usize,
    emitter: usize,
    mesh: Handle<Mesh>,
    material: Handle<ParticleMaterial>,
}

#[derive(Clone, Copy, PartialEq, Eq, Hash)]
pub(crate) enum HazeStage {
    Mask,
    Effect,
    FieldHaze,
    NearFieldHaze,
    DistantFieldHaze,
}

#[derive(Resource, Clone, Default, bevy::render::extract_resource::ExtractResource)]
pub(crate) struct HazeDraws(pub Vec<(HazeStage, Handle<Mesh>, ParticleMaterial)>);

fn set_params(
    set: &EffectSet,
    probe: Option<&super::FieldHazePlusProbe>,
    camera_effect: Option<&CameraWeatherEffect>,
) -> SetParams {
    SetParams {
        scale: set.scale,
        offset: set.offset,
        color: Vec4::new(
            set.color.x,
            set.color.y,
            set.color.z,
            set.color.w * set.alpha,
        ),
        emission_ratio: set.emission_rate,
        interval_scale: set.emission_interval,
        life_scale: set.life_scale,
        project_spawn_to_terrain: probe.is_some_and(|probe| probe.ground_projection)
            || matches!(camera_effect, Some(CameraWeatherEffect::DistantFieldHaze)),
        initial_lcg_seed: probe.and_then(|probe| probe.lcg_seed),
        emission_scale: Vec3::splat(set.emission_scale),
        ..default()
    }
}

#[allow(clippy::too_many_arguments)]
pub fn run_sets(
    mut commands: Commands,
    real: Res<Time>,
    virtual_time: Res<Time<Virtual>>,
    settings: Res<super::EffectRenderSettings>,
    mut library: ResMut<EffectLibrary>,
    mut runtime: ResMut<EffectRuntime>,
    mut sets: Query<(
        Entity,
        &EffectSet,
        &GlobalTransform,
        Option<&mut SetRun>,
        Option<&super::FieldHazePlusProbe>,
        Option<&CameraWeatherEffect>,
        Option<&super::EffectProbeWarmup>,
        Option<&super::InitiallyBurningEffect>,
    )>,
    draws: Query<&EmitterDraw>,
    mut uploads: ResMut<super::upload::EffectUploads>,
    haze: (ResMut<HazeDraws>, Res<super::LiveHazeStrength>),
    camera: Query<&GlobalTransform, With<MainView>>,
    look: Res<LookTexture>,
    means: Res<CubeMean>,
    assets: (
        ResMut<Assets<Mesh>>,
        ResMut<Assets<ParticleMaterial>>,
        ResMut<Assets<ShaderBuffer>>,
        ResMut<Assets<Image>>,
    ),
    grass_wind: Option<Res<crate::grass::GrassWind>>,
    warm_precipitation: Option<Res<super::WarmPrecipitation>>,
) {
    let (mut haze_draws, live_haze) = haze;
    let (mut meshes, mut materials, mut buffers, mut images) = assets;
    haze_draws.0.clear();
    if let Some(task) = &mut runtime.task
        && let Some(tables) = block_on(poll_once(task))
    {
        runtime.task = None;
        runtime.tables = tables.map(Arc::new);
    }
    let Some(tables) = runtime.tables.clone() else {
        return;
    };
    let Ok(camera) = camera.single() else {
        return;
    };
    let eye = camera.translation();
    let camera_rotation = camera.rotation();
    let resident = library.resident();
    let frames = real.delta_secs() * 30.0;
    uploads.0.clear();
    let env = stream_out_env(&mut runtime, grass_wind.as_deref(), frames);
    let (mut emitter_count, mut particle_count) = (0, 0);
    for (entity, set, transform, run, field_haze_probe, camera_effect, probe_warmup, burning) in
        &mut sets
    {
        let camera_precipitation =
            matches!(camera_effect, Some(CameraWeatherEffect::Precipitation));
        let field_snow = camera_precipitation && set.set.as_ref() == "FieldSnow";
        let warm_camera_effect = camera_effect.is_some() && warm_precipitation.is_some();
        if warm_camera_effect && set.fading {
            // Old Camera ELink branches cannot age out with the scene clock paused.
            debug!("discarding expired screenshot weather effect {}", set.set);
            commands.entity(entity).despawn();
            continue;
        }
        let matrix = transform.affine();
        let Some(mut run) = run else {
            // Start once the file (and the resident one) is read.
            let (Some(file), Some(_)) = (library.get(&set.file), resident.as_ref()) else {
                continue;
            };
            let Some(index) = file.file.sets.iter().position(|s| *s.name == *set.set) else {
                warn_once!("effect {}: no emitter set {}", set.file, set.set);
                commands.entity(entity).despawn();
                continue;
            };
            // Frozen captures represent a scene already loaded at a fixed time.
            let frozen_burn = burning.filter(|_| virtual_time.is_paused());
            let should_warm = field_haze_probe.is_some_and(|probe| probe.warm)
                || warm_camera_effect
                || frozen_burn.is_some();
            let mask_warmup = (warm_camera_effect && set.set.as_ref() == "VolumeMaskAdd01test")
                .then(camera_mask_warmup)
                .flatten();
            let haze_warmup = if warm_camera_effect {
                match camera_effect {
                    Some(CameraWeatherEffect::NearFieldHaze) => {
                        haze_warmup("BOTW_NEAR_FIELD_HAZE_WARMUP")
                    }
                    Some(CameraWeatherEffect::DistantFieldHaze)
                        if set.set.as_ref() == "FieldHaze_Lv04" =>
                    {
                        haze_warmup("BOTW_DISTANT_FIELD_HAZE_WARMUP")
                    }
                    _ => None,
                }
            } else {
                None
            };
            let near_haze_phase = haze_warmup.is_some()
                && matches!(camera_effect, Some(CameraWeatherEffect::NearFieldHaze));
            let warmup = mask_warmup
                .map(|(ticks, _)| ticks)
                .or_else(|| haze_warmup.map(|(ticks, _, _)| ticks))
                .or_else(|| probe_warmup.map(|probe| probe.ticks))
                .or_else(|| {
                    should_warm.then(|| {
                        file.file.sets[index]
                            .emitters
                            .iter()
                            .map(|emitter| emitter.params.life)
                            .max()
                            .unwrap_or(0)
                            .min(480)
                    })
                });
            let tracks_wind_uv = file.file.sets[index]
                .emitters
                .iter()
                .any(|emitter| emitter.params.custom_switches[1] & 0x40 != 0);
            // Explicit probe seeds keep A/B captures independent of asynchronous effect loads.
            let seed = probe_warmup
                .and_then(|probe| probe.random_seed)
                .or_else(|| frozen_burn.map(|burn| burn.0));
            let mut local_random = probe_warmup
                .and_then(|probe| probe.random_state)
                .map(SeadRandom::from_state)
                .or_else(|| seed.map(SeadRandom::new));
            let trace_fog01 = should_warm
                && matches!(
                    set.set.as_ref(),
                    "FieldHaze_Plus" | "VolumeMaskFog01" | "VolumeMaskAdd01test"
                )
                && std::env::var_os("BOTW_TRACE_FOG01_WARMUP").as_deref() == Some("1".as_ref());
            let trace_field_snow = field_snow
                && should_warm
                && std::env::var_os("BOTW_FIELD_SNOW_WARM_REPORT").is_some();
            let uses_local_random = local_random.is_some();
            let random = local_random.as_mut().unwrap_or(&mut runtime.random);
            let sead_before = (trace_fog01 || trace_field_snow).then(|| random.state());
            let set_random = random.next();
            let mut params = set_params(set, field_haze_probe, camera_effect);
            if let Some((_, seed)) = mask_warmup {
                params.initial_lcg_seed = Some(seed);
            }
            if let Some((_, seed, life_scale)) = haze_warmup {
                params.initial_lcg_seed = Some(seed);
                params.life_scale = life_scale;
            }
            if near_haze_phase
                && std::env::var_os("BOTW_NEAR_FIELD_HAZE_WARM_GROUND").as_deref()
                    == Some("1".as_ref())
            {
                params.project_spawn_to_terrain = true;
            }
            if camera_precipitation && set.set.as_ref() == "FieldRain01" {
                params.initial_lcg_seed = warm_precipitation
                    .as_deref()
                    .and_then(|options| options.near_rain_seed);
            }
            let replay = warm_camera_effect
                .then(|| camera_warmup_state(set.set.as_ref()))
                .flatten()
                .map(|state| (state, file.clone(), params.clone()));
            let mut sim = EmitterSetSim::new(
                file,
                index,
                matrix,
                params,
                tables.clone(),
                random,
                set_random,
            );
            if let Some(before) = sead_before {
                let trace = serde_json::json!({
                    "set": set.set.as_ref(),
                    "local": uses_local_random,
                    "before": before,
                    "set_random": set_random,
                    "after": random.state(),
                    "warmup_ticks": warmup,
                });
                if trace_field_snow {
                    info!("FieldSnow warmup SEAD {trace}");
                } else {
                    info!("Fog01 warmup SEAD {trace}");
                }
            }
            if let Some((state, file, params)) = replay {
                // The ordinary construction above advances the shared stream.
                // Replace only this set's simulation with the diagnostic state.
                let mut replay_random = SeadRandom::from_state(state);
                let replay_set_random = replay_random.next();
                sim = EmitterSetSim::new(
                    file,
                    index,
                    matrix,
                    params,
                    tables.clone(),
                    &mut replay_random,
                    replay_set_random,
                );
                let trace = serde_json::json!({
                    "set": set.set.as_ref(),
                    "before": state,
                    "set_random": replay_set_random,
                    "after": replay_random.state(),
                });
                if field_snow {
                    info!("FieldSnow replay SEAD {trace}");
                } else {
                    info!("Fog01 replay SEAD {trace}");
                }
            }
            if let Some(warmup) = warmup {
                // The fixed-camera runner pauses virtual time. Give this diagnostic
                // one authored lifetime before capturing the steady batch.
                let step = field_haze_probe.map_or(1, |probe| probe.warm_step);
                let warmup = field_haze_probe
                    .and_then(|probe| probe.warm_time)
                    .unwrap_or(warmup);
                let mut remaining = warmup;
                let mut warm_env = env.clone();
                if let Some(probe) = field_haze_probe {
                    warm_env.disable_depth_collision =
                        probe.warm_collision == super::WarmCollision::Disabled;
                    if probe.warm_collision == super::WarmCollision::ViewRay {
                        warm_env.collision_view = Some((eye, camera_rotation * -Vec3::Z));
                    }
                }
                let warm_wind = if camera_precipitation {
                    warm_precipitation
                        .as_deref()
                        .and_then(|options| options.wind)
                } else if near_haze_phase {
                    super::read_warm_wind("BOTW_NEAR_FIELD_HAZE_WARM_WIND")
                } else {
                    field_haze_probe.and_then(|probe| probe.warm_wind)
                };
                if let Some([open, sheltered, x, z]) = warm_wind {
                    warm_env.wind_speed = open;
                    warm_env.sheltered_wind_speed = sheltered;
                    warm_env.wind_direction = Vec3::new(x, 0.0, z);
                    info!(
                        "{} warmup uses mapped wind {open}, {sheltered}, direction ({x}, {z})",
                        set.set
                    );
                }
                let turn_per_tick = warm_precipitation
                    .as_deref()
                    .filter(|options| camera_precipitation && options.wind.is_some())
                    .map_or(0.0, |options| options.wind_turn_per_tick);
                let haze_wind_history = if field_haze_probe.is_some() {
                    super::read_wind_history("BOTW_FIELD_HAZE_WARM_WIND_HISTORY")
                } else if mask_warmup.is_some() {
                    super::read_wind_history("BOTW_CAMERA_MASK_WIND_HISTORY")
                } else {
                    Vec::new()
                };
                if !haze_wind_history.is_empty() {
                    info!(
                        "{} warmup uses {} mapped wind intervals",
                        set.set,
                        haze_wind_history.len()
                    );
                }
                sim.set_stream_out_env(warm_env.clone());
                while remaining > 0 {
                    let advance = step.min(remaining);
                    let ticks_before_capture = remaining - advance;
                    if let Some((_, [open, sheltered, x, z])) = haze_wind_history
                        .iter()
                        .rfind(|(ticks, _)| *ticks <= ticks_before_capture)
                    {
                        let mut tick_env = warm_env.clone();
                        tick_env.wind_speed = *open;
                        tick_env.sheltered_wind_speed = *sheltered;
                        tick_env.wind_direction = Vec3::new(*x, 0.0, *z);
                        sim.set_stream_out_env(tick_env);
                    } else if turn_per_tick != 0.0 {
                        let end = warm_env.wind_direction.xz();
                        let direction =
                            Vec2::from_angle(-turn_per_tick * ticks_before_capture as f32)
                                .rotate(end);
                        let mut tick_env = warm_env.clone();
                        tick_env.wind_direction = Vec3::new(direction.x, 0.0, direction.y);
                        sim.set_stream_out_env(tick_env);
                    }
                    sim.step(advance as f32, eye);
                    remaining -= advance;
                }
                let count: usize = sim.views().iter().map(|view| view.particles.len()).sum();
                info!(
                    "{} warmed for {warmup} ticks at step {step}: {count} particles",
                    set.set
                );
            }
            commands.entity(entity).insert(SetRun {
                sim,
                draws: Vec::new(),
                faded: false,
                mask_frame_remainder: 0.0,
                tracks_wind_uv,
                wind_uv: field_haze_probe
                    .and_then(|probe| probe.warm_uv_wind)
                    .unwrap_or_default(),
                near_haze_last_calc: near_haze_phase,
                warm_report: warmup.and_then(|_| {
                    let variable = if field_haze_probe.is_some() {
                        "BOTW_FIELD_HAZE_WARM_REPORT"
                    } else if warm_camera_effect && set.set.as_ref() == "VolumeMaskAdd01test" {
                        "BOTW_CAMERA_MASK_WARM_REPORT"
                    } else if warm_camera_effect && set.set.as_ref() == "VolumeMaskFog01" {
                        "BOTW_CAMERA_FOG01_WARM_REPORT"
                    } else if field_snow {
                        "BOTW_FIELD_SNOW_WARM_REPORT"
                    } else if warm_camera_effect
                        && matches!(camera_effect, Some(CameraWeatherEffect::NearFieldHaze))
                    {
                        "BOTW_NEAR_FIELD_HAZE_WARM_REPORT"
                    } else if probe_warmup.is_some() {
                        "BOTW_AUTHORED_EFFECT_WARM_REPORT"
                    } else {
                        return None;
                    };
                    std::env::var_os(variable).map(PathBuf::from)
                }),
            });
            continue;
        };
        let run = &mut *run;
        let params = set_params(set, field_haze_probe, camera_effect);
        if run.sim.params() != &params {
            run.sim.update_params(|p| *p = params);
        }
        run.sim.set_matrix(matrix);
        run.sim.set_stream_out_env(env.clone());
        if run.tracks_wind_uv && frames > 0.0 {
            let right = camera_rotation * Vec3::X;
            let right = Vec2::new(right.x, right.z).normalize_or_zero();
            let cross = right.dot(Vec2::new(env.wind_direction.x, env.wind_direction.z));
            run.wind_uv +=
                Vec2::new(cross, -(1.0 - cross.abs())) * runtime.wind[0] * (0.05 * frames);
        }
        if set.fading && !run.faded {
            run.sim.fade();
            run.faded = true;
        }
        if live_haze.0.is_some() && set.set.as_ref() == "VolumeMaskAdd01test" {
            // Emission attempts happen once per Calc. At low host FPS, a
            // single large step advances life but skips emission attempts.
            run.mask_frame_remainder += frames;
            let ticks = run.mask_frame_remainder.floor();
            run.mask_frame_remainder -= ticks;
            for _ in 0..ticks as u32 {
                run.sim.step(1.0, eye);
            }
        } else {
            run.sim.step(frames, eye);
        }
        if !run.sim.alive() {
            commands.entity(entity).despawn();
            continue;
        }

        // Draw entities for the visible emitters, in draw order.
        let near_haze_last_calc = run.near_haze_last_calc && frames == 0.0;
        let views: Vec<_> = run
            .sim
            .views()
            .into_iter()
            .filter(|v| {
                v.visible
                    && !v.particles.is_empty()
                    && settings.draws(v.emitter.params.custom_shader)
            })
            .collect();
        let report_multiple = field_snow
            || (warm_camera_effect
                && matches!(set.set.as_ref(), "VolumeMaskFog01" | "VolumeMaskAdd01test"));
        if (views.len() == 1 || ((probe_warmup.is_some() || report_multiple) && !views.is_empty()))
            && let Some(path) = run.warm_report.take()
        {
            let report = if probe_warmup.is_some() || views.len() > 1 {
                let emitters = views.iter().map(|view| {
                    serde_json::json!({
                        "name": view.emitter.name,
                        "state": warm_particle_report(view, view.dynamic.frame.x),
                    })
                }).collect::<Vec<_>>();
                serde_json::json!({ "emitters": emitters })
            } else {
                let view = &views[0];
                let frame = view.dynamic.frame.x - if near_haze_last_calc { 1.0 } else { 0.0 };
                warm_particle_report(view, frame)
            };
            if let Err(error) = std::fs::write(&path, report.to_string()) {
                warn!("Writing warm particle report {path:?} failed: {error}");
            }
        }
        emitter_count += views.len();
        let Some(file) = library.get(&set.file) else {
            continue;
        };
        while run.draws.len() < views.len() {
            let child = commands
                .spawn((
                    Name::new("particles"),
                    Transform::IDENTITY,
                    Visibility::Hidden,
                    NoFrustumCulling,
                    NotShadowCaster,
                    NotShadowReceiver,
                    ChildOf(entity),
                ))
                .id();
            run.draws.push(child);
            // Filled next frame, once the entity exists.
        }
        for (i, &child) in run.draws.iter().enumerate() {
            let Some(view) = views.get(i) else {
                commands.entity(child).insert(Visibility::Hidden);
                continue;
            };
            particle_count += view.particles.len();
            let key = view.emitter as *const fx::Emitter as usize;
            let gpu = gpu_for(
                &mut runtime,
                key,
                view.emitter,
                &file,
                resident.as_deref(),
                &mut buffers,
                &mut images,
            );
            let count = view.particles.len();
            let p = &view.emitter.params;
            // The area loop draws the emitter several times (the copies
            // share one mesh: copy k holds particles k·capacity…).
            let copies = p
                .area_loop
                .as_ref()
                .map_or(1, |a| ((a.extra_draws + 1.0).trunc() as usize).max(1));
            let reuse = draws
                .get(child)
                .is_ok_and(|d| d.emitter == key && d.capacity >= count);
            let (particles, dynamic, mesh, material, capacity) = if reuse {
                let draw = draws.get(child).unwrap();
                (
                    draw.particles.id(),
                    draw.dynamic.id(),
                    draw.mesh.clone(),
                    draw.material.clone(),
                    draw.capacity,
                )
            } else {
                // A new emitter here, or more particles than the buffers
                // hold: new buffers, mesh and material.
                let capacity = count.next_power_of_two().max(16);
                let (mesh, vertices) = particles_mesh(gpu.shape.as_ref(), capacity * copies);
                let mut draw_params = gpu.draw;
                draw_params.shape.x = vertices;
                let usage = RenderAssetUsages::default();
                let particles = buffers.add(ShaderBuffer::new(
                    &vec![0; capacity * std::mem::size_of::<ParticleAttr>()],
                    usage,
                ));
                let dynamic = buffers.add(ShaderBuffer::new(&[0; DYNAMIC_BYTES], usage));
                let material = materials.add(ParticleMaterial {
                    statics: gpu.statics.clone(),
                    particles: particles.clone(),
                    dynamic: dynamic.clone(),
                    draw: draw_params,
                    tex0: gpu.textures[0].clone(),
                    tex1: gpu.textures[1].clone(),
                    tex2: gpu.textures[2].clone(),
                    look: look.0.clone(),
                    means: means.0.clone(),
                    key: gpu.key,
                });
                let mesh = meshes.add(mesh);
                let ids = (
                    particles.id(),
                    dynamic.id(),
                    mesh.clone(),
                    material.clone(),
                    capacity,
                );
                commands.entity(child).insert((
                    Mesh3d(mesh.clone()),
                    MeshMaterial3d(material.clone()),
                    EmitterDraw {
                        particles,
                        dynamic,
                        capacity,
                        emitter: key,
                        mesh,
                        material,
                    },
                ));
                ids
            };
            uploads
                .0
                .push((particles, particle_bytes(view.particles).into()));
            let mut extra = extra_for(p, &view.dynamic, eye, camera_rotation);
            extra.cut.y = run.wind_uv.x;
            extra.cut.z = run.wind_uv.y;
            let counts = [
                count as u32,
                capacity as u32,
                copies as u32,
                p.custom_switches[1],
            ];
            let mut draw_dynamic = view.dynamic;
            draw_dynamic.frame.y = probe_warmup
                .and_then(|probe| probe.texture_scroll_age_frames)
                .unwrap_or(-1.0);
            draw_dynamic.frame.z = probe_warmup
                .and_then(|probe| probe.scale_wave_age_frames)
                .unwrap_or(-1.0);
            if near_haze_last_calc
                || (runtime.near_rain_last_calc
                    && camera_precipitation
                    && warm_precipitation.is_some()
                    && frames == 0.0
                    && set.set.as_ref() == "FieldRain01"
                    && view.emitter.name == "rain_near")
            {
                // Compare the native age buckets using the last warmup Calc clock.
                draw_dynamic.frame.x -= 1.0;
            }
            uploads
                .0
                .push((dynamic, dynamic_bytes(&draw_dynamic, counts, &extra).into()));
            let haze_stage = if matches!(camera_effect, Some(CameraWeatherEffect::NearFieldHaze))
                && p.vertex_program == "01516f62f96a0794cdb78069a22145de4d8043d1"
                && p.pixel_program == "020916ca4d1175e8281259c4d9b69c2cd2cdeb89"
            {
                debug_once!("Near FieldHaze selected by the baked shader pair ({count} particles)");
                Some(HazeStage::NearFieldHaze)
            } else if matches!(camera_effect, Some(CameraWeatherEffect::DistantFieldHaze))
                && p.vertex_program == "54e8848934daeac14a29ac57222ffd8dc7734fe5"
                && p.pixel_program == "9498454f270201fbaaa5d5874ff630192e08b36f"
            {
                debug_once!("Distant FieldHaze selected by the baked shader pair ({count} particles)");
                Some(HazeStage::DistantFieldHaze)
            } else if field_haze_probe.is_some_and(|probe| probe.reduced) {
                Some(HazeStage::FieldHaze)
            } else {
                live_haze.0.and_then(|_| match p.pixel_program.get(..12) {
                    Some("47897e0ca792") => Some(HazeStage::Mask),
                    Some("e76f4107e1bc") => Some(HazeStage::Effect),
                    _ => None,
                })
            };
            if let Some(stage) = haze_stage {
                if let Some(material) = materials.get(&material) {
                    haze_draws.0.push((stage, mesh, material.clone()));
                }
                commands.entity(child).insert(Visibility::Hidden);
                continue;
            }
            // Emitters of a set draw in creation order (the game sorts sets,
            // not emitters): each later one sits a centimetre nearer the
            // camera for Bevy's transparent sort.
            let sort_axis = if camera_precipitation && set.set.as_ref() == "FieldRain01" {
                // Camera emitters can share the eye position. View +Z
                // raises Bevy's sort key even when their radial offset is zero.
                camera_rotation * Vec3::Z
            } else {
                (eye - transform.translation()).normalize_or_zero()
            };
            let towards_eye = sort_axis * (0.01 * i as f32);
            let local = matrix.inverse().transform_vector3(towards_eye);
            let visibility = if field_snow && runtime.hide_field_snow_draw {
                Visibility::Hidden
            } else {
                Visibility::Inherited
            };
            commands
                .entity(child)
                .insert((visibility, Transform::from_translation(local)));
        }
    }
    runtime.emitters = emitter_count;
    runtime.particles = particle_count;
}

fn gpu_for(
    runtime: &mut EffectRuntime,
    key: usize,
    emitter: &fx::Emitter,
    file: &EffectData,
    resident: Option<&EffectData>,
    buffers: &mut Assets<ShaderBuffer>,
    images: &mut Assets<Image>,
) -> Arc<EmitterGpu> {
    if let Some(gpu) = runtime.gpu.get(&key) {
        return gpu.clone();
    }
    let p = &emitter.params;
    let light = light_family(&p.vertex_program);
    // The measured localized-haze program uses point mip selection for
    // both alpha textures with linear filtering within each level.
    let field_haze_point_mips = light == 2
        && p.pixel_program.starts_with("5b102f169c83")
        && std::env::var_os("BOTW_FIELD_HAZE_POINT_MIPS").as_deref() == Some("1".as_ref());
    let mut static_bytes = std::borrow::Cow::Borrowed(file.block(emitter.static_block));
    // GameResident VS 540 (142924 E13266) does not read the velocity
    // stretch coefficient, although the authored emitter stores 1 there.
    if p.vertex_program == "fba60c9213a1d906e6ccc398dd0986b28e8adce4"
        && let Some(stretch) = static_bytes.to_mut().get_mut(0x5f0..0x5f4)
    {
        stretch.fill(0);
    }
    let statics = buffers.add(ShaderBuffer::new(
        static_bytes.as_ref(),
        RenderAssetUsages::default(),
    ));
    let white = runtime
        .white
        .get_or_insert_with(|| images.add(Image::default()))
        .clone();
    let mut present = [false; 3];
    let textures = std::array::from_fn(|s| {
        let Some(smp) = &emitter.samplers[s] else {
            return white.clone();
        };
        let source = if smp.resident { resident } else { Some(file) };
        let Some(source) = source else {
            return white.clone();
        };
        let Some(base) = source.images.get(&smp.texture) else {
            return white.clone();
        };
        present[s] = true;
        let point_mips = field_haze_point_mips && s < 2;
        let cache = (
            source as *const EffectData as usize,
            smp.texture,
            [smp.wrap[0], smp.wrap[1], smp.filter, u8::from(point_mips)],
        );
        runtime
            .images
            .entry(cache)
            .or_insert_with(|| {
                let mut image = images.get(base).cloned().unwrap_or_default();
                image.sampler = sampler(smp, point_mips);
                images.add(image)
            })
            .clone()
    });
    let shape = p
        .primitive
        .and_then(|id| {
            file.file
                .primitive(id)
                .or_else(|| resident?.file.primitive(id))
        })
        .cloned();
    let mut draw = DrawParams::new(p, present, 4);
    draw.shape.w = program_family(&p.pixel_program);
    if present[0]
        && present[1]
        && p.custom_shader == 3
        && p.custom_switches == [0, 16]
        && p.vertex_program == "605aea28394d377780d2f82f938014e22ccc23fe"
        && p.pixel_program == "3df8378c3bc0363ba7331bd25525ea08ef8a6252"
        && std::env::var_os("BOTW_PARTICLE_DISTORTED_ALPHA").as_deref() != Some("0".as_ref())
    {
        draw.shape.w = 4;
    }
    draw.textures.y = super::programs::distance_scale(&p.vertex_program);
    // Flake_Near and the other mesh variants read authored UVs from their vertex streams.
    draw.textures.z = u32::from(
        matches!(
            p.vertex_program.get(..12),
            Some("ef1612941174" | "e473e0260a86")
        ) || draw.shape.w == 4,
    );
    draw.swizzles.w = light;
    for (s, smp) in emitter.samplers.iter().enumerate() {
        let Some(smp) = smp else { continue };
        let source = if smp.resident { resident } else { Some(file) };
        if let Some(sw) = source.and_then(|f| f.swizzles.get(&smp.texture)) {
            draw.swizzles[s] = u32::from_le_bytes(*sw);
        }
    }
    let gpu = Arc::new(EmitterGpu {
        statics,
        textures,
        draw,
        key: ParticleKey::new(p),
        shape,
    });
    runtime.gpu.insert(key, gpu.clone());
    gpu
}

/// The area loop's box and the custom parameters
/// (docs/research/eft-custom-blocks.md §2.3, §3).
fn extra_for(p: &fx::EmitterParams, dynamic: &EmitterDynamic, eye: Vec3, camera: Quat) -> Extra {
    let mut extra = Extra::default();
    for (k, v) in p.custom_params.iter().take(32).enumerate() {
        extra.reserved[k / 4][k % 4] = *v;
    }
    let Some(a) = &p.area_loop else {
        return extra;
    };
    // `0x03b5ee80`: the box's Euler rotation.
    let [rx, ry, rz] = a.rotation;
    let rotation = Mat4::from_quat(Quat::from_euler(EulerRot::ZYX, rz, ry, rx));
    let area = if a.follows_camera {
        // Centred `centre` in camera space in front of the eye.
        Mat4::from_translation(eye + camera * Vec3::from(a.centre)) * rotation
    } else {
        let srt = &dynamic.srt;
        let emitter = Mat4::from_cols(
            Vec4::new(srt[0].x, srt[1].x, srt[2].x, 0.0),
            Vec4::new(srt[0].y, srt[1].y, srt[2].y, 0.0),
            Vec4::new(srt[0].z, srt[1].z, srt[2].z, 0.0),
            Vec4::new(srt[0].w, srt[1].w, srt[2].w, 1.0),
        );
        emitter * Mat4::from_translation(Vec3::from(a.centre)) * rotation
    };
    extra.area = area;
    extra.area_inverse = area.inverse();
    extra.step = Vec3::from(a.step).extend(0.0);
    extra.fade = Vec3::from(a.fade).extend(0.0);
    extra.half_size = Vec3::from(a.half_size).extend(a.cut_mode as f32);
    extra.cut = Vec4::new(a.cut_height, 0.0, 0.0, 0.0);
    extra
}

/// Select a fixed-camera phase using the normal particle simulation.
fn haze_warmup(variable: &str) -> Option<(i32, u32, f32)> {
    let value = std::env::var(variable).ok()?;
    let mut fields = value.split(',').map(str::trim);
    let ticks = fields.next().and_then(|v| v.parse::<i32>().ok());
    let seed = fields.next().and_then(|v| u32::from_str_radix(v, 16).ok());
    let life = fields.next().and_then(|v| v.parse::<f32>().ok());
    if let (Some(ticks), Some(seed), Some(life), None) = (ticks, seed, life, fields.next())
        && (1..=1920).contains(&ticks)
        && life > 0.0
        && life <= 1.0
    {
        return Some((ticks, seed, life));
    }
    warn_once!("{variable} expects ticks (1–1920), hex seed and life scale (0–1]");
    None
}

fn camera_mask_warmup() -> Option<(i32, u32)> {
    let value = std::env::var("BOTW_CAMERA_MASK_WARMUP").ok()?;
    if let Some((ticks, seed)) = value.split_once(',')
        && let (Ok(ticks), Ok(seed)) = (ticks.parse::<i32>(), u32::from_str_radix(seed, 16))
        && (1..=480).contains(&ticks)
    {
        return Some((ticks, seed));
    }
    warn!("BOTW_CAMERA_MASK_WARMUP needs ticks (1–480) and a hexadecimal seed");
    None
}

fn camera_warmup_state(set: &str) -> Option<[u32; 4]> {
    let variable = match set {
        "VolumeMaskFog01" => "BOTW_CAMERA_FOG01_SEAD",
        "VolumeMaskAdd01test" => "BOTW_CAMERA_MASK_SEAD",
        "FieldSnow" => "BOTW_FIELD_SNOW_SEAD",
        _ => return None,
    };
    let value = std::env::var(variable).ok()?;
    let state = value
        .split(',')
        .map(|word| word.trim().parse::<u32>())
        .collect::<Result<Vec<_>, _>>()
        .ok()
        .and_then(|words| <[u32; 4]>::try_from(words).ok());
    if let Some(state) = state
        && state != [0; 4]
    {
        return Some(state);
    }
    warn!("{variable} needs four decimal SEAD words with a nonzero state");
    None
}

/// The post-warmup CPU data uploaded to the particle draw. Match the
/// schema of the GPU replay report so either can drive the same comparison.
fn warm_particle_report(view: &EmitterView<'_>, frame: f32) -> serde_json::Value {
    let mut live = Vec::new();
    for particle in view.particles {
        let age = frame - particle.local_vec.w;
        if age < 0.0 || age >= particle.local_pos.w as i32 as f32 {
            continue;
        }
        let birth_matrix: Vec<_> = particle
            .emt_mat
            .iter()
            .flat_map(|row| row.to_array())
            .collect();
        live.push(serde_json::json!({
            "age": age,
            "life": particle.local_pos.w,
            "position": particle.local_pos.truncate().to_array(),
            "velocity": particle.local_vec.truncate().to_array(),
            "scale": particle.scale.to_array(),
            "random": particle.random.to_array(),
            "birth_matrix": birth_matrix,
        }));
    }
    serde_json::json!({
        "particle_ages": {
            "frame": frame,
            "uploaded_count": view.particles.len(),
            "accepted_by_age": live.len(),
            "live_particles": live,
        }
    })
}

/// Pixel programs ported on their own (BotW's custom shaders compile a
/// different program per use; the standard combiner path covers the rest):
/// 0 the standard path, 1 the cloud program (`ps_991ea4f8496e`:
/// MountainCloud, the distant weather clouds, the volcano's),
/// 2 the volume mask add mesh (`ps_47897e0ca792`),
/// 3 the projected volume haze mesh (`ps_e76f4107e1bc`).
fn program_family(pixel: &str) -> u32 {
    match pixel.get(..12) {
        Some("991ea4f8496e") => 1,
        Some("47897e0ca792") => 2,
        Some("e76f4107e1bc") => 3,
        _ => 0,
    }
}

/// Analyzer table interpolation in custom shader 3. Clouds use texels 2
/// and 3 by screen height. Rain uses the param track with texels 8
/// and 9. The localized ground haze uses screen height with texels 8
/// and 9.
fn light_family(vertex: &str) -> u32 {
    match vertex.get(..12) {
        Some("e0a9f75d496f" | "6a878ec00ca3") => 1,
        Some("ef1612941174") => 2,
        _ => 0,
    }
}

/// `T` (`0x03786f34`): the particle manager's wind table at
/// `PtclMgr+0x1febc` (`0x03782ce4`), piecewise linear over 0…15.
const WIND_TABLE: [f32; 16] = [
    0.0, 1.15, 1.5, 1.85, 2.05, 2.25, 2.4, 2.55, 2.7, 2.85, 2.96, 3.075, 3.19, 3.3, 3.4, 3.5,
];

fn wind_table(x: f32) -> f32 {
    if x <= 0.0 {
        return 0.0;
    }
    if x >= 15.0 {
        return WIND_TABLE[15];
    }
    let i = x.floor() as usize;
    let f = x - i as f32;
    WIND_TABLE[i] + (WIND_TABLE[(i + 1).min(15)] - WIND_TABLE[i]) * f
}

/// The values the stream-out fields read (`cus1`, docs/research/
/// eft-custom-blocks.md §4.4): the world's wind (our `WindMgr` port)
/// smoothed as `0x0378655c` does, through `T`.
fn stream_out_env(
    runtime: &mut EffectRuntime,
    wind: Option<&crate::grass::GrassWind>,
    frames: f32,
) -> StreamOutEnv {
    let (speed, direction) = wind.map_or((0.0, Vec2::Y), |w| w.world());
    if frames > 0.0 {
        let [s, s2] = &mut runtime.wind;
        *s += (speed - *s) * (1.0 - 0.01f32.powf(frames));
        // SI-EFX-34: nothing shelters the camera (c = 1).
        *s2 += (*s - *s2) * (1.0 - 0.93f32.powf(frames));
    }
    let heights = runtime.heights.clone();
    StreamOutEnv {
        wind_speed: wind_table(runtime.wind[0]),
        sheltered_wind_speed: wind_table(runtime.wind[1]),
        wind_direction: Vec3::new(direction.x, 0.0, direction.y),
        // SI-EFX-34: the drift (`PtclMgr+0x1fefc`, `+0x1ff04`) has no
        // traced writer: 0.
        drift: [0.0, 0.0],
        ground: Some(Arc::new(move |x, z| heights.height_at(x, z))),
        disable_depth_collision: false,
        collision_view: None,
    }
}
