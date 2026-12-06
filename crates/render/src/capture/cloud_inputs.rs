//! Record the cloud and sky inputs at screenshot extraction.

use bevy::camera::visibility::RenderLayers;
use bevy::prelude::*;
use serde_json::{Value, json};

use super::{Capture, State};
use crate::clouds::reduced::ReducedFrame;
use crate::clouds::{CloudDome, CloudLayerLight, CloudLayerParams, CloudMaterial};
use crate::fog::SkyHazeMaterial;
use crate::look::Look;

pub(super) fn write(
    mut capture: ResMut<Capture>,
    mut recorded: Local<bool>,
    domes: Query<&MeshMaterial3d<CloudMaterial>, With<CloudDome>>,
    cloud_assets: Res<Assets<CloudMaterial>>,
    reduced: Option<Res<ReducedFrame>>,
    skies: Query<(&RenderLayers, &MeshMaterial3d<SkyHazeMaterial>)>,
    sky_assets: Res<Assets<SkyHazeMaterial>>,
    look: Res<Look>,
) {
    if *recorded || capture.state != State::Requested {
        return;
    }
    *recorded = true;
    let result = (|| {
        let dome = domes.single().ok().and_then(|m| cloud_assets.get(&m.0));
        let main = reduced.as_deref().and_then(ReducedFrame::cloud_material);
        let (Some(dome), Some(main)) = (dome, main) else {
            return Err("cloud material unavailable".into());
        };
        let mut sky: Vec<_> = skies
            .iter()
            .filter_map(|(layers, material)| {
                let params = &sky_assets.get(&material.0)?.params;
                Some(json!({
                    "layers": layers.iter().collect::<Vec<_>>(),
                    "light": params.light.to_array(),
                    "sun": params.sun.to_array(),
                    "halo": params.halo.to_array(),
                    "ground": params.ground.to_array(),
                    "fog_color": params.fog_color.to_array(),
                    "fog": params.fog.to_array(),
                }))
            })
            .collect();
        if sky.is_empty() {
            return Err("sky haze material unavailable".into());
        }
        sky.sort_by_key(|entry| entry["layers"].to_string());
        let report = json!({
            "active_cube_face": capture.cube_face,
            "cube_cloud": cloud(dome),
            "reduced_cloud": cloud(main),
            "sky_haze": sky,
            "look_sky_scale": look.spare[3].to_array(),
            "look_adhoc": look.adhoc.map(|row| row.to_array()),
        });
        let bytes = serde_json::to_vec_pretty(&report).map_err(|err| err.to_string())?;
        std::fs::write(capture.path.with_extension("cloud-inputs.json"), bytes)
            .map_err(|err| err.to_string())
    })();
    if let Err(error) = result {
        error!("cloud input audit: {error}");
        capture.audit_failed = true;
    }
}

fn cloud(material: &CloudMaterial) -> Value {
    json!({
        "sun": material.params.sun.to_array(),
        "haze": material.params.haze.to_array(),
        "light_scale": material.light.scale.to_array(),
        "upper": layer(&material.params.upper, &material.light.upper),
        "lower": layer(&material.params.lower, &material.light.lower),
    })
}

fn layer(shape: &CloudLayerParams, light: &CloudLayerLight) -> Value {
    let sine = |phase: Vec4| Vec4::from_array(phase.to_array().map(f32::sin));
    // Mirror clouds_common.wgsl's swayed() for fixture comparisons.
    let effective_shape = shape.shape
        + shape.shape_swing * sine(shape.shape_phase)
        + shape.shape_swing_cloudy * sine(shape.shape_phase_cloudy);
    let sway_pattern = shape.pattern
        + shape.pattern_swing * sine(shape.pattern_phase)
        + shape.pattern_swing_cloudy * sine(shape.pattern_phase_cloudy);
    let effective_pattern = Vec4::new(
        sway_pattern.x,
        shape.pattern.y,
        sway_pattern.z,
        shape.pattern.w,
    );
    json!({
        "shape": shape.shape.to_array(),
        "pattern": shape.pattern.to_array(),
        "effective_shape": effective_shape.to_array(),
        "effective_pattern": effective_pattern.to_array(),
        "base": light.base.to_array(),
        "hilight": light.hilight.to_array(),
        "shadow": light.shadow.to_array(),
        "backlight": light.backlight.to_array(),
        "dome": light.dome.to_array(),
        "relief": light.relief.to_array(),
        "scroll": light.scroll.to_array(),
        "noise": light.noise.to_array(),
        "noise_offset": light.noise_offset.to_array(),
        "texture_blend": light.texture_blend.to_array(),
        "spot": light.spot.to_array(),
    })
}
