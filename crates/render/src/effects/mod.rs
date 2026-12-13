//! Particle effects: the game's emitter sets (PTCL), baked by `bake`'s
//! `effects` step, played where the game plays them.
//!
//! An [`EffectSet`] entity plays one emitter set at its transform: spawn
//! one to play an effect (the API scenes use). The plugin spawns them for
//! what plays all the time: placed objects whose ELink user always plays
//! sets (`EffectIndex::actors`, following the object while it is
//! spawned), and the map's effect-only actors (`EffectIndex::effect_actors`,
//! such as the mountain cloud caps) near the camera.

mod draw;
pub mod elink;
mod emit;
mod gpu;
mod library;
mod programs;
mod random;
mod run;
mod sim;
mod upload;

use std::sync::Arc;

use asset_format::effects::EffectActor;
use bevy::prelude::*;

pub use elink::CameraEffectSettings;
pub use library::{EffectData, EffectLibrary};
pub use run::EffectRuntime;
pub(crate) use draw::ParticleMaterial;
pub(crate) use run::{HazeDraws, HazeStage};

use crate::camera::MainView;
use crate::objects::PlacedObject;

pub struct EffectsPlugin {
    /// The `assets/` folder.
    pub assets: std::path::PathBuf,
    /// The terrain's heights (stream-out particles collide with the ground).
    pub sampler: crate::heights::HeightSampler,
}

impl Plugin for EffectsPlugin {
    fn build(&self, app: &mut App) {
        draw::register(app);
        upload::register(app);
        app.init_resource::<HazeDraws>()
            .add_plugins(bevy::render::extract_resource::ExtractResourcePlugin::<
                HazeDraws,
            >::default())
            .insert_resource(LiveHazeStrength(
                std::env::var("BOTW_HAZE_LIVE")
                    .ok()
                    .and_then(|v| v.parse::<f32>().ok())
                    .filter(|v| v.is_finite() && *v > 0.0 && *v <= 1.0),
            ));
        app.add_plugins(elink::ElinkPlugin {
            assets: self.assets.clone(),
        });
        app.insert_resource(EffectLibrary::new(self.assets.clone()))
            .insert_resource(run::EffectRuntime::new(
                self.assets.clone(),
                EFFECT_SEED,
                self.sampler.clone(),
            ))
            .init_resource::<EffectActors>()
            .init_resource::<EffectRenderSettings>()
            .add_systems(
                PostUpdate,
                run::run_sets.after(bevy::transform::TransformSystems::Propagate),
            )
            .add_systems(
                Update,
                (
                    library::finish_reading,
                    play_object_effects,
                    drop_orphans,
                    stream_effect_actors,
                )
                    .chain(),
            );
    }
}

/// Controls for particle passes not yet supported by the renderer.
#[derive(Resource, Clone, Copy, Default)]
pub struct EffectRenderSettings {
    /// Preview deferred particles through the standard color combiner.
    pub deferred_preview: bool,
}

/// SI-WTH-22: the preview supplies VFog while the native activation writer is open.
#[derive(Resource)]
pub(crate) struct LiveHazeStrength(pub Option<f32>);

pub(crate) use draw::DrawParams;
pub(crate) use draw::SHADER as PARTICLE_SHADER;

impl EffectRenderSettings {
    pub fn draws(&self, custom_shader: u32) -> bool {
        // SI-EFX-36: custom 4 writes material data to several G-buffer
        // targets, not a lit color. Keep its incorrect color preview opt-in.
        custom_shader != 4 || self.deferred_preview
    }
}

#[cfg(test)]
mod render_settings_tests {
    use super::*;

    #[test]
    fn deferred_preview_leaves_standard_and_cloud_particles_enabled() {
        let mut settings = EffectRenderSettings::default();
        for shader in [0, 1, 2, 3, 5] {
            assert!(settings.draws(shader));
        }
        assert!(!settings.draws(4));
        settings.deferred_preview = true;
        assert!(settings.draws(4));
    }
}

/// The seed of the game's random the emitters are seeded from.
// SI-EFX-25: a fixed seed, not the game's random state.
const EFFECT_SEED: u32 = 0x5EAD_0001;

