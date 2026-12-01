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

use bevy::camera::RenderTarget;
use bevy::prelude::*;
use bevy::render::render_resource::TextureFormat;
use bevy::render::view::screenshot::{Screenshot, ScreenshotCaptured, save_to_disk};
use bevy::ui::IsDefaultUiCamera;
use bevy::window::PrimaryWindow;

use crate::camera::MainView;
use crate::cubemap::DrawnFace;
use crate::ready::{ReadySystems, WorldReady};
use crate::terrain::TerrainStats;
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
            state: State::Waiting,
            target: Handle::default(),
        })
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
/// Wall-clock limit for each readiness wait.
const TIMEOUT_SECS: f64 = 120.0;

#[derive(Resource)]
struct Capture {
    path: PathBuf,
    freeze_animation: bool,
    cube_face: Option<u8>,
    settled_frames: u32,
    state: State,
    /// What the main view draws into.
    target: Handle<Image>,
}

/// Points the main view (and the overlay) at an image of the window's size.
fn render_offscreen(
    mut commands: Commands,
    mut capture: ResMut<Capture>,
    mut images: ResMut<Assets<Image>>,
    windows: Query<&Window, With<PrimaryWindow>>,
    views: Query<Entity, With<MainView>>,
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
    for view in &views {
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
            } else if now >= TIMEOUT_SECS {
                error!("capture: readiness timed out; pending {:?}", world.pending());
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
                stats.resident,
                stats.loading,
                elapsed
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
                .insert_resource(Capture {
                    path: PathBuf::new(),
                    freeze_animation: true,
                    cube_face: None,
                    settled_frames: 0,
                    state,
                    target: Handle::default(),
                })
                .add_systems(Last, capture.after(ReadySystems));

            app.update();
            assert!(app.should_exit().is_none());
            assert!(app
                .world()
                .resource::<WorldReady>()
                .pending()
                .contains(&"terrain tiles"));

            app.world_mut()
                .resource_mut::<Time<Real>>()
                .advance_by(Duration::from_secs(120));
            app.update();
            assert!(app.should_exit().is_some_and(|exit| exit.is_error()));
        }
    }
}
