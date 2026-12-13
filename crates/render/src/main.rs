//! The world of Breath of the Wild, rendered from the baked `assets/`
//! (see `asset-format`), seen through a free camera.
//!
//! Stage 1 is a port of `the original renderer`'s rendering, module by module, with
//! the dump loading replaced by `assets/`. Shading math is the game's as
//! ported there; this crate does not rewrite it.

// Stage 1: modules are ported whole, ahead of the parts that use them all.
#![allow(dead_code)]

mod camera;
mod capture;
mod cast;
mod character;
mod character_material;
mod climate;
mod clouds;
mod cubemap;
mod daynight;
mod deferred_light;
mod diagnostics;
mod effects;
mod face_material;
mod far_trees;
mod fog;
mod grass;
mod heights;
mod lightning;
mod look;
mod mesh;
mod model_water;
mod models;
mod object_material;
mod objects;
mod postfx;
mod precipitation;
mod ready;
mod shadow_fixture;
mod local_light_fixture;
mod local_light_occlusion;
mod locational_light_audit;
mod sky_lut;
mod sky_occlusion;
mod source;
mod terrain;
mod terrain_gbuffer;
mod terrain_material;
mod texture;
mod viewer;
mod volume_mask;
mod water_material;

use std::path::PathBuf;
use std::sync::Arc;

use asset_format::Places;
use bevy::camera::{Exposure, Hdr};
use bevy::core_pipeline::prepass::{DepthPrepass, NormalPrepass};
use bevy::core_pipeline::tonemapping::Tonemapping;
use bevy::light::atmosphere::ScatteringMedium;
use bevy::light::{Atmosphere, AtmosphereEnvironmentMapLight};
use bevy::pbr::AtmosphereSettings;
use bevy::prelude::*;
use bevy::render::occlusion_culling::OcclusionCulling;
use bevy::window::{PresentMode, WindowResolution};
use bevy::winit::WinitSettings;

use camera::{CameraPlugin, FlyCamera, MainView};
use heights::HeightSampler;
use source::TerrainSource;
use terrain::{TerrainPlugin, TerrainSettings};
use terrain_material::CubeTerrainShading;

const USAGE: &str = "\
usage: render [options]
  --assets <dir>   the baked assets (default: assets/ in the workspace)
  --place <name>   where to start (a place in places.ron; default: the
                   baked region)
  --camera x,y,z,yaw,pitch  start camera (degrees; yaw 0 looks north / -Z);
                   overrides --place's view
  --projection fov,near,far  set vertical FOV (degrees) and clip planes (metres)
  --shadow-cascades <a,b,c>  override the three shadow split distances (metres)
  --shadow-fixture <json>   use measured shadow projection in a fixed-camera screenshot
  --native-near-shadow     build the near cascade from the camera and main-light direction
  --native-shadow-projection build all three cascades from the camera and main light
  --cross-card-fixture <json>   draw generated ground-cover cards for a fixed-camera test
  --turf-fixture <json>         draw procedural turf on measured tiles with --terrain-deferred
  --stone-fixture <json>        draw procedural DrawStone on measured cells with --terrain-deferred
  --snow-turf-probe            generate near-camera turf from baked snow material
  --grass-turf-probe           generate near-camera turf from baked grass coverage
  --cloud-shadow-offset u,v   initial cloud projector offset in texture repeats
  --cloud-capture-state <json>  measured inputs for the main view's reduced clouds
  --time <HH:MM[:SS]> start time (default 10:00). Screenshots hold it still
  --weather <name> keep one weather everywhere: bluesky, cloudy, rain,
                   heavyrain, snow, heavysnow, thunderstorm, thunderrain
  --air-moisture <percent> hold air moisture at 0–100 for a controlled view
  --bloom-history <weather> seed retained bloom at dry scene start (full hold)
  --hidpi          render at the display's full resolution (Retina: 4x
                   the pixels); default renders 1600x900 pixels
  --resolution <WxH>  set an exact render size in pixels, overriding --hidpi
  --no-vsync       disable display sync and background update throttling
  --occlusion-culling  skip meshes hidden behind opaque geometry (experimental)
  --profile        log frame/pass timings and scene counts every 10 seconds
  --terrain-gbuffer  show the experimental terrain G-buffer and class depths
  --temporal-cubemap  enable experimental persistent specular cube publication
  --native-cubemap-filter  use angular mip filtering with temporal publication
  --cube-no-feedback  omit indirect environment light from cube face cameras
  --cube-terrain-diffuse  experiment with diffuse-only terrain shading in cube faces
  --cube-terrain-analyzer use the achromatic LightAnalyzer ambient for cube terrain
  --cube-terrain-analyzer-diffuse combine LightAnalyzer ambient with diffuse-only cube terrain
  --cube-origin x,y,z   pin cube face cameras to a world-space position
  --cube-focus-distance m  center cube cameras at the main camera's forward focus
  --capture-cube-face <0-5>  wait for that cubemap face when taking an offscreen screenshot
  --terrain-deferred  shade the main view's terrain through the experimental G-buffer
  --field-grass-gbuffer  include live blades and tufts in the experimental field G-buffer
  --grass-reach <scale>  multiply the grass LOD distances (default 1)
  --terrain-centered-grid <quads>  experiment with texel-centered heights at LOD 7/8
  --terrain-clipmap-height         use the baked near clipmap for fixed-camera terrain and grass
  --terrain-clipmap-exclude <tile>:<quadrant>  feather out clipmap height on one terrain quadrant (0–3)
  --local-light-test  add synthetic two-layer lighting with --terrain-deferred
  --local-light-fixture <json>  replay a captured sphere light with --terrain-deferred (repeatable)
  --local-light-generated-lut  generate a shared sphere LUT for compatible local-light fixtures
  --authored-local-lights  render sphere lights from live locators and authored light profiles
  --local-light-occlusion-bake <json>  use baked terrain and static collision for matching authored lights
  --local-light-fixture-locator <actor>/<prefix>  resolve a fixture against a live locator (in fixture order)
  --local-light-fixture-repack <matched|authored>  repack the capture fixture's radiance from the live profile
  --locational-light-audit <json>  list authored light rigs and live model locators with --screenshot
  --field-haze-plus-probe x,y,z,yaw  spawn the baked emitter at an explicit world transform
  --field-haze-probe-emission <ratio>  scale the direct probe's emission rate (0–1)
  --player-haze-root x,y,z,yaw,speed  evaluate field haze from the player Root and ELink speed
  --field-haze-warm-step <ticks> use a fixed positive step for the haze probe warmup
  --field-haze-warm-time <ticks> override the haze probe warmup duration (1–480)
  --field-haze-ground-projection project newly spawned haze probe particles onto baked terrain
  --fire-probe x,y,z[,scale[,ticks]]  spawn a baked grass fire + warm local light (repeatable)
  --lightning-flash intensity[,yaw[,elev]]  pin peak lightning flash + directional flash light
  --lightning-strike x,y,z[,scale[,ticks]]  spawn a baked lightning bolt effect (repeatable)
  --sky-cover-fixture <json>  supply a local quarter-depth texture for a screenshot comparison
  --screenshot <png>  once the world has loaded, save a frame and exit
  --freeze-animation keep the scene clock at startup time (requires --screenshot)
  --water-phase <0..1) start the baked TeraWater_auto loop at this fraction
  --warm-precipitation prepare rain, snow and opted-in Camera volume haze for a frozen screenshot
  --renderdoc      capture the same offscreen frame when launched by RenderDoc
                   (Windows, requires --screenshot)
  --character <name>  stand a baked character (characters/<name>.ron, e.g.
                   link) on the ground where the start camera looks,
                   facing the camera
  --clip <name>    the clip it loops (default Nml_Wait)
  --villagers      preview the unfinished baked UMii villagers (experimental)

