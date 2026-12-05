// SI-RUN-07: screenshot capture uses the renderer's readiness checks.
//! `--screenshot`: once everything around the camera has loaded
//! (`ready::WorldReady`: terrain, the environment, the sky's medium, cloud
//! shadows, the map of what covers the sky, pipelines) and another
//! [`MEASURED_FRAMES`] frames have been drawn (their mean frame time is
//! logged), save one frame of the main view and exit. The view draws into
//! an image of the window's size rather than the window: macOS stops
//! presenting to a covered window, and its shot came out black. A
//! screenshot waits for streaming and pipeline readiness.

use std::path::PathBuf;

use bevy::asset::RenderAssetUsages;
use bevy::camera::{CameraMainTextureUsages, RenderTarget};
use bevy::prelude::*;
use bevy::render::extract_resource::{ExtractResource, ExtractResourcePlugin};
use bevy::render::gpu_readback::{Readback, ReadbackComplete};
use bevy::render::render_resource::{
    CommandEncoder, Extent3d, TexelCopyBufferInfo, TexelCopyBufferLayout, Texture, TextureAspect,
    TextureFormat, TextureUsages,
};
use bevy::render::storage::ShaderBuffer;
use bevy::render::view::screenshot::{Screenshot, ScreenshotCaptured, save_to_disk};
use bevy::ui::IsDefaultUiCamera;
use bevy::window::PrimaryWindow;

use crate::camera::{MainCamera, MainView};
use crate::cubemap::{CubeTargets, DrawnFace};
use crate::deferred_light::CubeMean;
use crate::ready::{ReadySystems, WorldReady};
use crate::terrain::TerrainStats;
use crate::terrain_gbuffer::FieldPreshading;
use crate::water_material::WaterFollow;

#[cfg(windows)]
mod renderdoc;

pub struct CapturePlugin {
    pub path: PathBuf,
    pub freeze_animation: bool,
    pub cube_face: Option<u8>,
    #[cfg(windows)]
    pub renderdoc: bool,
}

impl Plugin for CapturePlugin {
    fn build(&self, app: &mut App) {
        // The game's draws differ every session; shots repeat.
        app.insert_resource(crate::clouds::GlobalRandom::fixed());
        if self.freeze_animation {
            app.world_mut().resource_mut::<Time<Virtual>>().pause();
        }
        // The shot waits for the water to have the sky's clouds: with the
        // world wind they move every frame, so while waiting the water
        // takes them every frame; the
        // measured frames keep its usual steps.
        app.insert_resource(WaterFollow { interval: 0.0 });
        app.insert_resource(Capture {
            path: self.path.clone(),
            freeze_animation: self.freeze_animation,
            cube_face: self.cube_face,
            settled_frames: 0,
            readiness_timeout_secs: std::env::var("BOTW_CAPTURE_READY_TIMEOUT_SECS")
                .ok()
                .and_then(|value| value.parse::<f64>().ok())
                .filter(|value| value.is_finite() && *value > 0.0)
                .unwrap_or(TIMEOUT_SECS),
            state: State::Waiting,
            target: Handle::default(),
            cube_audit: cube_audit_enabled(),
            field_audit: field_audit_enabled(),
            scene_audit: std::env::var_os("BOTW_CAPTURE_SCENE").as_deref() == Some("1".as_ref()),
            reduced_haze_audit: reduced_haze_audit_enabled(),
            reads_pending: 0,
            audit_started: 0.0,
            audit_failed: false,
        })
        .add_plugins(ExtractResourcePlugin::<SceneReadback>::default())
        .add_plugins(ExtractResourcePlugin::<ReducedHazeReadback>::default())
        .add_systems(PostStartup, render_offscreen)
        .add_systems(Last, capture.after(ReadySystems));
        #[cfg(windows)]
        if self.renderdoc {
            renderdoc::install(app);
        }
    }
}

/// Frames everything must stay loaded before the shot, so streaming
/// finishes splitting down and the GPU has every texture.
const SETTLED_FRAMES: u32 = 30;
/// Never before this many seconds: pipelines are only queued once the
/// things that need them are first drawn.
const MIN_SECS: f32 = 3.0;
/// Frames drawn after loading before the shot; their mean frame time is
/// logged (the overlay's FPS is a smoothed value of the same frames).
const MEASURED_FRAMES: u32 = 300;
/// Default wall-clock limit for capture waits.
const TIMEOUT_SECS: f64 = 120.0;

