//! A fixed-camera shadow projection fixture for capture comparisons.

use std::path::Path;

use bevy::light::{Cascades, SimulationLightSystems, cascade::build_directional_light_cascades};
use bevy::prelude::*;
use serde::Deserialize;

use crate::{camera::MainCamera, daynight::MainLight};

#[derive(Deserialize)]
struct Projection {
    reverse_z_clip_from_view_rows: [[f32; 4]; 4],
}

#[derive(Deserialize)]
struct Report {
    projection: [Projection; 3],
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
        cascade.clip_from_world = clip_from_view * view_from_world;
        cascade.clip_from_cascade = cascade.clip_from_world * cascade.world_from_cascade;
    }
}