Interactive viewer: F2 debug menu, F1 diagnostics, WASD/QE fly, Shift boost,
RMB look, wheel speed, click scene to capture cursor, Esc to release.
";

/// How many world units make a metre of the atmosphere's air: large, so the
/// atmosphere lays no haze of its own over the terrain (see `setup`).
// SI-RUN-04: Bevy atmosphere for the no-dump path.
const AIR_SCALE: f32 = 1000.0;

/// How fast the free camera starts flying (m/s).
const FLY_SPEED: f32 = 60.0;

struct Args {
    local_light_test: bool,
    authored_local_lights: bool,
    local_light_occlusion_bake: Option<PathBuf>,
    local_light_fixtures: Vec<PathBuf>,
    local_light_generated_lut: bool,
    local_light_fixture_locators: Vec<local_light_fixture::LocatorSelector>,
    local_light_fixture_radiance: local_light_fixture::FixtureRadiance,
    locational_light_audit: Option<PathBuf>,
    field_haze_plus_probe: Option<Transform>,
    field_haze_probe_emission: Option<f32>,
    player_haze_root: Option<(Transform, f32)>,
    field_haze_warm_step: Option<i32>,
    field_haze_warm_time: Option<i32>,
    field_haze_ground_projection: bool,
    fire_probes: Vec<effects::FireProbe>,
    lightning_flash: Option<lightning::ForcedLightningFlash>,
    lightning_strikes: Vec<effects::LightningStrikeProbe>,
    sky_cover_fixture: Option<PathBuf>,
    assets: PathBuf,
    place: Option<String>,
    /// Start camera: x, y, z, yaw, pitch (degrees).
    camera: Option<[f32; 5]>,
    projection: PerspectiveProjection,
    shadow_cascades: Option<[f32; 3]>,
    shadow_fixture: Option<PathBuf>,
    native_shadow_projection: Option<shadow_fixture::NativeProjection>,
    cross_card_fixture: Option<PathBuf>,
    turf_fixture: Option<PathBuf>,
    stone_fixture: Option<PathBuf>,
    snow_turf_probe: bool,
    grass_turf_probe: bool,
    cloud_shadow_offset: Option<Vec2>,
    cloud_capture_state: Option<PathBuf>,
    /// Time of day to start at, in hours.
    time: Option<f32>,
    /// Weather to keep everywhere (index into `env::WEATHERS`).
    weather: Option<usize>,
    air_moisture: Option<f32>,
    bloom_history: Option<usize>,
    resolution: Option<(u32, u32)>,
    hidpi: bool,
    no_vsync: bool,
    occlusion_culling: bool,
    profile: bool,
    temporal_cubemap: bool,
    native_cubemap_filter: bool,
    cube_no_feedback: bool,
    cube_shading: CubeTerrainShading,
    cube_origin: Option<Vec3>,
    cube_focus_distance: Option<f32>,
    capture_cube_face: Option<u8>,
    terrain_gbuffer: Option<terrain_gbuffer::TerrainGBuffer>,
    field_grass_gbuffer: bool,
    grass_reach: f32,
    terrain_centered_grid: Option<u32>,
    terrain_clipmap_height: bool,
    terrain_clipmap_exclusion: Option<terrain::ClipmapExclusion>,
    screenshot: Option<PathBuf>,
    freeze_animation: bool,
    water_phase: Option<f32>,
    warm_precipitation: bool,
    renderdoc: bool,
    /// A character to stand where the camera looks, and its clip.
    character: Option<String>,
    clip: String,
    villagers: bool,
}