#[derive(Resource)]
struct Capture {
    path: PathBuf,
    freeze_animation: bool,
    cube_face: Option<u8>,
    settled_frames: u32,
    readiness_timeout_secs: f64,
    state: State,
    /// What the main view draws into.
    target: Handle<Image>,
    cube_audit: bool,
    field_audit: bool,
    scene_audit: bool,
    reduced_haze_audit: bool,
    reads_pending: u8,
    audit_started: f64,
    audit_failed: bool,
}

pub(crate) fn cube_audit_enabled() -> bool {
    std::env::var_os("BOTW_CAPTURE_CUBE_MIP0").as_deref() == Some("1".as_ref())
}

pub(crate) fn field_audit_enabled() -> bool {
    std::env::var_os("BOTW_CAPTURE_FIELD").as_deref() == Some("1".as_ref())
}

pub(crate) fn reduced_haze_audit_enabled() -> bool {
    std::env::var_os("BOTW_CAPTURE_REDUCED_HAZE").as_deref() == Some("1".as_ref())
}

fn read_image(
    commands: &mut Commands,
    capture: &mut Capture,
    images: &Assets<Image>,
    label: &str,
    layers: u32,
    handle: &Handle<Image>,
) -> Result<(), &'static str> {
    let descriptor = &images
        .get(handle)
        .ok_or("missing image")?
        .texture_descriptor;
    let (tag, bytes_per_texel) = match descriptor.format {
        TextureFormat::Rgba16Float => ("rgba16f", 8),
        TextureFormat::Rgba8Unorm => ("rgba8", 4),
        TextureFormat::Rg32Float => ("rg32f", 8),
        TextureFormat::Rg11b10Ufloat => ("r11g11b10f", 4),
        _ => return Err("unsupported image format"),
    };
    let size = descriptor.size;
    if size.depth_or_array_layers != layers || !descriptor.usage.contains(TextureUsages::COPY_SRC) {
        return Err("unexpected layer count or missing COPY_SRC");
    }
    let row = (size.width * bytes_per_texel).next_multiple_of(256);
    let expected = (u64::from(row) * u64::from(size.height) * u64::from(layers)) as usize;
    let path = capture.path.with_extension(format!("{label}.{tag}"));
    read_attachment(
        commands,
        capture,
        Readback::texture(handle.clone()),
        path,
        expected,
    );
    Ok(())
}

fn read_attachment(
    commands: &mut Commands,
    capture: &mut Capture,
    request: Readback,
    path: PathBuf,
    expected: usize,
) {
    capture.reads_pending += 1;
    commands.spawn(request).observe(
        move |event: On<ReadbackComplete>, mut capture: ResMut<Capture>, mut commands: Commands| {
            if event.data.len() != expected {
                error!(
                    "readback {}: expected {expected} bytes, saw {}",
                    path.display(),
                    event.data.len()
                );
                capture.audit_failed = true;
            } else if let Err(error) = std::fs::write(&path, &event.data) {
                error!("readback {}: {error}", path.display());
                capture.audit_failed = true;
            }
            capture.reads_pending -= 1;
            commands.entity(event.entity).despawn();
        },
    );
}

#[derive(Resource, ExtractResource, Clone)]
pub(crate) struct SceneReadback {
    pub(crate) buffer: Handle<ShaderBuffer>,
    width: u32,
    height: u32,
}

impl SceneReadback {
    fn row_pitch(&self, bytes_per_texel: u32) -> u32 {
        (self.width * bytes_per_texel).next_multiple_of(256)
    }

    fn hdr_bytes(&self) -> u64 {
        u64::from(self.row_pitch(8)) * u64::from(self.height)
    }

    fn bytes(&self) -> u64 {
        self.hdr_bytes() + u64::from(self.row_pitch(4)) * u64::from(self.height)
    }

