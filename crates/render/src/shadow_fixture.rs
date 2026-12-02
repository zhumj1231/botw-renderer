//! Alternate cascade projections for field shadow comparisons.

use std::path::Path;

use bevy::camera::CameraProjection;
use bevy::light::{
    CascadeShadowConfig, Cascades, SimulationLightSystems,
    cascade::{Cascade, build_directional_light_cascades},
};
use bevy::prelude::*;
use serde::Deserialize;

use crate::{camera::MainCamera, daynight::MainLight};

#[derive(Deserialize)]
struct MeasuredProjection {
    reverse_z_clip_from_view_rows: [[f32; 4]; 4],
}

#[derive(Deserialize)]
struct Report {
    projection: [MeasuredProjection; 3],
    split_m: [f32; 3],
}

#[derive(Resource)]
pub struct ShadowFixture {
    clip_from_view: [Mat4; 3],
    pub splits: [f32; 3],
}

impl ShadowFixture {
    pub fn read(path: &Path) -> Result<Self, String> {
        let source = std::fs::read(path).map_err(|error| error.to_string())?;
        let report: Report = serde_json::from_slice(&source).map_err(|error| error.to_string())?;
        let [near, mid, far] = report.split_m;
        if !(2.0 < near && near < mid && mid < far && far.is_finite()) {
            return Err("expected three increasing finite split distances above 2 m".into());
        }
        let clip_from_view = report
            .projection
            .map(|p| Mat4::from_cols_array_2d(&p.reverse_z_clip_from_view_rows).transpose());
        if clip_from_view.iter().any(|matrix| {
            let determinant = matrix.determinant();
            !matrix.is_finite() || !determinant.is_finite() || determinant == 0.0
        }) {
            return Err("expected three finite invertible clip matrices".into());
        }
        Ok(Self {
            clip_from_view,
            splits: report.split_m,
        })
    }

    pub fn install(self, app: &mut App) {
        app.insert_resource(self).add_systems(
            PostUpdate,
            apply
                .after(build_directional_light_cascades)
                .before(SimulationLightSystems::UpdateLightFrusta),
        );
    }
}

fn apply(
    fixture: Res<ShadowFixture>,
    cameras: Query<(Entity, &GlobalTransform), MainCamera>,
    mut lights: Query<&mut Cascades, With<MainLight>>,
) {
    let (Ok((camera, view)), Ok(mut light)) = (cameras.single(), lights.single_mut()) else {
        return;
    };
    let Some(cascades) = light.cascades.get_mut(&camera) else {
        return;
    };
    let view_from_world = view.to_matrix().inverse();
    for (cascade, clip_from_view) in cascades.iter_mut().zip(fixture.clip_from_view) {
        set_cascade_projection(cascade, clip_from_view * view_from_world);
    }
}

#[derive(Resource, Clone, Copy)]
pub enum NativeProjection {
    Near,
    All,
}

impl NativeProjection {
    pub fn install(self, app: &mut App) {
        app.insert_resource(self).add_systems(
            PostUpdate,
            apply_native_projection
                .after(build_directional_light_cascades)
                .before(SimulationLightSystems::UpdateLightFrusta),
        );
    }
}