fn parse_args() -> Result<Option<Args>, String> {
    let mut args = Args {
        assets: PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../../assets"),
        place: None,
        camera: None,
        projection: PerspectiveProjection {
            near: 0.3,
            far: 30_000.0,
            ..default()
        },
        shadow_cascades: None,
        shadow_fixture: None,
        native_shadow_projection: None,
        cross_card_fixture: None,
        turf_fixture: None,
        stone_fixture: None,
        snow_turf_probe: false,
        grass_turf_probe: false,
        cloud_shadow_offset: None,
        cloud_capture_state: None,
        time: None,
        weather: None,
        air_moisture: None,
        bloom_history: None,
        resolution: None,
        hidpi: false,
        no_vsync: false,
        occlusion_culling: false,
        profile: false,
        temporal_cubemap: false,
        native_cubemap_filter: false,
        cube_no_feedback: false,
        cube_shading: CubeTerrainShading::Field,
        cube_origin: None,
        cube_focus_distance: None,
        capture_cube_face: None,
        terrain_gbuffer: None,
        field_grass_gbuffer: false,
        grass_reach: 1.0,
        terrain_centered_grid: None,
        terrain_clipmap_height: false,
        terrain_clipmap_exclusion: None,
        local_light_test: false,
        authored_local_lights: false,
        local_light_occlusion_bake: None,
        local_light_fixtures: Vec::new(),
        local_light_generated_lut: false,
        local_light_fixture_locators: Vec::new(),
        local_light_fixture_radiance: Default::default(),
        locational_light_audit: None,
        field_haze_plus_probe: None,
        field_haze_probe_emission: None,
        player_haze_root: None,
        field_haze_warm_step: None,
        field_haze_warm_time: None,
        field_haze_ground_projection: false,
        fire_probes: Vec::new(),
        lightning_flash: None,
        lightning_strikes: Vec::new(),
        sky_cover_fixture: None,
        screenshot: None,
        freeze_animation: false,
        water_phase: None,
        warm_precipitation: false,
        renderdoc: false,
        character: None,
        clip: "Nml_Wait".into(),
        villagers: false,
    };
    let mut it = std::env::args().skip(1);
    while let Some(arg) = it.next() {
        let mut value = || it.next().ok_or(format!("{arg} needs a value"));
        match arg.as_str() {
            "--assets" => args.assets = value()?.into(),
            "--place" => args.place = Some(value()?),
            "--camera" => {
                let text = value()?;
                let parts: Vec<f32> = text
                    .split(',')
                    .map(parse_number)
                    .collect::<Result<_, _>>()?;
                args.camera = Some(
                    parts
                        .try_into()
                        .map_err(|_| "--camera needs x,y,z,yaw,pitch".to_string())?,
                );
            }
            "--field-haze-plus-probe" => {
                let text = value()?;
                let parts: Vec<f32> = text.split(',').map(parse_number).collect::<Result<_, _>>()?;
                let [x, y, z, yaw] = parts.as_slice() else {
                    return Err("--field-haze-plus-probe needs x,y,z,yaw".into());
                };
                if parts.iter().any(|value| !value.is_finite()) {
                    return Err("--field-haze-plus-probe needs finite values".into());
                }
                args.field_haze_plus_probe = Some(
                    Transform::from_xyz(*x, *y, *z)
                        .with_rotation(Quat::from_rotation_y(yaw.to_radians())),
                );
            }
            "--player-haze-root" => {
                let text = value()?;
                let parts: Vec<f32> = text.split(',').map(parse_number).collect::<Result<_, _>>()?;
                let [x, y, z, yaw, speed] = parts.as_slice() else {
                    return Err("--player-haze-root needs x,y,z,yaw,speed".into());
                };
                if parts.iter().any(|v| !v.is_finite()) || *speed < 0.0 {
                    return Err("--player-haze-root needs finite values and nonnegative speed".into());
                }
                let root = Transform::from_xyz(*x, *y, *z)
                    .with_rotation(Quat::from_rotation_y(yaw.to_radians()));
                args.player_haze_root = Some((root, *speed));
            }
            "--field-haze-probe-emission" => {
                let ratio = parse_number::<f32>(&value()?)?;
                if !(0.0..=1.0).contains(&ratio) {
                    return Err("--field-haze-probe-emission needs a finite ratio from 0 to 1".into());
                }
                args.field_haze_probe_emission = Some(ratio);
            }
            "--field-haze-warm-step" => {
                let step = value()?.parse::<i32>()
                    .map_err(|_| "--field-haze-warm-step needs a positive integer")?;
                if step <= 0 {
                    return Err("--field-haze-warm-step needs a positive integer".into());
                }
                args.field_haze_warm_step = Some(step);
            }
            "--field-haze-warm-time" => {
                let ticks = value()?.parse::<i32>()
                    .map_err(|_| "--field-haze-warm-time needs an integer from 1 to 480")?;
                if !(1..=480).contains(&ticks) {
                    return Err("--field-haze-warm-time needs an integer from 1 to 480".into());
                }
                args.field_haze_warm_time = Some(ticks);
            }
            "--field-haze-ground-projection" => args.field_haze_ground_projection = true,
            "--fire-probe" => {
                let text = value()?;
                let parts: Vec<&str> = text.split(',').collect();
                if !(3..=6).contains(&parts.len()) {
                    return Err("--fire-probe needs x,y,z[,scale[,warm_ticks[,set]]]".into());
                }
                let x: f32 = parse_number(parts[0])?;
                let y: f32 = parse_number(parts[1])?;
                let z: f32 = parse_number(parts[2])?;
                let scale: f32 = if parts.len() >= 4 { parse_number(parts[3])? } else { 1.0 };
                let warm_ticks: i32 = if parts.len() >= 5 {
                    parts[4].parse().map_err(|_| "--fire-probe warm_ticks needs an integer 0..=480")?
                } else {
                    15
                };
                let set = if parts.len() == 6 {
                    parts[5].to_string()
                } else {
                    "Chemical_Fire_Grass".into()
                };
                if ![x, y, z, scale].into_iter().all(f32::is_finite)
                    || scale <= 0.0
                    || !(0..=480).contains(&warm_ticks)
                {
                    return Err("--fire-probe needs finite coords, positive scale, warm_ticks 0..=480".into());
                }
                args.fire_probes.push(effects::FireProbe {
                    position: Vec3::new(x, y, z),
                    scale,
                    warm_ticks,
                    set,
                });
            }
            "--lightning-flash" => {
                let text = value()?;
                let parts: Vec<f32> = text.split(',').map(parse_number).collect::<Result<_, _>>()?;
                if !(1..=3).contains(&parts.len()) || parts.iter().any(|v| !v.is_finite()) {
                    return Err("--lightning-flash needs intensity[,yaw_deg[,elev_deg]]".into());
                }
                let intensity = parts[0];
                let yaw_rad = parts.get(1).copied().unwrap_or(0.0).to_radians();
                let elev_rad = parts.get(2).copied().unwrap_or(30.96).to_radians();
                if intensity <= 0.0 {
                    return Err("--lightning-flash intensity must be positive".into());
                }
                let cos_e = elev_rad.cos();
                let towards = Vec3::new(yaw_rad.sin() * cos_e, elev_rad.sin(), -yaw_rad.cos() * cos_e).normalize();
                args.lightning_flash = Some(lightning::ForcedLightningFlash { intensity, towards });
            }
            "--lightning-strike" => {
                let text = value()?;
                let parts: Vec<&str> = text.split(',').collect();
                if !(3..=6).contains(&parts.len()) {
                    return Err("--lightning-strike needs x,y,z[,scale[,warm_ticks[,set]]]".into());
                }
                let x: f32 = parse_number(parts[0])?;
                let y: f32 = parse_number(parts[1])?;
                let z: f32 = parse_number(parts[2])?;
                let scale: f32 = if parts.len() >= 4 { parse_number(parts[3])? } else { 1.0 };
                let warm_ticks: i32 = if parts.len() >= 5 {
                    parts[4].parse().map_err(|_| "--lightning-strike warm_ticks needs an integer 0..=480")?
                } else {
                    2
                };
                let set = if parts.len() == 6 {
                    parts[5].to_string()
                } else {
                    "Lightning_1".into()
                };
                if ![x, y, z, scale].into_iter().all(f32::is_finite)
                    || scale <= 0.0
                    || !(0..=480).contains(&warm_ticks)
                {
                    return Err("--lightning-strike needs finite coords, positive scale, warm_ticks 0..=480".into());
                }
                args.lightning_strikes.push(effects::LightningStrikeProbe {
                    position: Vec3::new(x, y, z),
                    scale,
                    warm_ticks,
                    set,
                });
            }
            "--projection" => args.projection = parse_projection(&value()?)?,
            "--sky-cover-fixture" => args.sky_cover_fixture = Some(value()?.into()),
            "--shadow-fixture" => args.shadow_fixture = Some(value()?.into()),
            "--native-near-shadow" => {
                args.native_shadow_projection = Some(shadow_fixture::NativeProjection::Near);
            }
            "--native-shadow-projection" => {
                args.native_shadow_projection = Some(shadow_fixture::NativeProjection::All);
            }
            "--cross-card-fixture" => args.cross_card_fixture = Some(value()?.into()),
            "--turf-fixture" => args.turf_fixture = Some(value()?.into()),
            "--stone-fixture" => args.stone_fixture = Some(value()?.into()),
            "--snow-turf-probe" => args.snow_turf_probe = true,
            "--grass-turf-probe" => args.grass_turf_probe = true,
            "--cloud-capture-state" => args.cloud_capture_state = Some(value()?.into()),
            "--cloud-shadow-offset" => {
                let text = value()?;
                let (u, v) = text
                    .split_once(',')
                    .ok_or("--cloud-shadow-offset needs u,v")?;
                let offset = Vec2::new(parse_number(u)?, parse_number(v)?);
                if !offset.is_finite() || offset.abs().max_element() > 1.0 {
                    return Err("--cloud-shadow-offset components must be within [-1, 1]".into());
                }
                args.cloud_shadow_offset = Some(offset);
            }
            "--shadow-cascades" => {
                let text = value()?;
                let distances: Vec<f32> = text.split(',').map(parse_number).collect::<Result<_, _>>()?;
                args.shadow_cascades = match distances[..] {
                    [near, mid, far] if near > 2.0 && near < mid && mid < far && far.is_finite() => {
                        Some([near, mid, far])
                    }
                    _ => return Err("--shadow-cascades needs three increasing distances above 2 m".into()),
                };
            }
            "--time" => args.time = Some(parse_time(&value()?)?),
            "--weather" | "--bloom-history" => {
                let name = value()?;
                let found = asset_format::env::WEATHERS
                    .iter()
                    .position(|w| w.eq_ignore_ascii_case(&name));
                let index = found.ok_or_else(|| format!("unknown weather {name}"))?;
                if arg == "--weather" {
                    args.weather = Some(index);
                } else {
                    if climate::Weather::settled(index).moisture_entry().is_none() {
                        return Err(format!("{name} has no retained bloom influence"));
                    }
                    args.bloom_history = Some(index);
                }
            }
            "--air-moisture" => {
                let percent = value()?.parse::<f32>()
                    .map_err(|_| "--air-moisture needs a number from 0 to 100")?;
                if !(0.0..=100.0).contains(&percent) {
                    return Err("--air-moisture needs a number from 0 to 100".into());
                }
                args.air_moisture = Some(percent);
            }
            "--resolution" => args.resolution = Some(parse_resolution(&value()?)?),
            "--hidpi" => args.hidpi = true,
            "--no-vsync" => args.no_vsync = true,
            "--occlusion-culling" => args.occlusion_culling = true,
            "--profile" => args.profile = true,
            "--temporal-cubemap" => args.temporal_cubemap = true,
            "--native-cubemap-filter" => {
                args.native_cubemap_filter = true;
                args.temporal_cubemap = true;
            }
            "--cube-no-feedback" => args.cube_no_feedback = true,
            "--cube-terrain-diffuse" => args.cube_shading = CubeTerrainShading::DiffuseOnly,
            "--cube-terrain-analyzer" => args.cube_shading = CubeTerrainShading::AnalyzerAmbient,
            "--cube-terrain-analyzer-diffuse" => {
                args.cube_shading = CubeTerrainShading::AnalyzerDiffuse;
            }
            "--cube-focus-distance" => {
                let metres = parse_number::<f32>(&value()?)?;
                if !metres.is_finite() || metres < 0.0 {
                    return Err("--cube-focus-distance needs a finite nonnegative distance".into());
                }
                args.cube_focus_distance = Some(metres);
            }
            "--cube-origin" => {
                let coordinates = value()?
                    .split(',')
                    .map(parse_number::<f32>)
                    .collect::<Result<Vec<_>, _>>()?;
                let [x, y, z] = coordinates.as_slice() else {
                    return Err("--cube-origin needs x,y,z".into());
                };
                let origin = Vec3::new(*x, *y, *z);
                if !origin.is_finite() {
                    return Err("--cube-origin needs finite coordinates".into());
                }
                args.cube_origin = Some(origin);
            }
            "--capture-cube-face" => {
                let face = parse_number::<u8>(&value()?)?;
                if face >= 6 {
                    return Err("--capture-cube-face needs a face index from 0 to 5".into());
                }
                args.capture_cube_face = Some(face);
            }
            "--local-light-test" => args.local_light_test = true,
            "--authored-local-lights" => args.authored_local_lights = true,
            "--local-light-occlusion-bake" => args.local_light_occlusion_bake = Some(value()?.into()),
            "--local-light-fixture" => args.local_light_fixtures.push(value()?.into()),
            "--local-light-generated-lut" => args.local_light_generated_lut = true,
            "--local-light-fixture-locator" => {
                args.local_light_fixture_locators.push(local_light_fixture::LocatorSelector::parse(&value()?)?);
            }
            "--local-light-fixture-repack" => {
                args.local_light_fixture_radiance = local_light_fixture::FixtureRadiance::parse(&value()?)?;
            }
            "--locational-light-audit" => args.locational_light_audit = Some(value()?.into()),
            "--terrain-gbuffer" => args.terrain_gbuffer = Some(terrain_gbuffer::TerrainGBuffer::Preview),
            "--terrain-deferred" => args.terrain_gbuffer = Some(terrain_gbuffer::TerrainGBuffer::Lighting),
            "--field-grass-gbuffer" => args.field_grass_gbuffer = true,
            "--grass-reach" => {
                let reach = parse_number::<f32>(&value()?)?;
                if !reach.is_finite() || reach <= 0.0 {
                    return Err("--grass-reach needs a finite positive scale".into());
                }
                args.grass_reach = reach;
            }
            "--terrain-centered-grid" => {
                let quads = parse_number::<u32>(&value()?)?;
                if !(2..=256).contains(&quads) || quads % 2 != 0 {
                    return Err("--terrain-centered-grid needs an even count from 2 to 256".into());
                }
                args.terrain_centered_grid = Some(quads);
            }
            "--terrain-clipmap-height" => args.terrain_clipmap_height = true,
            "--terrain-clipmap-exclude" => {
                args.terrain_clipmap_exclusion = Some(terrain::ClipmapExclusion::parse(&value()?)?);
            }
            "--screenshot" => args.screenshot = Some(value()?.into()),
            "--freeze-animation" => args.freeze_animation = true,
            "--water-phase" => {
                let phase = parse_number::<f32>(&value()?)?;
                if !(0.0..1.0).contains(&phase) {
                    return Err("--water-phase requires a loop fraction in [0, 1)".into());
                }
                args.water_phase = Some(phase);
            }
            "--warm-precipitation" => args.warm_precipitation = true,
            "--renderdoc" => args.renderdoc = true,
            "--character" => args.character = Some(value()?),
            "--clip" => args.clip = value()?,
            "--villagers" => args.villagers = true,
            "-h" | "--help" => return Ok(None),
            _ => return Err(format!("unknown option {arg}")),
        }
    }
    if args.freeze_animation && args.screenshot.is_none() {
        return Err("--freeze-animation requires --screenshot".into());
    }
    if args.warm_precipitation && !args.freeze_animation {
        return Err("--warm-precipitation requires --freeze-animation".into());
    }
    if args.field_haze_plus_probe.is_some() && args.player_haze_root.is_some() {
        return Err("--field-haze-plus-probe and --player-haze-root select different haze sources".into());
    }
    if args.field_haze_probe_emission.is_some() && args.field_haze_plus_probe.is_none() {
        return Err("--field-haze-probe-emission requires --field-haze-plus-probe".into());
    }
    let haze_warm_override = args.field_haze_warm_step.is_some() || args.field_haze_warm_time.is_some();
    if args.field_haze_plus_probe.is_none()
        && args.player_haze_root.is_none()
        && (haze_warm_override || args.field_haze_ground_projection)
    {
        return Err("field haze controls require --field-haze-plus-probe or --player-haze-root".into());
    }
    if args.player_haze_root.is_some() && haze_warm_override && !args.freeze_animation {
        return Err("player field haze warmup overrides require --freeze-animation".into());
    }
    if args.field_grass_gbuffer
        && (!matches!(args.terrain_gbuffer, Some(terrain_gbuffer::TerrainGBuffer::Lighting))
            || args.occlusion_culling
            || grass::grass_prepass_enabled(false))
    {
        return Err("--field-grass-gbuffer requires --terrain-deferred without --occlusion-culling or BOTW_GRASS_PREPASS".into());
    }
    if args.sky_cover_fixture.is_some() && args.screenshot.is_none() {
        return Err("--sky-cover-fixture requires --screenshot".into());
    }
    if args.native_shadow_projection.is_some() && args.shadow_fixture.is_some() {
        return Err("select either a live native shadow projection or --shadow-fixture".into());
    }
    if args.turf_fixture.is_some()
        && !matches!(args.terrain_gbuffer, Some(terrain_gbuffer::TerrainGBuffer::Lighting))
    {
        return Err("--turf-fixture requires --terrain-deferred".into());
    }
    if args.stone_fixture.is_some()
        && !matches!(args.terrain_gbuffer, Some(terrain_gbuffer::TerrainGBuffer::Lighting))
    {
        return Err("--stone-fixture requires --terrain-deferred".into());
    }
    if args.snow_turf_probe || args.grass_turf_probe {
        if args.turf_fixture.is_some() || (args.snow_turf_probe && args.grass_turf_probe) {
            return Err("select only one turf fixture or probe".into());
        }
        if args.camera.is_none()
            || args.screenshot.is_none()
            || !matches!(args.terrain_gbuffer, Some(terrain_gbuffer::TerrainGBuffer::Lighting))
        {
            return Err("turf probes require --camera, --screenshot and --terrain-deferred".into());
        }
    }
    if args.terrain_clipmap_height && (args.camera.is_none() || args.screenshot.is_none()) {
        return Err("--terrain-clipmap-height requires --camera and --screenshot".into());
    }
    if args.terrain_clipmap_exclusion.is_some() && !args.terrain_clipmap_height {
        return Err("--terrain-clipmap-exclude requires --terrain-clipmap-height".into());
    }
    if args.local_light_test
        && !matches!(args.terrain_gbuffer, Some(terrain_gbuffer::TerrainGBuffer::Lighting))
    {
        return Err("--local-light-test requires --terrain-deferred".into());
    }
    if let Some(audit) = &args.locational_light_audit {
        let screenshot = args.screenshot.as_ref()
            .ok_or("--locational-light-audit requires --screenshot")?;
        if screenshot == audit {
            return Err("--locational-light-audit needs a separate output path".into());
        }
    }
    if !args.local_light_fixture_locators.is_empty()
        && (args.local_light_fixtures.is_empty() || args.camera.is_none() || args.screenshot.is_none())
    {
        return Err("--local-light-fixture-locator requires --local-light-fixture, --camera and --screenshot".into());
    }
    if args.local_light_fixture_locators.len() > args.local_light_fixtures.len() {
        return Err("supply at most one --local-light-fixture-locator per --local-light-fixture".into());
    }
    if args.local_light_fixture_radiance != local_light_fixture::FixtureRadiance::Captured
        && args.local_light_fixture_locators.is_empty()
    {
        return Err("--local-light-fixture-repack requires --local-light-fixture-locator".into());
    }
    if args.local_light_occlusion_bake.is_some() && !args.authored_local_lights {
        return Err("--local-light-occlusion-bake requires --authored-local-lights".into());
    }
    if args.authored_local_lights {
        if args.local_light_test || !args.local_light_fixtures.is_empty() {
            return Err("--authored-local-lights requires its own local-light lane".into());
        }
        if !matches!(args.terrain_gbuffer, Some(terrain_gbuffer::TerrainGBuffer::Lighting)) {
            return Err("--authored-local-lights requires --terrain-deferred".into());
        }
    }
    if args.local_light_generated_lut && args.local_light_fixtures.is_empty() {
        return Err("--local-light-generated-lut requires a local-light fixture".into());
    }
    if !args.local_light_fixtures.is_empty() {
        if args.local_light_test {
            return Err("--local-light-fixture conflicts with --local-light-test".into());
        }
        if !matches!(args.terrain_gbuffer, Some(terrain_gbuffer::TerrainGBuffer::Lighting)) {
            return Err("--local-light-fixture requires --terrain-deferred".into());
        }
    }
    if args.renderdoc && args.screenshot.is_none() {
        return Err("--renderdoc requires --screenshot".into());
    }
    if args.cube_origin.is_some() && args.cube_focus_distance.is_some() {
        return Err("select either --cube-origin or --cube-focus-distance".into());
    }
    if args.capture_cube_face.is_some() && args.screenshot.is_none() {
        return Err("--capture-cube-face requires --screenshot".into());
    }
    if args.renderdoc && !cfg!(windows) {
        return Err("--renderdoc offscreen capture requires Windows".into());
    }
    args.assets = args
        .assets
        .canonicalize()
        .map_err(|e| format!("{}: {e} (run `cargo bake` first)", args.assets.display()))?;
    Ok(Some(args))
}