    pub(crate) fn copy(
        &self,
        encoder: &mut CommandEncoder,
        buffer: &bevy::render::render_resource::Buffer,
        hdr: &Texture,
        depth: &Texture,
    ) {
        let size = Extent3d {
            width: self.width,
            height: self.height,
            depth_or_array_layers: 1,
        };
        if hdr.format() != TextureFormat::Rgba16Float
            || depth.format() != TextureFormat::Depth32Float
            || hdr.size() != size
            || depth.size() != size
            || hdr.sample_count() != 1
            || depth.sample_count() != 1
        {
            error!("scene readback: expected full-viewport, single-sample RGBA16F and D32");
            return;
        }
        for (texture, offset, pitch, aspect) in [
            (hdr, 0, self.row_pitch(8), TextureAspect::All),
            (
                depth,
                self.hdr_bytes(),
                self.row_pitch(4),
                TextureAspect::DepthOnly,
            ),
        ] {
            let mut source = texture.as_image_copy();
            source.aspect = aspect;
            encoder.copy_texture_to_buffer(
                source,
                TexelCopyBufferInfo {
                    buffer,
                    layout: TexelCopyBufferLayout {
                        offset,
                        bytes_per_row: Some(pitch),
                        rows_per_image: None,
                    },
                },
                size,
            );
        }
    }
}

/// ReducedBuffer RGBA16F planes in drawing order: before camera near haze,
/// after camera near haze, after Fog01, and after the field haze.
#[derive(Resource, ExtractResource, Clone)]
pub(crate) struct ReducedHazeReadback {
    pub(crate) buffer: Handle<ShaderBuffer>,
    size: Extent3d,
}

impl ReducedHazeReadback {
    fn row_pitch(&self) -> u32 {
        (self.size.width * 8).next_multiple_of(256)
    }

    fn plane_bytes(&self) -> u64 {
        u64::from(self.row_pitch()) * u64::from(self.size.height)
    }

    pub(crate) fn copy_plane(
        &self,
        encoder: &mut CommandEncoder,
        buffer: &bevy::render::render_resource::Buffer,
        texture: &Texture,
        plane: u64,
    ) {
        if texture.format() != TextureFormat::Rgba16Float
            || texture.size() != self.size
            || texture.sample_count() != 1
            || !texture.usage().contains(TextureUsages::COPY_SRC)
        {
            error_once!("reduced haze readback: expected a single-sample RGBA16F copy source");
            return;
        }
        encoder.copy_texture_to_buffer(
            texture.as_image_copy(),
            TexelCopyBufferInfo {
                buffer,
                layout: TexelCopyBufferLayout {
                    offset: plane * self.plane_bytes(),
                    bytes_per_row: Some(self.row_pitch()),
                    rows_per_image: None,
                },
            },
            self.size,
        );
    }
}

/// Points the main view (and the overlay) at an image of the window's size.
fn render_offscreen(
    mut commands: Commands,
    mut capture: ResMut<Capture>,
    mut images: ResMut<Assets<Image>>,
    windows: Query<&Window, With<PrimaryWindow>>,
    mut views: Query<(Entity, &mut Camera3d, Option<&CameraMainTextureUsages>), With<MainView>>,
) {
    let size = windows
        .single()
        .map_or(UVec2::new(1600, 900), |w| w.physical_size());
    capture.target = images.add(Image::new_target_texture(
        size.x,
        size.y,
        TextureFormat::Rgba8UnormSrgb,
        None,
    ));
    for (view, mut camera, usage) in &mut views {
        if capture.scene_audit {
            let usage = usage.copied().unwrap_or_default().0 | TextureUsages::COPY_SRC;
            commands.entity(view).insert(CameraMainTextureUsages(usage));
            camera.depth_texture_usages =
                (TextureUsages::from(camera.depth_texture_usages) | TextureUsages::COPY_SRC).into();
        }
        commands.entity(view).insert((
            RenderTarget::Image(capture.target.clone().into()),
            IsDefaultUiCamera,
        ));
    }
}

#[derive(PartialEq)]
enum State {
    Waiting,
    /// Loaded; frames drawn since and the real time they started at.
    Measuring(u32, f64),
    /// Measured; the water catching up with the clouds again.
    Settling(f64),
    Requested,
    Saved(u32),
}