/// An emitter set playing at the entity's transform.
#[derive(Component, Clone, Debug)]
pub struct EffectSet {
    /// The effect file (`EffectIndex::files`).
    pub file: Arc<str>,
    pub set: Arc<str>,
    /// The ELink asset's scale, offset and colour.
    pub scale: f32,
    pub offset: Vec3,
    pub color: Vec4,
    /// Live ELink parameters (`xlink2ResourceAccessorELink`), changed
    /// while the set plays: emission ratio (`EmissionRate`, set+0x3c),
    /// alpha (`Alpha`, the set colour's alpha), emission interval scale
    /// (`EmissionInterval`), life scale (`LifeScale`), emission scale
    /// (`EmissionScale`).
    pub emission_rate: f32,
    pub alpha: f32,
    pub emission_interval: f32,
    pub life_scale: f32,
    pub emission_scale: f32,
    /// Stop emitting and let the particles die out (the set is faded);
    /// the entity is despawned once nothing is left.
    pub fading: bool,
}

impl EffectSet {
    pub fn new(file: &str, set: &str) -> Self {
        Self {
            file: file.into(),
            set: set.into(),
            scale: 1.0,
            offset: Vec3::ZERO,
            color: Vec4::ONE,
            emission_rate: 1.0,
            alpha: 1.0,
            emission_interval: 1.0,
            life_scale: 1.0,
            emission_scale: 1.0,
            fading: false,
        }
    }
}

/// A fixed-camera control that plays an authored set through the live effect
/// runtime. The fixture can supply the ELink multipliers independently.
#[derive(serde::Deserialize)]
struct AuthoredEffectProbe {
    file: String,
    set: String,
    translation: [f32; 3],
    #[serde(default)]
    rotation_radians: [f32; 3],
    warm_ticks: u16,
    scale_wave_age_frames: Option<f32>,
    texture_scroll_age_frames: Option<f32>,
    random_seed: Option<u32>,
    random_state: Option<[u32; 4]>,
    emission_rate: Option<f32>,
    alpha: Option<f32>,
    life_scale: Option<f32>,
}

#[derive(Component)]
pub(super) struct EffectProbeWarmup {
    ticks: i32,
    scale_wave_age_frames: Option<f32>,
    texture_scroll_age_frames: Option<f32>,
    random_seed: Option<u32>,
    random_state: Option<[u32; 4]>,
}

/// A persistent effect already active when the map loads.
#[derive(Component)]
pub(super) struct InitiallyBurningEffect(pub u32);

pub(crate) fn install_authored_effect_probe(
    app: &mut App,
    path: &std::path::Path,
) -> Result<(), String> {
    let data = std::fs::read(path).map_err(|error| format!("{}: {error}", path.display()))?;
    let probe: AuthoredEffectProbe =
        serde_json::from_slice(&data).map_err(|error| format!("{}: {error}", path.display()))?;
    if probe.random_state.is_some_and(|state| state == [0; 4])
        || (probe.random_state.is_some() && probe.random_seed.is_some())
    {
        return Err(format!(
            "{}: supply either a random seed or a nonzero four-word random state",
            path.display()
        ));
    }
    if probe.file.is_empty()
        || probe.set.is_empty()
        || probe.warm_ticks > 480
        || [probe.scale_wave_age_frames, probe.texture_scroll_age_frames]
            .into_iter()
            .flatten()
            .any(|age| !age.is_finite() || age < 0.0)
        || !probe
            .translation
            .into_iter()
            .chain(probe.rotation_radians)
            .all(f32::is_finite)
    {
        return Err(format!(
            "{}: invalid effect probe placement or age",
            path.display()
        ));
    }
    let [emission_rate, alpha, life_scale] =
        [probe.emission_rate, probe.alpha, probe.life_scale].map(|value| value.unwrap_or(1.0));
    if ![emission_rate, alpha, life_scale]
        .into_iter()
        .all(|value| (0.0..=1.0).contains(&value))
    {
        return Err(format!(
            "{}: effect probe emission_rate, alpha and life_scale must be in 0..=1",
            path.display()
        ));
    }
    let [x, y, z] = probe.rotation_radians;
    let transform = Transform::from_translation(Vec3::from(probe.translation))
        .with_rotation(Quat::from_euler(EulerRot::ZYX, z, y, x));
    app.add_systems(Startup, move |mut commands: Commands| {
        commands.spawn((
            EffectSet {
                emission_rate,
                alpha,
                life_scale,
                ..EffectSet::new(&probe.file, &probe.set)
            },
            transform,
            EffectProbeWarmup {
                ticks: i32::from(probe.warm_ticks),
                scale_wave_age_frames: probe.scale_wave_age_frames,
                texture_scroll_age_frames: probe.texture_scroll_age_frames,
                random_seed: probe.random_seed,
                random_state: probe.random_state,
            },
            Visibility::Inherited,
        ));
    });
    Ok(())
}