fn parse_projection(text: &str) -> Result<PerspectiveProjection, String> {
    let invalid = || {
        format!("--projection needs fov,near,far with 0 < fov < 180 and 0 < near < far, got {text}")
    };
    let values: Vec<f32> = text
        .split(',')
        .map(parse_number)
        .collect::<Result<_, _>>()
        .map_err(|_| invalid())?;
    let [fov, near, far] = values.as_slice() else {
        return Err(invalid());
    };
    if !(*fov > 0.0 && *fov < 180.0 && *near > 0.0 && *near < *far && far.is_finite()) {
        return Err(invalid());
    }
    Ok(PerspectiveProjection {
        fov: fov.to_radians(),
        near: *near,
        far: *far,
        ..default()
    })
}

fn parse_resolution(text: &str) -> Result<(u32, u32), String> {
    let invalid = || format!("--resolution needs positive WxH dimensions, got {text}");
    let (width, height) = text.split_once(['x', 'X']).ok_or_else(invalid)?;
    let width = parse_number(width).map_err(|_| invalid())?;
    let height = parse_number(height).map_err(|_| invalid())?;
    if width == 0 || height == 0 {
        return Err(invalid());
    }
    Ok((width, height))
}

/// `HH`, `HH:MM` or `HH:MM:SS` as hours.
fn parse_time(text: &str) -> Result<f32, String> {
    let (hours, minute_and_second) = text.split_once(':').unwrap_or((text, "0"));
    let (minutes, seconds) = minute_and_second
        .split_once(':')
        .unwrap_or((minute_and_second, "0"));
    let (hours, minutes): (u32, u32) = (parse_number(hours)?, parse_number(minutes)?);
    let seconds = parse_number::<f32>(seconds)?;
    if hours > 24 || minutes > 59 || !(0.0..60.0).contains(&seconds) {
        return Err(format!("--time needs HH:MM[:SS], got {text}"));
    }
    Ok(hours as f32 + minutes as f32 / 60.0 + seconds / 3600.0)
}

