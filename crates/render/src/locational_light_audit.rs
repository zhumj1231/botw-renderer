//! Diagnostic join of live placed-object locators and baked environment profiles.

use std::path::PathBuf;

use asset_format::envset::{LocationalLightDocument, LocationalLightRig};
use bevy::prelude::*;
use serde::Serialize;

use crate::daynight::{Environment, LoadingEnvironment};
use crate::models::ModelLibrary;
use crate::objects::{Objects, PlacedObject};

#[derive(Resource)]
struct AuditOutput(Option<PathBuf>);

pub(crate) fn install(app: &mut App, path: PathBuf) {
    app.insert_resource(AuditOutput(Some(path)))
        .add_systems(Last, write_audit);
}

#[derive(Serialize)]
struct Audit<'a> {
    documents: usize,
    profile_count: usize,
    matched: usize,
    unmatched: usize,
    ambiguous: usize,
    locators: Vec<Locator<'a>>,
}

#[derive(Serialize)]
struct Locator<'a> {
    actor: &'a str,
    actor_hash: u32,
    model_folder: &'a str,
    model: &'a str,
    locator: &'a str,
    /// The live object's matrix composed with the baked locator, column major.
    world_from_locator: [f32; 16],
    profile_match: ProfileMatch<'a>,
}

#[derive(Serialize)]
#[serde(tag = "status", rename_all = "snake_case")]
pub(crate) enum ProfileMatch<'a> {
    Matched { profile: Profile<'a> },
    Unmatched,
    Ambiguous { profiles: Vec<Profile<'a>> },
}

#[derive(Serialize)]
pub(crate) struct Profile<'a> {
    source: &'a str,
    pub(crate) authored: &'a LocationalLightRig,
}

fn write_audit(
    mut output: ResMut<AuditOutput>,
    objects: Res<Objects>,
    models: Res<ModelLibrary>,
    environment_loading: Res<LoadingEnvironment>,
    environment: Res<Environment>,
    placed: Query<(&PlacedObject, &GlobalTransform)>,
    mut exit: MessageWriter<AppExit>,
) {
    if !objects.is_settled() || environment_loading.is_loading() {
        return;
    }
    let Some(path) = output.0.take() else {
        return;
    };
    let documents = &environment.renderer.locational_lights;
    let mut audit = Audit {
        documents: documents.len(),
        profile_count: documents.iter().map(|document| document.rigs.len()).sum(),
        matched: 0,
        unmatched: 0,
        ambiguous: 0,
        locators: Vec::new(),
    };
    for (actor, transform) in &placed {
        for (folder, model, locator) in models.point_light_locators(&actor.0) {
            let profile_match = match_profile(documents, model, &locator.name);
            match &profile_match {
                ProfileMatch::Matched { .. } => audit.matched += 1,
                ProfileMatch::Unmatched => audit.unmatched += 1,
                ProfileMatch::Ambiguous { .. } => audit.ambiguous += 1,
            }
            let world_from_locator =
                transform.to_matrix() * Mat4::from_cols_array(&locator.model_from_locator);
            audit.locators.push(Locator {
                actor: &actor.0,
                actor_hash: actor.1,
                model_folder: folder,
                model,
                locator: &locator.name,
                world_from_locator: world_from_locator.to_cols_array(),
                profile_match,
            });
        }
    }
    audit.locators.sort_by_key(|record| {
        (
            record.actor,
            record.actor_hash,
            record.model_folder,
            record.model,
            record.locator,
            record.world_from_locator.map(f32::to_bits),
        )
    });
    let result = serde_json::to_vec_pretty(&audit)
        .map_err(|error| error.to_string())
        .and_then(|bytes| asset_format::write(&path, &bytes).map_err(|error| error.to_string()));
    match result {
        Ok(()) => info!(
            "locational-light audit {}: {} matched, {} unmatched, {} ambiguous",
            path.display(),
            audit.matched,
            audit.unmatched,
            audit.ambiguous,
        ),
        Err(error) => {
            error!("locational-light audit {}: {error}", path.display());
            exit.write(AppExit::error());
        }
    }
}

pub(crate) fn match_profile<'a>(
    documents: &'a [LocationalLightDocument],
    model: &str,
    locator: &str,
) -> ProfileMatch<'a> {
    let mut profiles: Vec<_> = documents
        .iter()
        .flat_map(|document| {
            document.rigs.iter().filter_map(move |rig| {
                // A nonempty ModelName is compared to the baked unit as a diagnostic assumption.
                (rig.enable
                    && (rig.model_name.is_empty() || rig.model_name == model)
                    && matches_prefix(locator, &rig.bone_prefix))
                .then_some(Profile {
                    source: &document.source,
                    authored: rig,
                })
            })
        })
        .collect();
    match profiles.len() {
        0 => ProfileMatch::Unmatched,
        1 => ProfileMatch::Matched {
            profile: profiles.pop().unwrap(),
        },
        _ => ProfileMatch::Ambiguous { profiles },
    }
}

pub(crate) fn matches_prefix(locator: &str, prefix: &str) -> bool {
    !prefix.is_empty()
        && locator
            .strip_prefix(prefix)
            .is_some_and(|suffix| suffix.is_empty() || suffix.starts_with('_'))
}

#[cfg(test)]
mod tests {
    use super::matches_prefix;

    #[test]
    fn locational_prefix_has_a_boundary() {
        assert!(matches_prefix("IC_Po_E", "IC_Po_E"));
        assert!(matches_prefix("IC_Po_E_00", "IC_Po_E"));
        assert!(!matches_prefix("IC_Po_Else", "IC_Po_E"));
        assert!(!matches_prefix("IC_Po_E", ""));
    }
}