/// Debug/repro fire probe placed at an explicit world coordinate (`--fire-probe`).
#[derive(Clone, Debug)]
pub(crate) struct FireProbe {
    pub position: Vec3,
    pub scale: f32,
    pub warm_ticks: i32,
    pub set: String,
}

pub(crate) fn install_fire_probes(
    app: &mut App,
    probes: Vec<FireProbe>,
    sampler: crate::heights::HeightSampler,
) {
    if probes.is_empty() {
        return;
    }
    app.add_systems(Startup, move |mut commands: Commands| {
        for (index, probe) in probes.iter().enumerate() {
            let mut pos = probe.position;
            if let Some(h) = sampler.height_at(pos.x, pos.z) {
                pos.y = pos.y.max(h);
            }
            commands.spawn((
                EffectSet {
                    scale: probe.scale,
                    ..EffectSet::new("GameResident", &probe.set)
                },
                Transform::from_translation(pos),
                EffectProbeWarmup {
                    ticks: probe.warm_ticks,
                    scale_wave_age_frames: None,
                    texture_scroll_age_frames: None,
                    random_seed: Some(0xF1AE_0001u32.wrapping_add(index as u32)),
                    random_state: None,
                },
                Visibility::Inherited,
            ));
        }
    });
}

/// Debug/repro lightning bolt probe (`--lightning-strike`).
#[derive(Clone, Debug)]
pub(crate) struct LightningStrikeProbe {
    pub position: Vec3,
    pub scale: f32,
    pub warm_ticks: i32,
    pub set: String,
}

pub(crate) fn install_lightning_strike_probes(
    app: &mut App,
    probes: Vec<LightningStrikeProbe>,
    sampler: crate::heights::HeightSampler,
) {
    if probes.is_empty() {
        return;
    }
    app.add_systems(Startup, move |mut commands: Commands| {
        for (index, probe) in probes.iter().enumerate() {
            let mut pos = probe.position;
            if let Some(h) = sampler.height_at(pos.x, pos.z) {
                pos.y = pos.y.max(h);
            }
            commands.spawn((
                EffectSet {
                    scale: probe.scale,
                    ..EffectSet::new("GameResident", &probe.set)
                },
                Transform::from_translation(pos),
                EffectProbeWarmup {
                    ticks: probe.warm_ticks,
                    scale_wave_age_frames: None,
                    texture_scroll_age_frames: None,
                    random_seed: Some(0xB017_0001u32.wrapping_add(index as u32)),
                    random_state: None,
                },
                Visibility::Inherited,
            ));
        }
    });
}

/// Simulation and draw options shared by the two field-haze controls.
#[derive(Component, Clone, Copy, Debug)]
pub(crate) struct FieldHazePlusProbe {
    warm: bool,
    warm_step: i32,
    warm_time: Option<i32>,
    ground_projection: bool,
    reduced: bool,
    lcg_seed: Option<u32>,
    warm_wind: Option<[f32; 4]>,
    warm_uv_wind: Option<Vec2>,
    warm_collision: WarmCollision,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum WarmCollision {
    Heightfield,
    Disabled,
    ViewRay,
}

impl FieldHazePlusProbe {
    fn new(warm: bool, warm_step: i32, warm_time: Option<i32>, ground_projection: bool) -> Self {
        Self {
            warm,
            warm_step,
            warm_time,
            ground_projection,
            reduced: std::env::var_os("BOTW_FIELD_HAZE_REDUCED").is_some_and(|v| v == "1"),
            lcg_seed: if warm { read_lcg_seed("BOTW_FIELD_HAZE_LCG_SEED") } else { None },
            warm_wind: if warm { read_warm_wind("BOTW_FIELD_HAZE_WARM_WIND") } else { None },
            warm_uv_wind: if warm { Self::warm_uv_wind_override() } else { None },
            warm_collision: if warm { Self::warm_collision_mode() } else { WarmCollision::Heightfield },
        }
    }

    fn warm_uv_wind_override() -> Option<Vec2> {
        let value = std::env::var("BOTW_FIELD_HAZE_UV_WIND").ok()?;
        if let Some((u, v)) = value.split_once(',')
            && let (Ok(u), Ok(v)) = (u.parse::<f32>(), v.parse::<f32>())
            && u.is_finite() && v.is_finite()
        {
            return Some(Vec2::new(u, v));
        }
        warn!("BOTW_FIELD_HAZE_UV_WIND needs the two finite cus2 accumulators");
        None
    }