fn parse_number<T: std::str::FromStr>(text: &str) -> Result<T, String> {
    text.trim()
        .parse()
        .map_err(|_| format!("not a number: {text}"))
}

fn main() -> AppExit {
    let args = match parse_args() {
        Ok(Some(args)) => args,
        Ok(None) => {
            print!("{USAGE}");
            return AppExit::Success;
        }
        Err(error) => {
            eprintln!("error: {error}\n\n{USAGE}");
            return AppExit::error();
        }
    };
    if args.water_phase.is_some()
        && let Err(message) = water_material::validate_phase_assets(&args.assets)
    {
        eprintln!("--water-phase: {message}. Run bake --only water");
        return AppExit::error();
    }
    let mut local_light_fixtures = Vec::with_capacity(args.local_light_fixtures.len());
    for path in &args.local_light_fixtures {
        match local_light_fixture::LocalLightCapture::read(path, args.local_light_generated_lut) {
            Ok(fixture) => local_light_fixtures.push(fixture),
            Err(error) => {
                eprintln!("error: local-light fixture {}: {error}", path.display());
                return AppExit::error();
            }
        }
    }
    let sky_cover_fixture = if let Some(path) = &args.sky_cover_fixture {
        match sky_occlusion::SkyCoverFixture::read(path) {
            Ok(fixture) => Some(fixture),
            Err(error) => {
                eprintln!("error: sky-cover fixture {}: {error}", path.display());
                return AppExit::error();
            }
        }
    } else {
        None
    };
    let cloud_capture_state = if let Some(path) = &args.cloud_capture_state {
        match clouds::reduced::CloudCaptureState::read(path) {
            Ok(state) => Some(state),
            Err(error) => {
                eprintln!("error: cloud state {}: {error}", path.display());
                return AppExit::error();
            }
        }
    } else {
        None
    };
    let shadow_fixture = if let Some(path) = &args.shadow_fixture {
        if args.screenshot.is_none() || args.camera.is_none() || args.shadow_cascades.is_some() {
            eprintln!(
                "error: --shadow-fixture needs --camera and --screenshot and supplies its own splits"
            );
            return AppExit::error();
        }
        match shadow_fixture::ShadowFixture::read(path) {
            Ok(fixture) => Some(fixture),
            Err(error) => {
                eprintln!("error: shadow fixture {}: {error}", path.display());
                return AppExit::error();
            }
        }
    } else {
        None
    };
    let shadow_cascades = shadow_fixture
        .as_ref()
        .map(|fixture| fixture.splits)
        .or(args.shadow_cascades);
    let source = match TerrainSource::open(args.assets.clone()) {
        Ok(source) => Arc::new(source),
        Err(error) => {
            eprintln!("error: {error} (run `cargo bake` first)");
            return AppExit::error();
        }
    };
    println!("terrain: {}", source.describe());
    let places: Places =
        asset_format::read_ron(&args.assets.join(asset_format::paths::PLACES)).unwrap_or_default();
    let place_name = args
        .place
        .clone()
        .unwrap_or_else(|| source.region().to_owned());
    let Some(place) = places.find(&place_name) else {
        eprintln!("error: no place named {place_name} in places.ron");
        return AppExit::error();
    };
    // The marker's own height is not the ground's; look at the ground.
    let mut sampler = HeightSampler::new(source.clone());
    let near_height_clipmap = if args.terrain_clipmap_height {
        let [x, _, z, ..] = args.camera.expect("validated fixed camera");
        let Some(clipmap) = sampler.enable_visual_clipmap(Vec2::new(x, z)) else {
            eprintln!("error: missing baked height coverage for the near clipmap");
            return AppExit::error();
        };
        Some(clipmap)
    } else {
        None
    };
    let stone_fixture = if let Some(path) = &args.stone_fixture {
        match grass::stone::StoneFixture::read(path, &args.assets, &sampler) {
            Ok(fixture) => Some(fixture),
            Err(error) => {
                eprintln!("error: stone fixture {}: {error}", path.display());
                return AppExit::error();
            }
        }
    } else {
        None
    };
    let turf_fixture = if let Some(path) = &args.turf_fixture {
        match grass::turf::TurfFixture::read(path, &sampler) {
            Ok(fixture) => Some(fixture),
            Err(error) => {
                eprintln!("error: turf fixture {}: {error}", path.display());
                return AppExit::error();
            }
        }
    } else if args.snow_turf_probe || args.grass_turf_probe {
        let [x, y, z, ..] = args.camera.unwrap();
        let build = if args.snow_turf_probe {
            grass::turf::TurfFixture::from_baked_snow
        } else {
            grass::turf::TurfFixture::from_baked_grass
        };
        match build(&args.assets, &sampler, Vec3::new(x, y, z)) {
            Ok(turf) => Some(turf),
            Err(error) => {
                eprintln!("error: turf probe: {error}");
                return AppExit::error();
            }
        }
    } else {
        None
    };
    let cross_fixture = if let Some(path) = &args.cross_card_fixture {
        let Some(camera) = args.camera.filter(|_| args.screenshot.is_some()) else {
            eprintln!("error: --cross-card-fixture needs --camera and --screenshot");
            return AppExit::error();
        };
        match grass::CrossCardFixture::read(
            path,
            &args.assets,
            &sampler,
            camera,
            args.projection.fov,
        ) {
            Ok(fixture) => Some(fixture),
            Err(error) => {
                eprintln!("error: cross-card fixture {}: {error}", path.display());
                return AppExit::error();
            }
        }
    } else {
        None
    };
    let [x, _, z] = place.position;
    let ground = sampler.height_at(x, z).unwrap_or(place.position[1]);
    let start = match args.camera {
        Some([x, y, z, yaw, pitch]) => {
            let fly = FlyCamera {
                yaw: yaw.to_radians(),
                pitch: pitch.to_radians(),
                speed: FLY_SPEED,
            };
            (
                Transform::from_xyz(x, y, z).with_rotation(fly.rotation()),
                fly,
            )
        }
        None => {
            println!("start: {} at ({x:.1}, {ground:.1}, {z:.1})", place.marker);
            camera::Viewpoint::over(&place.marker, Vec3::new(x, ground, z)).camera(FLY_SPEED)
        }
    };

    // A character stands on the ground where the camera looks, facing it.
    let cast: Vec<cast::CastMember> = args
        .character
        .iter()
        .map(|name| {
            let (camera, _) = &start;
            let position = ground_ahead(&sampler, camera);
            let to_camera = camera.translation - position;
            cast::CastMember {
                name: name.clone(),
                position,
                yaw: to_camera.x.atan2(to_camera.z),
                clip: args.clip.clone(),
                phase: 0.0,
            }
        })
        // SI-CHR-03: UMii assembly still needs proportions and face setup.
        .chain(if args.villagers {
            villagers(&args.assets)
        } else {
            Vec::new()
        })
        .collect();

    // SI-RUN-01: window 1600x900 (the game renders 1280x720).
    let (width, height) = args.resolution.unwrap_or((1600, 900));
    let mut resolution = WindowResolution::new(width, height);
    if args.resolution.is_some() || !args.hidpi {
        resolution = resolution.with_scale_factor_override(1.0);
    }
    // Screenshots show the time they were asked for.
    let time_flows = args.screenshot.is_none();
    // The game's sky (dome, cube map) only with the baked sky.
    let baked_sky = args.assets.join(asset_format::paths::ENV_PARAMS).exists();
    if args.capture_cube_face.is_some() && !baked_sky {
        eprintln!("error: --capture-cube-face requires the baked environment");
        return AppExit::error();
    }
    let terrain_look = (
        look::LookPlugin,
        deferred_light::DeferredLightPlugin {
            assets: args.assets.clone(),
        },
        sky_occlusion::SkyOcclusionPlugin {
            sampler: sampler.clone(),
        },
        terrain_material::TerrainMaterialPlugin {
            assets: args.assets.clone(),
        },
        water_material::WaterMaterialPlugin {
            assets: args.assets.clone(),
            phase: args.water_phase,
        },
        cubemap::CubeMapPlugin {
            enabled: baked_sky,
            temporal: args.temporal_cubemap,
            native_filter: args.native_cubemap_filter,
            face_feedback: !args.cube_no_feedback,
            origin: args.cube_origin,
            focus_distance: args.cube_focus_distance.unwrap_or(0.0),
        },
    );
    let world_objects = (
        object_material::ObjectMaterialPlugin,
        model_water::ModelWaterPlugin,
        models::ModelsPlugin {
            assets: args.assets.clone(),
        },
        objects::ObjectsPlugin {
            assets: args.assets.clone(),
        },
        effects::EffectsPlugin {
            assets: args.assets.clone(),
            sampler: sampler.clone(),
        },
        far_trees::FarTreesPlugin {
            assets: args.assets.clone(),
        },
        grass::GrassPlugin {
            assets: args.assets.clone(),
            sampler: sampler.clone(),
            reach: args.grass_reach,
        },
        character::CharacterPlugin {
            assets: args.assets.clone(),
        },
        cast::CastPlugin { cast },
    );
    let sky = (
        clouds::CloudsPlugin {
            shadow_offset: args.cloud_shadow_offset,
        },
        fog::FogPlugin {
            assets: args.assets.clone(),
        },
        sky_lut::SkyLutPlugin {
            assets: args.assets.clone(),
        },
        postfx::PostFxPlugin,
    );
    let mut app = App::new();
    app.insert_resource(diagnostics::ProfileLog(args.profile));
    // A hidden/unfocused window otherwise sleeps between updates, including
    // offscreen captures. Disable that throttle for screenshots and no-vsync runs.
    if args.screenshot.is_some() || args.no_vsync {
        app.insert_resource(WinitSettings::continuous());
    }
    let plugins = DefaultPlugins
        .set(WindowPlugin {
            primary_window: Some(Window {
                title: "botw renderer".into(),
                resolution,
                present_mode: if args.no_vsync {
                    PresentMode::AutoNoVsync
                } else {
                    PresentMode::AutoVsync
                },
                // Screenshots draw off screen (`capture.rs`) and log
                // the frame time: no window to hold them to the
                // display's refresh.
                visible: args.screenshot.is_none(),
                ..default()
            }),
            ..default()
        })
        .set(AssetPlugin {
            file_path: args.assets.to_string_lossy().into_owned(),
            ..default()
        });
    app.add_plugins(plugins);
    if args.authored_local_lights
        && let Err(error) = local_light_fixture::install_authored(
            &mut app, sampler.clone(), args.local_light_occlusion_bake.as_deref(),
        )
    {
        eprintln!("error: {error}");
        return AppExit::error();
    }
    if !local_light_fixtures.is_empty() {
        local_light_fixture::LocalLightCapture::install(
            local_light_fixtures,
            &mut app,
            args.local_light_fixture_locators,
            args.local_light_fixture_radiance,
            sampler.clone(),
        );
    }
    if let Some(fixture) = shadow_fixture {
        fixture.install(&mut app);
    }
    if let Some(projection) = args.native_shadow_projection {
        projection.install(&mut app);
    }
    if let Some(fixture) = cross_fixture {
        fixture.install(&mut app);
    }
    if let Some(fixture) = turf_fixture {
        fixture.install(&mut app);
    }
    if let Some(fixture) = stone_fixture {
        fixture.install(&mut app);
    }
    if let Some(path) = args.locational_light_audit.clone() {
        locational_light_audit::install(&mut app, path);
    }
    if let Some(transform) = args.field_haze_plus_probe {
        effects::install_field_haze_plus_probe(
            &mut app,
            transform,
            args.field_haze_probe_emission.unwrap_or(1.0),
            args.field_haze_warm_step.unwrap_or(1),
            args.field_haze_warm_time,
            args.field_haze_ground_projection,
        );
    }
    if !args.fire_probes.is_empty() {
        let extra_lights: Vec<local_light_fixture::ExtraPointLight> = args
            .fire_probes
            .iter()
            .map(|p| {
                let mut pos = p.position;
                if let Some(h) = sampler.height_at(pos.x, pos.z) {
                    pos.y = pos.y.max(h);
                }
                local_light_fixture::ExtraPointLight {
                    position: pos + Vec3::new(0.0, 0.7 * p.scale, 0.0),
                    color: Vec3::new(1.0, 0.28, 0.05),
                    intensity: 4.5 * p.scale,
                }
            })
            .collect();
        app.insert_resource(local_light_fixture::ExtraPointLights(extra_lights));
        effects::install_fire_probes(&mut app, args.fire_probes.clone(), sampler.clone());
    }
    if !args.lightning_strikes.is_empty() {
        effects::install_lightning_strike_probes(
            &mut app,
            args.lightning_strikes.clone(),
            sampler.clone(),
        );
    }
    if let Some(path) = std::env::var_os("BOTW_AUTHORED_EFFECT_PROBE")
        && let Err(error) = effects::install_authored_effect_probe(&mut app, std::path::Path::new(&path))
    {
        eprintln!("error: {error}");
        return AppExit::error();
    }
    if let Some((root, speed)) = args.player_haze_root {
        effects::install_player_haze_source(
            &mut app,
            root,
            speed,
            args.freeze_animation.then_some((
                args.field_haze_warm_step.unwrap_or(1),
                args.field_haze_warm_time,
            )),
            args.field_haze_ground_projection,
        );
    }
    if let Some(fixture) = sky_cover_fixture {
        app.insert_resource(fixture);
    }
    if let Some(state) = cloud_capture_state {
        app.insert_resource(state);
    }
    if let Some(path) = args.screenshot.clone() {
        app.add_plugins(capture::CapturePlugin {
            path,
            freeze_animation: args.freeze_animation,
            cube_face: args.capture_cube_face,
            #[cfg(windows)]
            renderdoc: args.renderdoc,
        });
    }
    if args.warm_precipitation {
        app.insert_resource(effects::WarmPrecipitation::from_env());
    }
    if let Some(index) = args.bloom_history {
        app.insert_resource(climate::BloomHistory(index));
    }
    if let Some(percent) = args.air_moisture {
        app.insert_resource(fog::FixedMoisture(percent));
    }
    app.add_plugins(precipitation::PrecipitationPlugin)
        .add_plugins(volume_mask::VolumeMaskPlugin)
        .add_plugins(lightning::LightningPlugin {
            sampler: sampler.clone(),
            forced_flash: args.lightning_flash,
        })
        .add_plugins(ready::ReadyPlugin)
        .insert_resource(ClearColor(Color::BLACK))
        .insert_resource(GlobalAmbientLight::NONE)
        .add_plugins((
            terrain_look,
            world_objects,
            sky,
            TerrainPlugin {
                source,
                settings: TerrainSettings {
                    cube_shading: if baked_sky {
                        args.cube_shading
                    } else {
                        CubeTerrainShading::Field
                    },
                    centered_fine_grid: args.terrain_centered_grid,
                    near_height_clipmap,
                    clipmap_exclusion: args.terrain_clipmap_exclusion,
                    ..default()
                },
            },
        ))
        .add_plugins(climate::ClimatePlugin {
            assets: args.assets.clone(),
            weather: args.weather,
        })
        .add_plugins(daynight::DayNightPlugin {
            start: args.time.unwrap_or(daynight::DEFAULT_START),
            flowing: time_flows,
            assets: args.assets.clone(),
            shadow_cascades,
        })
        .add_systems(
            Startup,
            move |commands: Commands, media: ResMut<Assets<ScatteringMedium>>| {
                setup_scene(
                    commands,
                    media,
                    start,
                    args.projection.clone(),
                    args.occlusion_culling,
                    args.terrain_gbuffer,
                )
            },
        );
    if let Some(mode) = args.terrain_gbuffer {
        app.add_plugins(terrain_gbuffer::TerrainGBufferPlugin {
            mode,
            local_light_test: args.local_light_test,
            live_grass: args.field_grass_gbuffer,
        });
    }
    app.add_plugins(CameraPlugin);
    if args.screenshot.is_none() {
        app.add_plugins(diagnostics::DiagnosticsPlugin);
        app.add_plugins(viewer::ViewerPlugin { places, sampler });
    }
    app.run()
}