fn capture(
    mut commands: Commands,
    mut capture: ResMut<Capture>,
    stats: Res<TerrainStats>,
    world: Res<WorldReady>,
    time: Res<Time>,
    real: Res<Time<Real>>,
    mut follow: ResMut<WaterFollow>,
    drawn_face: Option<Res<DrawnFace>>,
    cubes: Option<Res<CubeTargets>>,
    field: Option<Res<FieldPreshading>>,
    cube_mean: Option<Res<CubeMean>>,
    maps: Query<&EnvironmentMapLight, MainCamera>,
    images: Res<Assets<Image>>,
    mut buffers: ResMut<Assets<ShaderBuffer>>,
    mut exit: MessageWriter<AppExit>,
    #[cfg(windows)] mut renderdoc: Option<ResMut<renderdoc::Request>>,
) {
    if let Some(error) = world.render_error() {
        error!("capture: shader compilation failed: {error}");
        exit.write(AppExit::error());
        return;
    }
    let now = real.elapsed_secs_f64();
    let elapsed = if capture.freeze_animation {
        real.elapsed_secs()
    } else {
        time.elapsed_secs()
    };
    match capture.state {
        State::Waiting => {
            let settled = world.pending().is_empty();
            capture.settled_frames = if settled {
                capture.settled_frames + 1
            } else {
                0
            };
            let ready = capture.settled_frames >= SETTLED_FRAMES && elapsed > MIN_SECS;
            if ready {
                capture.state = State::Measuring(0, now);
                follow.interval = WaterFollow::default().interval;
            } else if now >= capture.readiness_timeout_secs {
                error!(
                    "capture: readiness timed out; pending {:?}",
                    world.pending()
                );
                exit.write(AppExit::error());
            }
        }
        State::Measuring(frames, start) if frames < MEASURED_FRAMES => {
            capture.state = State::Measuring(frames + 1, start);
        }
        State::Measuring(frames, start) => {
            let mean = (now - start) / f64::from(frames);
            info!(
                "frames after loading: {:.2} ms mean ({:.1} fps) over {frames}",
                mean * 1000.0,
                1.0 / mean
            );
            info!(
                "shot: {} tiles resident, {} loading, {:.1} s",
                stats.resident, stats.loading, elapsed
            );
            follow.interval = 0.0;
            capture.state = State::Settling(now);
        }
        State::Settling(start) => {
            if !world.pending().is_empty() {
                if now - start >= TIMEOUT_SECS {
                    error!("capture: settling timed out; pending {:?}", world.pending());
                    exit.write(AppExit::error());
                }
                return;
            }
            if let Some(face) = capture.cube_face {
                if drawn_face.as_ref().and_then(|drawn| drawn.0) != Some(face) {
                    if now - start >= TIMEOUT_SECS {
                        error!("capture: cubemap face {face} never became active");
                        exit.write(AppExit::error());
                    }
                    return;
                }
            }
            capture.state = State::Requested;
            capture.audit_started = now;
            if capture.scene_audit {
                let size = images.get(&capture.target).unwrap().texture_descriptor.size;
                let mut scene = SceneReadback {
                    buffer: Handle::default(),
                    width: size.width,
                    height: size.height,
                };
                let bytes = scene.bytes() as usize;
                scene.buffer =
                    buffers.add(ShaderBuffer::with_size(bytes, RenderAssetUsages::all()));
                let path = capture.path.with_extension("postfx-input.rgba16f-d32.bin");
                read_attachment(
                    &mut commands,
                    &mut capture,
                    Readback::buffer(scene.buffer.clone()),
                    path,
                    bytes,
                );
                commands.insert_resource(scene);
            }
            if capture.reduced_haze_audit {
                let frame = images.get(&capture.target).unwrap().texture_descriptor.size;
                let half = crate::clouds::reduced::reduced_size(UVec2::new(frame.width, frame.height));
                let mut probe = ReducedHazeReadback {
                    buffer: Handle::default(),
                    size: Extent3d {
                        width: half.x,
                        height: half.y,
                        depth_or_array_layers: 1,
                    },
                };
                let bytes = (probe.plane_bytes() * 4) as usize;
                probe.buffer =
                    buffers.add(ShaderBuffer::with_size(bytes, RenderAssetUsages::all()));
                let path = capture.path.with_extension("reduced-haze.rgba16f");
                read_attachment(
                    &mut commands,
                    &mut capture,
                    Readback::buffer(probe.buffer.clone()),
                    path,
                    bytes,
                );
                commands.insert_resource(probe);
            }
            if capture.field_audit {
                let start = (|| {
                    let field = field.as_ref().ok_or("requires deferred field lighting")?;
                    for (label, handle) in [
                        ("field-diffuse", &field.diffuse),
                        ("field-preshade-diffuse", &field.preshade_diffuse_audit),
                        ("field-fog", &field.fog_audit),
                        ("field-guides", &field.guides),
                        ("field-shadow", &field.shadow),
                        ("field-ambient", &field.ambient_audit),
                    ] {
                        let handle = handle.as_ref().ok_or("field target unavailable")?;
                        read_image(&mut commands, &mut capture, &images, label, 1, handle)?;
                    }
                    let mean = cube_mean.as_ref().ok_or("missing LightAnalyzer mean")?;
                    read_image(&mut commands, &mut capture, &images, "field-mean", 1, &mean.0)
                })();
                if let Err(error) = start {
                    error!("field readback: {error}");
                    exit.write(AppExit::error());
                    return;
                }
            }
            if capture.cube_audit {
                let start = (|| {
                    let cube = cubes.as_ref().ok_or("missing capture cube")?;
                    let map = maps
                        .iter()
                        .next()
                        .ok_or("requires temporal cubemap publication")?;
                    read_image(&mut commands, &mut capture, &images, "raw.cube0", 6, &cube.cube)?;
                    read_image(
                        &mut commands,
                        &mut capture,
                        &images,
                        "published.cube0",
                        6,
                        &map.specular_map,
                    )
                })();
                if let Err(error) = start {
                    error!("cube mip 0 audit: {error}");
                    exit.write(AppExit::error());
                    return;
                }
            }
            #[cfg(windows)]
            if let Some(request) = renderdoc.as_deref_mut() {
                request.armed = true;
            }
            commands
                .spawn(Screenshot::image(capture.target.clone()))
                .observe(save_to_disk(capture.path.clone()))
                .observe(|_: On<ScreenshotCaptured>, mut capture: ResMut<Capture>| {
                    capture.state = State::Saved(0);
                });
        }
        State::Requested => {}
        // `save_to_disk` writes on its own; give it a few frames.
        State::Saved(frames) if frames < 5 => capture.state = State::Saved(frames + 1),
        State::Saved(_) => {
            if capture.audit_failed
                || (capture.reads_pending > 0 && now - capture.audit_started >= TIMEOUT_SECS)
            {
                error!("capture readback failed or timed out");
                exit.write(AppExit::error());
                return;
            }
            if capture.reads_pending > 0 {
                return;
            }
            #[cfg(windows)]
            if let Some(request) = renderdoc.as_deref() {
                match request.outcome.get() {
                    None => return,
                    Some(Err(error)) => {
                        error!("capture: RenderDoc failed: {error}");
                        exit.write(AppExit::error());
                        return;
                    }
                    Some(Ok(path)) => info!("capture: RenderDoc saved {}", path.display()),
                }
            }
            info!("saved {}", capture.path.display());
            exit.write(AppExit::Success);
        }
    }
}