fn apply_native_projection(
    mode: Res<NativeProjection>,
    cameras: Query<(Entity, &GlobalTransform, &Projection), MainCamera>,
    mut lights: Query<(&GlobalTransform, &CascadeShadowConfig, &mut Cascades), With<MainLight>>,
) {
    let (
        Ok((camera, view, Projection::Perspective(projection))),
        Ok((light, config, mut cascades)),
    ) = (cameras.single(), lights.single_mut())
    else {
        return;
    };
    let &[first, middle, far] = config.bounds.as_slice() else {
        return;
    };
    let Some(views) = cascades.cascades.get_mut(&camera) else {
        return;
    };
    let view_from_world = view.to_matrix().inverse();
    let light_ray = view_from_world.transform_vector3(*light.forward());
    let Some(light_from_view) = light_axes(light_ray) else {
        return;
    };
    let ranges = [
        (projection.near, first + 0.5),
        ((first - 1.0).max(projection.near), middle + 1.0),
        ((middle - 2.0).max(projection.near), far),
    ];
    let count = match *mode {
        NativeProjection::Near => 1,
        NativeProjection::All => ranges.len(),
    };
    for (index, (cascade, (near, far))) in views.iter_mut().zip(ranges).take(count).enumerate() {
        if let Some(clip_from_view) =
            native_clip_from_view(projection, light_from_view, near, far, index != 0)
        {
            set_cascade_projection(cascade, clip_from_view * view_from_world);
        }
    }
}

fn light_axes(light_ray: Vec3) -> Option<Mat3> {
    let z = -light_ray.try_normalize()?;
    let x = light_ray.cross(Vec3::NEG_Z).try_normalize()?;
    let y = z.cross(x);
    Some(Mat3::from_cols(x, y, z).transpose())
}

fn native_clip_from_view(
    projection: &PerspectiveProjection,
    light_from_view: Mat3,
    near: f32,
    far: f32,
    warp: bool,
) -> Option<Mat4> {
    if far <= near {
        return None;
    }
    let corners = projection
        .get_frustum_corners(-near, -far)
        .map(|p| light_from_view * Vec3::from(p));
    let (points, warp_from_light, clip_origin, clip_extent) = if warp {
        let warp_from_light = light_space_warp(light_from_view, &corners, near, far)?;
        (
            corners.map(|p| warp_from_light.project_point3(p)),
            warp_from_light,
            Vec3::new(1.0, -1.0, 0.0),
            Vec3::new(-2.0, 2.0, 1.0),
        )
    } else {
        (
            corners,
            Mat4::IDENTITY,
            Vec3::new(-1.0, -1.0, 0.0),
            Vec3::new(2.0, 2.0, 1.0),
        )
    };
    let min = points.iter().copied().reduce(Vec3::min)?;
    let max = points.iter().copied().reduce(Vec3::max)?;
    let extent = max - min;
    if !extent.is_finite() || extent.min_element() <= 0.0 {
        return None;
    }
    let scale = clip_extent / extent;
    let offset = clip_origin - min * scale;
    Some(
        Mat4::from_scale_rotation_translation(scale, Quat::IDENTITY, offset)
            * warp_from_light
            * Mat4::from_mat3(light_from_view),
    )
}

fn light_space_warp(
    light_from_view: Mat3,
    corners: &[Vec3; 8],
    near: f32,
    far: f32,
) -> Option<Mat4> {
    let forward = light_from_view * Vec3::NEG_Z;
    // The support-plane solve is ill-conditioned on either alignment axis.
    // Keep the existing orthographic cascade in those cases.
    if forward.y <= 1e-4 || forward.z.abs() <= 1e-4 {
        return None;
    }
    let y_min = corners.iter().map(|p| p.y).reduce(f32::min)?;
    let y_max = corners.iter().map(|p| p.y).reduce(f32::max)?;
    let z_origin = (near - forward.y * y_min) / forward.z;
    let effective_far = (near + forward.y * (y_max - y_min)).min(far);
    let warp_near = (near + (near * effective_far).sqrt()) / forward.y;
    let w_offset = warp_near - y_min;
    // The crop consumes X/w, 1/w and the centered light depth Z/w.
    Some(Mat4::from_cols(
        Vec4::X,
        Vec4::W,
        Vec4::Z,
        Vec4::new(0.0, 1.0, -z_origin, w_offset),
    ))
}

fn set_cascade_projection(cascade: &mut Cascade, clip_from_world: Mat4) {
    cascade.clip_from_world = clip_from_world;
    cascade.clip_from_cascade = clip_from_world * cascade.world_from_cascade;
}