/// Where the camera's view meets the terrain (marching along it a metre at
/// a time, then halving), or the ground 10 m ahead if it does not within
/// 3 km.
fn ground_ahead(sampler: &HeightSampler, camera: &Transform) -> Vec3 {
    let (from, dir) = (camera.translation, *camera.forward());
    let below = |t: f32| {
        let p = from + dir * t;
        sampler.height_at(p.x, p.z).is_some_and(|h| p.y <= h)
    };
    let hit = (1..3000).map(|t| t as f32).find(|&t| below(t));
    let t = match hit {
        Some(t) => {
            let (mut lo, mut hi) = (t - 1.0, t);
            for _ in 0..20 {
                let mid = 0.5 * (lo + hi);
                if below(mid) {
                    hi = mid;
                } else {
                    lo = mid;
                }
            }
            hi
        }
        None => 10.0,
    };
    let p = from + dir * t;
    Vec3::new(p.x, sampler.height_at(p.x, p.z).unwrap_or(p.y), p.z)
}

fn setup_scene(
    mut commands: Commands,
    mut media: ResMut<Assets<ScatteringMedium>>,
    (transform, fly): (Transform, FlyCamera),
    projection: PerspectiveProjection,
    occlusion_culling: bool,
    terrain_gbuffer: Option<terrain_gbuffer::TerrainGBuffer>,
) {
    // A physically based sky: the atmosphere draws the sky and lights the
    // scene through an environment map. Its own haze over the terrain (the
    // aerial perspective) would lie under the game's (`fog.rs`) and wash the
    // distance out twice, so the planet is scaled up until the world spans a
    // few metres of its air: the sky barely changes (the camera sits
    // `AIR_SCALE` times lower in it), the terrain gets no haze from it.
    // SI-RUN-04: Bevy atmosphere for the no-dump path.
    let atmosphere = Atmosphere::earth(media.add(ScatteringMedium::earth(256, 256)));
    let planet = Transform::from_translation(-Vec3::Y * atmosphere.inner_radius * AIR_SCALE)
        .with_scale(Vec3::splat(AIR_SCALE));
    commands.spawn((atmosphere, GlobalTransform::from(planet)));
    let mut camera = commands.spawn((
        Camera3d::default(),
        MainView,
        Projection::Perspective(projection),
        transform,
        fly,
        Msaa::Off,
        AtmosphereSettings::default(),
        AtmosphereEnvironmentMapLight {
            intensity: daynight::SKY_LIGHT,
            ..default()
        },
        Exposure {
            ev100: daynight::DAY_EV100,
        },
        // The game's bloom and tone curve replace Bevy's (`postfx.rs`).
        Hdr,
        Tonemapping::None,
        // The field's ambient occlusion and the clouds' reduced buffer read
        // the depth around a pixel; water reads the depth of what lies
        // under it.
        DepthPrepass,
    ));
    if let Some(mode) = terrain_gbuffer {
        camera.insert(mode);
        if matches!(mode, terrain_gbuffer::TerrainGBuffer::Lighting) {
            camera.insert(NormalPrepass);
        }
    }
    if occlusion_culling {
        camera.insert(OcclusionCulling);
    }
}

/// The villagers the map places (`characters/umii/placed.ron`, `cargo bake
/// --only npcs`), each looping its idle from its own point in the loop.
fn villagers(assets: &std::path::Path) -> Vec<cast::CastMember> {
    let path = assets.join(asset_format::paths::UMII_PLACED);
    let Ok(placed) = asset_format::read_ron::<asset_format::character::PlacedCharacters>(&path)
    else {
        return Vec::new();
    };
    placed
        .placed
        .into_iter()
        .map(|p| cast::CastMember {
            name: p.character,
            position: Vec3::from(p.translate),
            // The map turns villagers about the vertical only.
            yaw: p.rotate[1],
            clip: String::new(),
            // Ours: a phase from the placement's hash.
            phase: (p.hash_id % 997) as f32 / 997.0 * 4.0,
        })
        .collect()
}