#[cfg(test)]
mod tests {
    use std::time::Duration;

    use super::*;
    use crate::ready::ReadyPlugin;

    #[test]
    fn unresolved_terrain_exits_after_the_readiness_deadline() {
        for state in [State::Waiting, State::Settling(1.0)] {
            let mut app = App::new();
            let mut real = Time::<Real>::default();
            real.advance_by(Duration::from_secs(2));
            app.add_plugins(ReadyPlugin)
                .insert_resource(real)
                .init_resource::<Time>()
                .init_resource::<TerrainStats>()
                .init_resource::<WaterFollow>()
                .init_resource::<Assets<Image>>()
                .init_resource::<Assets<ShaderBuffer>>()
                .insert_resource(Capture {
                    path: PathBuf::new(),
                    freeze_animation: true,
                    cube_face: None,
                    settled_frames: 0,
                    readiness_timeout_secs: TIMEOUT_SECS,
                    state,
                    target: Handle::default(),
                    cube_audit: false,
                    field_audit: false,
                    scene_audit: false,
                    reduced_haze_audit: false,
                    reads_pending: 0,
                    audit_started: 0.0,
                    audit_failed: false,
                })
                .add_systems(Last, capture.after(ReadySystems));

            app.update();
            assert!(app.should_exit().is_none());
            assert!(
                app.world()
                    .resource::<WorldReady>()
                    .pending()
                    .contains(&"terrain tiles")
            );

            app.world_mut()
                .resource_mut::<Time<Real>>()
                .advance_by(Duration::from_secs(120));
            app.update();
            assert!(app.should_exit().is_some_and(|exit| exit.is_error()));
        }
    }
}