    fn warm_collision_mode() -> WarmCollision {
        match std::env::var("BOTW_FIELD_HAZE_WARM_COLLISION").as_deref() {
            Ok("off") => WarmCollision::Disabled,
            Ok("view-ray") => WarmCollision::ViewRay,
            Ok(value) => {
                warn!("Unknown BOTW_FIELD_HAZE_WARM_COLLISION {value:?}, using heightfield");
                WarmCollision::Heightfield
            }
            Err(_) => WarmCollision::Heightfield,
        }
    }
}

/// Player Root and the local ELink horizontal-speed value.
#[derive(Resource)]
pub(crate) struct PlayerHazeSource {
    root: Transform,
    speed: f32,
    particles: FieldHazePlusProbe,
}

pub(crate) fn install_player_haze_source(
    app: &mut App,
    root: Transform,
    speed: f32,
    warmup: Option<(i32, Option<i32>)>,
    ground_projection: bool,
) {
    let (step, time) = warmup.unwrap_or((1, None));
    app.insert_resource(PlayerHazeSource {
        root,
        speed,
        particles: FieldHazePlusProbe::new(warmup.is_some(), step, time, ground_projection),
    });
}

/// Camera ELink branches that can be warmed for a paused screenshot.
#[derive(Component)]
pub(crate) enum CameraWeatherEffect {
    Precipitation,
    VolumeHaze,
    NearFieldHaze,
    DistantFieldHaze,
}

/// Prepare settled precipitation and opted-in volume haze for a paused screenshot.
#[derive(Resource)]
pub(crate) struct WarmPrecipitation {
    wind: Option<[f32; 4]>,
    near_rain_seed: Option<u32>,
    wind_turn_per_tick: f32,
}

impl WarmPrecipitation {
    pub(crate) fn from_env() -> Self {
        Self {
            wind: read_warm_wind("BOTW_PRECIPITATION_WARM_WIND"),
            near_rain_seed: read_lcg_seed("BOTW_NEAR_RAIN_WARM_LCG_SEED"),
            wind_turn_per_tick: std::env::var("BOTW_PRECIPITATION_WARM_WIND_TURN")
                .ok()
                .and_then(|value| value.parse::<f32>().ok())
                .filter(|value| value.is_finite())
                .unwrap_or_default(),
        }
    }
}

fn read_lcg_seed(variable: &str) -> Option<u32> {
    let value = std::env::var(variable).ok()?;
    u32::from_str_radix(value.trim_start_matches("0x"), 16)
        .inspect_err(|_| warn!("{variable} needs a hexadecimal u32"))
        .ok()
}

fn read_warm_wind(variable: &str) -> Option<[f32; 4]> {
    let value = std::env::var(variable).ok()?;
    parse_warm_wind(&value).or_else(|| {
        warn!("{variable} needs open,sheltered,x,z");
        None
    })
}

fn parse_warm_wind(value: &str) -> Option<[f32; 4]> {
    let values: Vec<f32> = value
        .split(',')
        .map(str::parse)
        .collect::<Result<_, _>>()
        .unwrap_or_default();
    if let [open, sheltered, x, z] = values.as_slice()
        && values.iter().all(|v| v.is_finite())
        && *open >= 0.0
        && *sheltered >= 0.0
    {
        return Some([*open, *sheltered, *x, *z]);
    }
    None
}

/// Frozen haze control. Times count backwards from the captured frame.
fn read_wind_history(variable: &str) -> Vec<(i32, [f32; 4])> {
    let Ok(value) = std::env::var(variable) else {
        return Vec::new();
    };
    let segments: Option<Vec<_>> = value
        .split(';')
        .map(|segment| {
            let (ticks, wind) = segment.split_once(':')?;
            Some((ticks.parse::<i32>().ok()?, parse_warm_wind(wind)?))
        })
        .collect();
    if let Some(segments) = segments
        && segments.first().is_some_and(|(ticks, _)| *ticks == 0)
        && segments.windows(2).all(|pair| pair[0].0 < pair[1].0)
    {
        return segments;
    }
    warn!("{variable} needs sorted ticks:open,sheltered,x,z entries starting at tick 0");
    Vec::new()
}

pub(crate) fn install_field_haze_plus_probe(
    app: &mut App,
    transform: Transform,
    emission_rate: f32,
    warm_step: i32,
    warm_time: Option<i32>,
    ground_projection: bool,
) {
    app.add_systems(Startup, move |mut commands: Commands| {
        commands.spawn((
            EffectSet {
                emission_rate,
                ..EffectSet::new(asset_format::effects::RESIDENT, "FieldHaze_Plus")
            },
            transform,
            Visibility::Inherited,
            FieldHazePlusProbe::new(true, warm_step, warm_time, ground_projection),
        ));
        info!("FieldHaze_Plus probe at {}", transform.translation);
    });
}

/// The entity an effect belongs to: it goes when its owner does.
#[derive(Component)]
pub struct EffectOwner(pub Entity);

/// Effect sets of placed objects, spawned when the object is.
fn play_object_effects(
    mut commands: Commands,
    library: Res<EffectLibrary>,
    objects: Query<(Entity, &PlacedObject, &Transform), Added<PlacedObject>>,
) {
    let Some(index) = library.index() else {
        return;
    };
    for (entity, object, transform) in &objects {
        let Some(sets) = index.actors.get(&*object.0) else {
            continue;
        };
        for played in sets {
            commands.spawn((
                Name::new(format!("effect {}", played.set)),
                EffectSet {
                    scale: played.scale,
                    offset: Vec3::from(played.offset),
                    color: Vec4::from(played.color),
                    ..EffectSet::new(&played.file, &played.set)
                },
                EffectOwner(entity),
                *transform,
                Visibility::default(),
            ));
        }
    }
}

/// Effects whose owner is gone stop.
fn drop_orphans(mut commands: Commands, effects: Query<(Entity, &EffectOwner)>, owners: Query<()>) {
    for (entity, owner) in &effects {
        if owners.get(owner.0).is_err() {
            commands.entity(entity).despawn();
        }
    }
}

/// How near the camera an effect-only actor is played (m).
// SI-EFX-07: effect actors play within a fixed radius of the camera.
const EFFECT_ACTOR_RADIUS: f32 = 4000.0;
/// Re-check after the camera moved this far (m).
const EFFECT_ACTOR_RECHECK: f32 = 100.0;

#[derive(Resource, Default)]
struct EffectActors {
    /// Where the set was last checked from.
    checked_at: Option<Vec3>,
    /// Spawned, by index into `EffectIndex::effect_actors`.
    spawned: std::collections::HashMap<usize, Vec<Entity>>,
}

fn stream_effect_actors(
    mut commands: Commands,
    library: Res<EffectLibrary>,
    mut state: ResMut<EffectActors>,
    camera: Query<&GlobalTransform, With<MainView>>,
) {
    let (Some(index), Ok(camera)) = (library.index(), camera.single()) else {
        return;
    };
    let eye = camera.translation();
    if state
        .checked_at
        .is_some_and(|at| at.distance(eye) < EFFECT_ACTOR_RECHECK)
    {
        return;
    }
    state.checked_at = Some(eye);
    let near = |actor: &EffectActor, radius: f32| {
        Vec2::new(actor.translate[0], actor.translate[2]).distance(eye.xz()) < radius
    };
    let index = index.clone();
    state.spawned.retain(|&i, entities| {
        let keep = near(
            &index.effect_actors[i],
            EFFECT_ACTOR_RADIUS + EFFECT_ACTOR_RECHECK,
        );
        if !keep {
            for &entity in entities.iter() {
                commands.entity(entity).despawn();
            }
        }
        keep
    });
    for (i, actor) in index.effect_actors.iter().enumerate() {
        if state.spawned.contains_key(&i) || !near(actor, EFFECT_ACTOR_RADIUS) {
            continue;
        }
        let Some(sets) = index.actors.get(&actor.name) else {
            continue;
        };
        let [x, y, z] = actor.rotate;
        let transform = Transform::from_translation(Vec3::from(actor.translate))
            .with_rotation(Quat::from_euler(EulerRot::ZYX, z, y, x))
            .with_scale(Vec3::from(actor.scale));
        let entities = sets
            .iter()
            .map(|played| {
                commands
                    .spawn((
                        Name::new(format!("effect {} ({})", played.set, actor.name)),
                        EffectSet {
                            scale: played.scale,
                            offset: Vec3::from(played.offset),
                            color: Vec4::from(played.color),
                            ..EffectSet::new(&played.file, &played.set)
                        },
                        transform,
                        Visibility::default(),
                    ))
                    .id()
            })
            .collect();
        state.spawned.insert(i, entities);
    }
}
